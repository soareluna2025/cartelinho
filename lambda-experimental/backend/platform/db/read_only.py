"""Shared SELECT-only query helper; connection identity is fixed in backend.core."""
from __future__ import annotations
from typing import Any
from backend.platform.db.lambda_database import connect_lambda_read_only as _connect_read_only


class ReadOnlyDatabaseError(RuntimeError):
    """Raised when a read-only database guarantee cannot be verified."""


def connect_read_only(dsn: str | None = None) -> Any:
    if dsn is not None:
        raise ReadOnlyDatabaseError("Custom database DSNs are prohibited")
    try:
        return _connect_read_only()
    except Exception as exc:
        raise ReadOnlyDatabaseError(str(exc)) from exc


def execute_select(connection: Any, query: str, params: tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
    """Execute one SELECT/WITH/SHOW query in a verified read-only transaction."""
    if connection.closed:
        raise ReadOnlyDatabaseError("PostgreSQL connection is closed")
    statement = query.lstrip().lower()
    if not (statement.startswith("select ") or statement.startswith("select\n")
            or statement.startswith("with ") or statement.startswith("show ")):
        raise ReadOnlyDatabaseError("Only SELECT/WITH/SHOW statements are accepted")
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise ReadOnlyDatabaseError("Transaction is not read-only")
            cursor.execute(query, params)
            if cursor.description is None:
                raise ReadOnlyDatabaseError("Query did not return rows")
            columns = [column[0] for column in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        if not connection.closed:
            connection.rollback()
