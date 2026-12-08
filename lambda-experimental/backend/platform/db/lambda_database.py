"""Connections to the isolated Lambda PostgreSQL cluster.

The web role is SELECT-only. The sync role writes only to the Lambda database.
The source database helper remains separate and is used by the sync process only.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

import psycopg2

LAMBDA_ROOT = Path("/opt/lambda-experimental").resolve()
LAMBDA_PORT = 5433
LAMBDA_DATABASE = "lambda"
LAMBDA_WEB_ROLE = "lambda_web"
LAMBDA_SYNC_ROLE = "lambda_sync"


def _passfile(env_name: str, filename: str) -> Path:
    raw = os.environ.get(env_name, str(LAMBDA_ROOT / "secrets" / filename))
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = LAMBDA_ROOT / candidate
    path = candidate.resolve()
    try:
        path.relative_to(LAMBDA_ROOT)
    except ValueError as exc:
        raise RuntimeError("Lambda passfile must remain inside Lambda Experimental") from exc
    if not path.is_file():
        raise RuntimeError("Dedicated Lambda passfile is unavailable")
    metadata = path.stat()
    if stat.S_IMODE(metadata.st_mode) != 0o600:
        raise RuntimeError("Lambda passfile must have mode 0600")
    if metadata.st_uid != os.geteuid():
        raise RuntimeError("Lambda passfile must be owned by the service user")
    return path


def connect_lambda_read_only() -> Any:
    """Open a fixed-identity read-only transaction as lambda_web."""
    passfile = _passfile("LAMBDA_WEB_PGPASSFILE", "lambda-web.pgpass")
    connection = psycopg2.connect(
        host="127.0.0.1",
        port=LAMBDA_PORT,
        dbname=LAMBDA_DATABASE,
        user=LAMBDA_WEB_ROLE,
        passfile=str(passfile),
        connect_timeout=5,
        application_name="lambda-mls-web",
        options="-c default_transaction_read_only=on",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise RuntimeError("Lambda web connection is not read-only")
        connection.rollback()
        return connection
    except Exception:
        connection.close()
        raise


def connect_lambda_writer() -> Any:
    """Open a fixed-identity writable transaction as lambda_sync."""
    passfile = _passfile("LAMBDA_SYNC_PGPASSFILE", "lambda-sync.pgpass")
    connection = psycopg2.connect(
        host="127.0.0.1",
        port=LAMBDA_PORT,
        dbname=LAMBDA_DATABASE,
        user=LAMBDA_SYNC_ROLE,
        passfile=str(passfile),
        connect_timeout=5,
        application_name="lambda-daily-sync",
        options="-c default_transaction_read_only=off",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "off":
                raise RuntimeError("Lambda sync connection is not writable")
        connection.rollback()
        return connection
    except Exception:
        connection.close()
        raise
