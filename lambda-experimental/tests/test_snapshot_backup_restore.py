"""Verify the custom PostgreSQL backup restores frozen MLS snapshots and job status."""
from __future__ import annotations

import os
import shutil
import subprocess
from urllib.parse import urlsplit, urlunsplit

import psycopg2
import pytest


@pytest.mark.skipif(
    not os.environ.get("LAMBDA_TEST_DATABASE_URL")
    or not shutil.which("pg_dump")
    or not shutil.which("pg_restore")
    or not shutil.which("psql"),
    reason="PostgreSQL client tools and test database URL are required",
)
def test_custom_backup_restores_lambda_snapshots_and_job_status(tmp_path):
    source_url = os.environ["LAMBDA_TEST_DATABASE_URL"]
    parsed = urlsplit(source_url)
    source_name = "lambda_backup_source_test"
    target_name = "lambda_restore_test"
    admin_url = urlunsplit((parsed.scheme, parsed.netloc, "/postgres", parsed.query, parsed.fragment))
    source_url = urlunsplit((parsed.scheme, parsed.netloc, f"/{source_name}", parsed.query, parsed.fragment))
    target_url = urlunsplit((parsed.scheme, parsed.netloc, f"/{target_name}", parsed.query, parsed.fragment))

    admin = psycopg2.connect(admin_url)
    admin.autocommit = True
    try:
        with admin.cursor() as cursor:
            cursor.execute(f'DROP DATABASE IF EXISTS "{target_name}"')
            cursor.execute(f'DROP DATABASE IF EXISTS "{source_name}"')
            cursor.execute(f'CREATE DATABASE "{source_name}"')
            cursor.execute(f'CREATE DATABASE "{target_name}"')
    finally:
        admin.close()

    source = psycopg2.connect(source_url)
    try:
        with source.cursor() as cursor:
            cursor.execute("CREATE SCHEMA IF NOT EXISTS usa_mls")
            cursor.execute("CREATE SCHEMA IF NOT EXISTS common")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS usa_mls.lambda_snapshots (
                    fixture_id BIGINT NOT NULL,
                    match_start TIMESTAMPTZ NOT NULL,
                    calculated_at TIMESTAMPTZ NOT NULL,
                    lambda_home NUMERIC(12,4) NOT NULL,
                    lambda_away NUMERIC(12,4) NOT NULL,
                    lambda_total NUMERIC(12,4) NOT NULL,
                    formula_version TEXT NOT NULL,
                    frozen_at TIMESTAMPTZ,
                    legacy_import BOOLEAN NOT NULL DEFAULT FALSE,
                    PRIMARY KEY (fixture_id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS usa_mls.lambda_snapshots_history (
                    fixture_id BIGINT NOT NULL,
                    match_start TIMESTAMPTZ NOT NULL,
                    calculated_at TIMESTAMPTZ NOT NULL,
                    lambda_home NUMERIC(12,4) NOT NULL,
                    lambda_away NUMERIC(12,4) NOT NULL,
                    lambda_total NUMERIC(12,4) NOT NULL,
                    formula_version TEXT NOT NULL,
                    frozen_at TIMESTAMPTZ,
                    legacy_import BOOLEAN NOT NULL DEFAULT FALSE,
                    archived_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (fixture_id, match_start, archived_at)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS common.job_status (
                    job_name TEXT PRIMARY KEY, status TEXT NOT NULL,
                    result JSONB NOT NULL DEFAULT '{}'::jsonb
                )
            """)
            cursor.execute("""
                INSERT INTO usa_mls.lambda_snapshots
                    (fixture_id, match_start, calculated_at, lambda_home, lambda_away,
                     lambda_total, formula_version, frozen_at, legacy_import)
                VALUES (900001, '2025-06-01T18:00:00Z', '2025-06-01T17:00:00Z',
                        1.25, 1.50, 2.75, 'fixture-backup-test', '2025-06-01T18:00:00Z', TRUE)
                ON CONFLICT (fixture_id) DO UPDATE SET
                    lambda_home=EXCLUDED.lambda_home, lambda_away=EXCLUDED.lambda_away,
                    lambda_total=EXCLUDED.lambda_total, formula_version=EXCLUDED.formula_version,
                    frozen_at=EXCLUDED.frozen_at, legacy_import=EXCLUDED.legacy_import
            """)
            cursor.execute("""
                INSERT INTO common.job_status (job_name,status,result)
                VALUES ('mls_sync','success','{"restored":true}'::jsonb)
                ON CONFLICT (job_name) DO UPDATE SET status=EXCLUDED.status,result=EXCLUDED.result
            """)
            cursor.execute("""
                INSERT INTO usa_mls.lambda_snapshots_history
                    (fixture_id, match_start, calculated_at, lambda_home, lambda_away,
                     lambda_total, formula_version, frozen_at, legacy_import)
                VALUES (900001, '2025-06-01T18:00:00Z', '2025-06-01T17:00:00Z',
                        1.25, 1.50, 2.75, 'fixture-backup-test',
                        '2025-06-01T18:00:00Z', TRUE)
            """)
            cursor.execute("""
                INSERT INTO usa_mls.lambda_snapshots
                    (fixture_id, match_start, calculated_at, lambda_home, lambda_away,
                     lambda_total, formula_version, frozen_at, legacy_import)
                VALUES (900001, '2025-06-08T18:00:00Z', '2025-06-08T17:00:00Z',
                        1.00, 1.10, 2.10, 'fixture-rescheduled-backup-test',
                        '2025-06-08T18:00:00Z', TRUE)
                ON CONFLICT (fixture_id) DO UPDATE SET
                    match_start=EXCLUDED.match_start,
                    calculated_at=EXCLUDED.calculated_at,
                    lambda_home=EXCLUDED.lambda_home, lambda_away=EXCLUDED.lambda_away,
                    lambda_total=EXCLUDED.lambda_total, formula_version=EXCLUDED.formula_version,
                    frozen_at=EXCLUDED.frozen_at, legacy_import=EXCLUDED.legacy_import
            """)
        source.commit()
    finally:
        source.close()

    dump_path = tmp_path / "lambda.dump"
    subprocess.run(["pg_dump", "--format=custom", "--no-owner", "--file", str(dump_path), source_url], check=True)
    subprocess.run(["pg_restore", "--list", str(dump_path)], check=True, capture_output=True, text=True)
    restore_sql = tmp_path / "restore.sql"
    subprocess.run(
        ["pg_restore", "--no-owner", "--file", str(restore_sql), str(dump_path)],
        check=True,
    )
    # Newer pg_dump clients emit transaction_timeout, which PostgreSQL 14
    # does not recognize. Remove only that client-version setting before replay.
    sql = restore_sql.read_text(encoding="utf-8")
    sql = "\n".join(
        line for line in sql.splitlines()
        if not line.strip().lower().startswith("set transaction_timeout")
    ) + "\n"
    restore_sql.write_text(sql, encoding="utf-8")
    subprocess.run(
        ["psql", "--set=ON_ERROR_STOP=1", "--dbname", target_url, "--file", str(restore_sql)],
        check=True,
        capture_output=True,
        text=True,
    )

    restored = psycopg2.connect(target_url)
    try:
        with restored.cursor() as cursor:
            cursor.execute("""
                SELECT fixture_id, lambda_home, lambda_away, lambda_total,
                       formula_version, frozen_at, legacy_import
                FROM usa_mls.lambda_snapshots WHERE fixture_id=900001
            """)
            current = cursor.fetchone()
            assert (
                current[0], float(current[1]), float(current[2]),
                float(current[3]), current[4],
            ) == (900001, 1.00, 1.10, 2.10, "fixture-rescheduled-backup-test")
            assert current[5] is not None
            assert current[6] is True
            cursor.execute("""
                SELECT fixture_id, lambda_home, lambda_away, lambda_total,
                       formula_version, frozen_at, legacy_import
                FROM usa_mls.lambda_snapshots_history WHERE fixture_id=900001
            """)
            archived = cursor.fetchone()
            assert (
                archived[0], float(archived[1]), float(archived[2]),
                float(archived[3]), archived[4],
            ) == (900001, 1.25, 1.50, 2.75, "fixture-backup-test")
            assert archived[5] is not None
            assert archived[6] is True
            cursor.execute("SELECT status, result->>'restored' FROM common.job_status WHERE job_name='mls_sync'")
            assert cursor.fetchone() == ("success", "true")
    finally:
        restored.close()
        admin = psycopg2.connect(admin_url)
        admin.autocommit = True
        try:
            with admin.cursor() as cursor:
                cursor.execute(f'DROP DATABASE IF EXISTS "{target_name}"')
                cursor.execute(f'DROP DATABASE IF EXISTS "{source_name}"')
        finally:
            admin.close()
