from __future__ import annotations

from datetime import datetime, timezone, timedelta

from backend.leagues.mls import asa_reconciliation as reconciliation


def test_explicit_team_map_covers_all_30_active_asa_teams():
    assert len(reconciliation.ASA_TO_POSTGRES_TEAM) == 30
    assert reconciliation.ASA_TO_POSTGRES_TEAM["LA Galaxy"] == "Los Angeles Galaxy"
    assert reconciliation.ASA_TO_POSTGRES_TEAM["St. Louis City SC"] == "St. Louis City"
    assert reconciliation.ASA_TO_POSTGRES_TEAM["Austin FC"] == "Austin"


def test_reconciliation_normalizes_utc_and_classifies_cron_lag():
    games = [{
        "game_id": "asa-1",
        "home_team_id": "home",
        "away_team_id": "away",
        "date_time_utc": "2026-12-06 23:30:00 UTC",
        "status": "FullTime",
        "home_score": 4,
        "away_score": 2,
    }]
    teams = {"home": "Vancouver Whitecaps FC", "away": "San Jose Earthquakes"}
    rows = [(
        123,
        datetime(2026, 12, 6, 18, 30, tzinfo=timezone(timedelta(hours=-5))),
        "Vancouver Whitecaps",
        "San Jose Earthquakes",
        "NS",
        None,
        None,
    )]

    report = reconciliation._match_games(games, teams, rows, 15)

    assert report["matched_count"] == 1
    assert report["postgres_record_not_final_yet_count"] == 1
    assert report["final_score_mismatch_count"] == 0
    assert report["matched"][0]["time_delta_seconds"] == 0


def test_reconciliation_flags_only_actual_final_score_conflicts():
    games = [{
        "game_id": "asa-2",
        "home_team_id": "home",
        "away_team_id": "away",
        "date_time_utc": "2026-12-06T23:30:00+00:00",
        "status": "FullTime",
        "home_score": 4,
        "away_score": 2,
    }]
    teams = {"home": "Vancouver Whitecaps FC", "away": "San Jose Earthquakes"}
    rows = [(
        124,
        datetime(2026, 12, 6, 23, 30),
        "Vancouver Whitecaps",
        "San Jose Earthquakes",
        "FT",
        3,
        2,
    )]

    report = reconciliation._match_games(games, teams, rows, 15)

    assert report["final_score_mismatch_count"] == 1
    assert report["postgres_record_not_final_yet_count"] == 0


def test_duplicate_history_snapshots_prefer_final_record():
    games = [{
        "game_id": "asa-3",
        "home_team_id": "home",
        "away_team_id": "away",
        "date_time_utc": "2026-12-06T23:30:00+00:00",
        "status": "FullTime",
        "home_score": 4,
        "away_score": 2,
    }]
    teams = {"home": "Vancouver Whitecaps FC", "away": "San Jose Earthquakes"}
    kickoff = datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)
    rows = [
        (125, kickoff, "Vancouver Whitecaps", "San Jose Earthquakes", "NS", None, None),
        (125, kickoff, "Vancouver Whitecaps", "San Jose Earthquakes", "FT", 4, 2),
    ]

    report = reconciliation._match_games(games, teams, rows, 15)

    assert report["matched_count"] == 1
    assert report["score_match_count"] == 1
    assert report["matched"][0]["postgres_history_status"] == "FT"



def test_extended_time_match_requires_unique_identical_final_score():
    games = [{
        "game_id": "asa-offset",
        "home_team_id": "home",
        "away_team_id": "away",
        "date_time_utc": "2026-09-06T01:05:00+00:00",
        "status": "FullTime",
        "home_score": 2,
        "away_score": 2,
    }]
    teams = {"home": "Inter Miami CF", "away": "Atlanta United FC"}
    rows = [(
        126,
        datetime(2026, 9, 5, 23, 30, tzinfo=timezone.utc),
        "Inter Miami",
        "Atlanta United FC",
        "FT",
        2,
        2,
    )]

    report = reconciliation._match_games(games, teams, rows, 15)

    assert report["matched_count"] == 1
    assert report["score_match_count"] == 1
    assert report["matched"][0]["time_delta_seconds"] == 5700
    assert report["matched"][0]["match_method"] == "unique_final_score_match_with_extended_time"


def test_extended_time_exact_score_collision_is_ambiguous():
    games = [{
        "game_id": "asa-ambiguous",
        "home_team_id": "home",
        "away_team_id": "away",
        "date_time_utc": "2026-09-06T01:05:00+00:00",
        "status": "FullTime",
        "home_score": 2,
        "away_score": 2,
    }]
    teams = {"home": "Inter Miami CF", "away": "Atlanta United FC"}
    rows = [
        (127, datetime(2026, 9, 5, 23, 30, tzinfo=timezone.utc), "Inter Miami", "Atlanta United FC", "FT", 2, 2),
        (128, datetime(2026, 9, 6, 2, 30, tzinfo=timezone.utc), "Inter Miami", "Atlanta United FC", "FT", 2, 2),
    ]

    report = reconciliation._match_games(games, teams, rows, 15)

    assert report["matched_count"] == 0
    assert report["ambiguous_count"] == 1
    assert report["ambiguous"][0]["reason"] == "multiple_extended_time_exact_score_matches"


def test_nearby_nonfinal_schedule_is_reported_as_sync_lag():
    games = [{
        "game_id": "asa-lag",
        "home_team_id": "home",
        "away_team_id": "away",
        "date_time_utc": "2026-11-20T03:00:00+00:00",
        "status": "FullTime",
        "home_score": 1,
        "away_score": 1,
    }]
    teams = {"home": "Seattle Sounders FC", "away": "Real Salt Lake"}
    rows = [(
        129,
        datetime(2026, 11, 20, 2, 30, tzinfo=timezone.utc),
        "Seattle Sounders",
        "Real Salt Lake",
        "NS",
        None,
        None,
    )]

    report = reconciliation._match_games(games, teams, rows, 15)

    assert report["matched_count"] == 1
    assert report["postgres_record_not_final_yet_count"] == 1
    assert report["matched"][0]["match_method"] == "unique_nearby_nonfinal_schedule_row"



def test_reconciliation_reads_asa_snapshots_from_lambda_database_only(monkeypatch):
    from unittest.mock import MagicMock

    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.side_effect = [
        [
            ({"team_id": "home", "team_name": "Vancouver Whitecaps FC"},),
            ({"team_id": "away", "team_name": "San Jose Earthquakes"},),
        ],
        [({
            "game_id": "asa-db-1", "home_team_id": "home", "away_team_id": "away",
            "date_time_utc": "2026-12-06T23:30:00+00:00", "status": "FullTime",
            "home_score": 2, "away_score": 1,
        },)],
        [({
            "game_id": "asa-db-1", "home_team_xgoals": 1.4, "away_team_xgoals": 0.8,
        },)],
        [(
            901, datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc),
            "Vancouver Whitecaps", "San Jose Earthquakes", "FT", 2, 1,
        )],
        [],
    ]
    monkeypatch.setattr(reconciliation, "connect_read_only", lambda: connection)

    report = reconciliation.reconcile_postgres(2026)

    assert report["status"] == "available"
    assert report["asa_games_count"] == 1
    assert report["fixtures_history"]["score_match_count"] == 1
    assert report["fixtures_history"]["matched"][0]["asa_xg"] == [1.4, 0.8]
    statements = [call.args[0] for call in cursor.execute.call_args_list]
    assert sum("common.raw_source_records" in sql for sql in statements) == 3
    assert all("common.raw_source_records" not in sql or "source_name = 'ASA'" in sql for sql in statements)
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()
