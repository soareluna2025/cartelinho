from unittest.mock import MagicMock

from backend.leagues.mls import learning_api


def test_upcoming_schedule_season_is_not_limited_to_legacy_conference_names(monkeypatch):
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (2027,)
    cursor.description = [
        ("fixture_id",), ("match_date",), ("match_day",),
        ("home_team_id",), ("away_team_id",),
    ]
    cursor.fetchall.return_value = []
    monkeypatch.setattr(learning_api, "connect_read_only", lambda: connection)

    rows, access = learning_api._read_upcoming_fixtures()

    assert rows == []
    assert access == "available"
    statements = [call.args[0] for call in cursor.execute.call_args_list]
    season_query = statements[1]
    assert "SELECT MAX(season)" in season_query
    assert "FROM usa_mls.standings" in season_query
    assert "group_name" not in season_query
    assert cursor.execute.call_args_list[1].args[1] == (253,)
    assert cursor.execute.call_args_list[2].args[1] == (253, 2027)
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()
