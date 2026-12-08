from unittest.mock import MagicMock

from backend.leagues.mls import learning_api


def test_upcoming_schedule_reads_latest_season_from_lambda_writer(monkeypatch):
    cursor = MagicMock()
    cursor.fetchone.return_value = (2027,)
    cursor.description = [
        ("fixture_id",), ("match_date",), ("match_day",),
        ("home_team_id",), ("away_team_id",),
    ]
    cursor.fetchall.return_value = []

    rows, access = learning_api._read_upcoming_fixtures(cursor)

    assert rows == []
    assert access == "available"
    statements = [call.args[0] for call in cursor.execute.call_args_list]
    assert len(statements) == 2
    assert "SELECT MAX(season)" in statements[0]
    assert "FROM usa_mls.standings" in statements[0]
    assert "group_name" not in statements[0]
    assert cursor.execute.call_args_list[0].args[1] == (253,)
    assert cursor.execute.call_args_list[1].args[1] == (253, 2027)
    assert "status_short" in statements[1]
    assert "('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO')" in statements[1]


def test_web_recalculation_endpoint_is_disabled():
    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as error:
        learning_api.run_lambda_learning()
    assert error.value.status_code == 405
