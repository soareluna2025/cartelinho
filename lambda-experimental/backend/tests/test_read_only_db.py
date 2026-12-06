from unittest.mock import MagicMock, patch

import pytest

from backend.platform.db.read_only import (
    ReadOnlyDatabaseError,
    connect_read_only,
    execute_select,
)


def test_connect_requires_dsn():
    with patch.dict("os.environ", {}, clear=True):
        with pytest.raises(ReadOnlyDatabaseError, match="not configured"):
            connect_read_only()


def test_connect_enables_and_verifies_read_only():
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = ("on",)
    with patch("backend.platform.db.read_only.psycopg2.connect", return_value=connection, create=True) as connect:
        assert connect_read_only("postgresql://reader@example/db") is connection
    connect.assert_called_once_with(
        "postgresql://reader@example/db",
        connect_timeout=5,
        options="-c default_transaction_read_only=on",
    )
    connection.rollback.assert_called_once()


def test_connect_closes_if_read_only_not_verified():
    connection = MagicMock()
    connection.closed = False
    connection.cursor.return_value.__enter__.return_value.fetchone.return_value = ("off",)
    with patch("backend.platform.db.read_only.psycopg2.connect", return_value=connection, create=True):
        with pytest.raises(ReadOnlyDatabaseError, match="did not enter"):
            connect_read_only("postgresql://reader@example/db")
    connection.close.assert_called_once()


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
