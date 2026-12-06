"""Dedicated PostgreSQL reader for Lambda Experimental.

No connection is opened at import time. The connection is configured read-only
and every helper verifies PostgreSQL's transaction_read_only setting.
"""
from __future__ import annotations

import os
from typing import Any

import psycopg2
from psycopg2.extensions import connection as Connection


class ReadOnlyDatabaseError(RuntimeError):
    """Raised when a read-only database guarantee cannot be verified."""


def connect_read_only(dsn: str | None = None) -> Connection:
    """Open a dedicated read-only connection using LAMBDA_READONLY_DSN by default."""
    connection_dsn = dsn or os.environ.get("LAMBDA_READONLY_DSN")
    if not connection_dsn:
        raise ReadOnlyDatabaseError("LAMBDA_READONLY_DSN is not configured")

    connection = psycopg2.connect(
        connection_dsn,
        connect_timeout=5,
        options="-c default_transaction_read_only=on",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise ReadOnlyDatabaseError(
                    "PostgreSQL connection did not enter read-only mode"
                )
        connection.rollback()
        return connection
    except Exception:
        connection.close()
        raise


def execute_select(
    connection: Connection,
    query: str,
    params: tuple[Any, ...] | None = None,
) -> list[dict[str, Any]]:
    """Execute a read query, return rows as dictionaries, and rollback the transaction.

    PostgreSQL's read-only transaction is the authoritative write-prevention
    mechanism; the lexical check is an additional guard against accidental
    non-read statements in this adapter.
    """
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
