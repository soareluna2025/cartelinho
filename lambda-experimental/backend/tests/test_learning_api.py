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
    assert cursor.execute.call_args.args[1] == (253,)


def test_web_recalculation_endpoint_is_disabled():
    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as error:
        learning_api.run_lambda_learning()
    assert error.value.status_code == 405
