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
    assert report["postgres_history_not_final_yet_count"] == 1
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
    assert report["postgres_history_not_final_yet_count"] == 0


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
