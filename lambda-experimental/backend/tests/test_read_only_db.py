from unittest.mock import MagicMock, patch
import pytest
from backend.platform.db.read_only import ReadOnlyDatabaseError, connect_read_only, execute_select


def test_custom_dsn_is_rejected():
    with pytest.raises(ReadOnlyDatabaseError, match="Custom database DSNs"):
        connect_read_only("postgresql://anything")


def test_connect_uses_only_fixed_lambda_web_reader():
    connection = MagicMock()
    with patch("backend.platform.db.read_only._connect_read_only", return_value=connection) as connect:
        assert connect_read_only() is connection
    connect.assert_called_once_with()


def test_execute_select_returns_dict_rows_and_rolls_back():
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = ("on",)
    cursor.description = [("fixture_id",), ("home_goals",)]
    cursor.fetchall.return_value = [(123, 2)]
    result = execute_select(connection, "SELECT fixture_id, home_goals FROM public.fixtures")
    assert result == [{"fixture_id": 123, "home_goals": 2}]
    connection.rollback.assert_called_once()


@pytest.mark.parametrize("query", ["DELETE FROM public.fixtures", "UPDATE public.fixtures SET x=1", "INSERT INTO t VALUES (1)"])
def test_execute_select_rejects_non_read_statement(query):
    with pytest.raises(ReadOnlyDatabaseError, match="Only SELECT"):
        execute_select(MagicMock(closed=False), query)
