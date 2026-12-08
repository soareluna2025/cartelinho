from datetime import datetime, timezone

import pytest

from backend.leagues.mls.competition import (
    classify_asa_historical_fixtures,
    classify_competition_round,
)


def test_round_is_used_only_for_future_schedule_and_playoff_token_precedes_cup():
    assert classify_competition_round("Regular Season - 1") == "regular_season"
    assert classify_competition_round("MLS Cup - Play Offs - Final") == "playoff"
    assert classify_competition_round("US Open Cup - Quarter-finals") == "cup"
    assert classify_competition_round(None) == "unknown"


def test_asa_knockout_flag_overrides_date_and_unmatched_fallback_keeps_all_star_out():
    games = [
        {
            "game_id": "regular-a", "home_team_id": "home", "away_team_id": "away",
            "date_time_utc": "2020-10-10T20:00:00Z", "knockout_game": False,
        },
        {
            "game_id": "regular-b", "home_team_id": "away", "away_team_id": "other",
            "date_time_utc": "2020-10-09T20:00:00Z", "knockout_game": False,
        },
        {
            # This playoff is earlier than the final regular-season date.
            "game_id": "playoff-midseason", "home_team_id": "home", "away_team_id": "away",
            "date_time_utc": "2020-08-20T20:00:00Z", "knockout_game": True,
        },
    ]
    team_names = {
        "home": "Home FC", "away": "Away FC", "other": "Other FC",
        "allstar": "MLS All-Stars",
    }
    fixtures = [
        (1, datetime(2020, 8, 20, 20, tzinfo=timezone.utc), "Home", "Away", "FT", 1, 0),
        (2, datetime(2020, 10, 10, 20, tzinfo=timezone.utc), "Home", "Away", "FT", 2, 1),
        (3, datetime(2020, 9, 15, 20, tzinfo=timezone.utc), "Away", "Other", "FT", 1, 1),
        (4, datetime(2020, 9, 20, 20, tzinfo=timezone.utc), "Home", "MLS All-Stars", "FT", 1, 1),
        (5, datetime(2020, 10, 11, 20, tzinfo=timezone.utc), "Home", "Away", "FT", 1, 1),
    ]
    matched = [
        {"fixture_id": 1, "asa_game_id": "playoff-midseason"},
        {"fixture_id": 2, "asa_game_id": "regular-a"},
    ]

    report, updates = classify_asa_historical_fixtures(
        games, team_names, fixtures, matched, {
            "Home FC": "Home", "Away FC": "Away", "Other FC": "Other",
            "MLS All-Stars": "MLS All-Stars",
        },
    )

    phases = dict(updates)
    assert phases == {
        1: "playoff",
        2: "regular_season",
        3: "regular_season",
        4: "unknown",
        5: "unknown",
    }
    assert report["asa_regular"] == 2
    assert report["asa_playoff"] == 1
    assert report["regular"] == 2
    assert report["playoff"] == 1
    assert report["excluded"] == 2
    assert report["unmatched"] == 3
    assert report["fallback_regular"] == 1
    assert report["control_ok"] is True


def test_asa_regular_count_control_accepts_two_percent_and_rejects_more():
    games = [
        {
            "game_id": f"g{i}", "home_team_id": "home", "away_team_id": "away",
            "date_time_utc": "2024-10-01T20:00:00Z", "knockout_game": False,
        }
        for i in range(100)
    ]
    team_names = {"home": "Home FC", "away": "Away FC"}
    fixtures_102 = [
        (i, datetime(2024, 9, 30, 20, tzinfo=timezone.utc), "Home", "Away", "FT", 1, 0)
        for i in range(102)
    ]
    fixtures_103 = fixtures_102 + [
        (103, datetime(2024, 9, 30, 20, tzinfo=timezone.utc), "Home", "Away", "FT", 1, 0)
    ]

    within, _ = classify_asa_historical_fixtures(
        games, team_names, fixtures_102, [], {"Home FC": "Home", "Away FC": "Away"}
    )
    outside, _ = classify_asa_historical_fixtures(
        games, team_names, fixtures_103, [], {"Home FC": "Home", "Away FC": "Away"}
    )

    assert within["regular_count_delta_pct"] == 2.0
    assert within["control_ok"] is True
    assert outside["regular_count_delta_pct"] == 3.0
    assert outside["control_ok"] is False


def test_asa_classification_fails_closed_when_knockout_flag_is_missing():
    with pytest.raises(ValueError, match="boolean knockout_game"):
        classify_asa_historical_fixtures(
            [{"game_id": "bad", "home_team_id": "h", "away_team_id": "a",
              "date_time_utc": "2024-01-01T00:00:00Z"}],
            {"h": "Home FC", "a": "Away FC"},
            [],
            [],
            {"Home FC": "Home", "Away FC": "Away"},
        )
