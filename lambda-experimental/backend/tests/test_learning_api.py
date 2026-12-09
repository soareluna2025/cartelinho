from unittest.mock import MagicMock

from backend.leagues.mls import learning_api


def test_upcoming_schedule_reads_all_future_seasons_and_filters_terminal_statuses(monkeypatch):
    cursor = MagicMock()
    cursor.description = [
        ("fixture_id",), ("match_date",), ("match_day",),
        ("home_team_id",), ("away_team_id",),
    ]
    cursor.fetchall.return_value = []

    rows, access = learning_api._read_upcoming_fixtures(cursor)

    assert rows == []
    assert access == "available"
    assert cursor.execute.call_count == 1
    sql = cursor.execute.call_args.args[0]
    assert "FROM usa_mls.schedule" in sql
    assert "match_date > NOW()" in sql
    assert "season = %s" not in sql
    assert "status_short" in sql
    assert "('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')" in sql
    assert "('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')" in sql
    assert cursor.execute.call_args.args[1] == (253,)


def test_web_recalculation_endpoint_is_disabled():
    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as error:
        learning_api.run_lambda_learning()
    assert error.value.status_code == 405



def test_upcoming_schedule_includes_playoff_fixtures():
    cursor = MagicMock()
    cursor.description = [
        ("fixture_id",), ("match_date",), ("match_day",),
        ("home_team_id",), ("away_team_id",),
    ]
    cursor.fetchall.return_value = []
    learning_api._read_upcoming_fixtures(cursor)
    sql = cursor.execute.call_args.args[0]
    assert "FROM usa_mls.schedule" in sql
    assert "competition_phase = 'regular_season'" not in sql


def test_played_lambda_coverage_reports_missing_matches_by_phase(monkeypatch):
    cursor = MagicMock()
    cursor.description = [
        ("fixture_id",), ("match_date",), ("match_day",),
        ("home_team_id",), ("away_team_id",), ("home_goals",),
        ("away_goals",), ("competition_phase",), ("lambda_home",),
        ("lambda_away",), ("lambda_total",),
    ]
    cursor.fetchall.return_value = [
        ("1", "2026-11-01T18:00:00+00:00", "2026-11-01", "10", "20",
         2, 1, "regular_season", None, None, None),
        ("2", "2026-11-02T18:00:00+00:00", "2026-11-02", "10", "20",
         1, 0, "playoff", None, None, None),
        ("3", "2026-11-03T18:00:00+00:00", "2026-11-03", "30", "40",
         1, 0, "playoff", None, None, None),
    ]
    monkeypatch.setattr(
        learning_api, "calculate_fixture_lambda",
        lambda history, match, config: None if match["fixture_id"] == "3" else {
            "lambda_home": 1.2, "lambda_away": 0.8, "lambda_total": 2.0,
        },
    )

    report = learning_api._played_lambda_coverage(cursor, [])

    assert report["played_matches"] == 3
    assert report["with_lambda_by_phase"] == {
        "regular_season": 1, "playoff": 1, "cup": 0, "unknown": 0,
    }
    assert report["without_lambda_by_phase"] == {
        "regular_season": 0, "playoff": 1, "cup": 0, "unknown": 0,
    }
    assert report["without_lambda_due_to_insufficient_history_by_phase"]["playoff"] == 1
    sql = cursor.execute.call_args.args[0]
    assert "INTERVAL '12 months'" in sql
    assert "status_short IN ('FT', 'AET', 'PEN')" in sql
