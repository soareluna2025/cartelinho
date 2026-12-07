from datetime import datetime, timezone

from backend.leagues.mls.screens import _parse_match_datetime


def test_parse_postgres_timestamp_with_short_utc_offset():
    value = _parse_match_datetime("2026-12-06 23:30:00+00")
    assert value == datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def test_parse_iso_timestamp_with_full_offset():
    value = _parse_match_datetime("2026-12-06T23:30:00+00:00")
    assert value == datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def test_parse_iso_timestamp_with_z_suffix():
    value = _parse_match_datetime("2026-12-06T23:30:00Z")
    assert value == datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def test_datetime_input_is_returned_unchanged():
    original = datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)
    assert _parse_match_datetime(original) is original

from backend.leagues.mls.screens import _team_oriented_lambdas, _team_oriented_score


def test_match_lambdas_are_oriented_to_away_team_and_total_is_sum():
    own, opponent, total = _team_oriented_lambdas(
        {"lambda_home": 1.25, "lambda_away": 0.85, "lambda_total": 2.10}, False
    )
    assert (own, opponent, total) == (0.85, 1.25, 2.10)


def test_match_lambdas_are_oriented_to_home_team():
    own, opponent, total = _team_oriented_lambdas(
        {"lambda_home": 1.25, "lambda_away": 0.85}, True
    )
    assert (own, opponent, total) == (1.25, 0.85, 2.10)


def test_score_is_team_goals_first_for_away_team():
    assert _team_oriented_score(1, 3, False) == "3 : 1"
