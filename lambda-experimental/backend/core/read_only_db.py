"""Fixed-identity PostgreSQL reader for the isolated Lambda project."""
from __future__ import annotations

import os
import stat
from pathlib import Path

import psycopg2

LAMBDA_ROOT = Path("/opt/lambda-experimental").resolve()


def _passfile() -> Path:
    raw = os.environ.get("LAMBDA_SOURCE_PGPASSFILE", str(LAMBDA_ROOT / "secrets" / "source.pgpass"))
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = LAMBDA_ROOT / candidate
    path = candidate.resolve()
    try:
        path.relative_to(LAMBDA_ROOT)
    except ValueError as exc:
        raise RuntimeError("PostgreSQL passfile must remain inside Lambda Experimental") from exc
    if not path.is_file():
        raise RuntimeError("Dedicated PostgreSQL passfile is unavailable")
    metadata = path.stat()
    if stat.S_IMODE(metadata.st_mode) != 0o600:
        raise RuntimeError("PostgreSQL passfile must have mode 0600")
    if metadata.st_uid != os.geteuid():
        raise RuntimeError("PostgreSQL passfile must be owned by the Lambda service user")
    return path


def connect_read_only():
    passfile = _passfile()
    connection = psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        dbname="elefant",
        user="cartelinho_reader",
        passfile=str(passfile),
        connect_timeout=5,
        application_name="lambda-experimental",
        options="-c default_transaction_read_only=on",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise RuntimeError("PostgreSQL connection is not read-only")
        connection.rollback()
        return connection
    except Exception:
        connection.close()
        raise
