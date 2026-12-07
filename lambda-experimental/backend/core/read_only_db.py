"""Shared, fixed-identity PostgreSQL reader for Lambda Experimental."""
from __future__ import annotations

import os
from pathlib import Path

import psycopg2

PASSFILE = Path(
    os.environ.get("LAMBDA_PGPASSFILE", "/opt/lambda-experimental/.pgpass")
)


def connect_read_only():
    if not PASSFILE.is_file():
        raise RuntimeError("Dedicated PostgreSQL passfile is unavailable")
    connection = psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        dbname="elefant",
        user="cartelinho_reader",
        passfile=str(PASSFILE),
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
