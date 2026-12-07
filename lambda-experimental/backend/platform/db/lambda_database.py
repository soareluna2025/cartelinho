"""Connections to the isolated Lambda PostgreSQL cluster.

The source database helper remains separate and is used only by the sync process.
The application identity is fixed to lambda_app on the localhost-only Lambda cluster.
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
LAMBDA_ROLE = "lambda_app"


def _passfile() -> Path:
    raw = os.environ.get(
        "LAMBDA_APP_PGPASSFILE",
        str(LAMBDA_ROOT / "secrets" / "lambda.pgpass"),
    )
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = LAMBDA_ROOT / candidate
    path = candidate.resolve()
    try:
        path.relative_to(LAMBDA_ROOT)
    except ValueError as exc:
        raise RuntimeError("Lambda app passfile must remain inside Lambda Experimental") from exc
    if not path.is_file():
        raise RuntimeError("Dedicated Lambda app passfile is unavailable")
    metadata = path.stat()
    if stat.S_IMODE(metadata.st_mode) != 0o600:
        raise RuntimeError("Lambda app passfile must have mode 0600")
    if metadata.st_uid != os.geteuid():
        raise RuntimeError("Lambda app passfile must be owned by the Lambda service user")
    return path


def connect_lambda_read_only() -> Any:
    """Open a fixed-identity read-only transaction to the private Lambda database."""
    passfile = _passfile()
    connection = psycopg2.connect(
        host="127.0.0.1",
        port=LAMBDA_PORT,
        dbname=LAMBDA_DATABASE,
        user=LAMBDA_ROLE,
        passfile=str(passfile),
        connect_timeout=5,
        application_name="lambda-mls-web",
        options="-c default_transaction_read_only=on",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise RuntimeError("Lambda application connection is not read-only")
        connection.rollback()
        return connection
    except Exception:
        connection.close()
        raise


def connect_lambda_writer() -> Any:
    """Open the destination connection reserved for the isolated sync process."""
    passfile = _passfile()
    connection = psycopg2.connect(
        host="127.0.0.1",
        port=LAMBDA_PORT,
        dbname=LAMBDA_DATABASE,
        user=LAMBDA_ROLE,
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
