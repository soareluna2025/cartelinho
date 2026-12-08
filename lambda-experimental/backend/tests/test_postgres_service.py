import os

import psycopg2
import pytest


def test_ci_uses_production_major_postgresql_server():
    dsn = os.environ.get("LAMBDA_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("CI-only test: isolated PostgreSQL service URL not configured")
    connection = psycopg2.connect(dsn)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version_num")
            version_num = int(cursor.fetchone()[0])
            assert version_num // 10000 == 14, (
                f"Expected PostgreSQL 14 to match production, got server_version_num={version_num}"
            )
            cursor.execute("CREATE TEMP TABLE lambda_ci_probe (value integer)")
            cursor.execute("INSERT INTO lambda_ci_probe VALUES (42)")
            cursor.execute("SELECT value FROM lambda_ci_probe")
            assert cursor.fetchone() == (42,)
        connection.rollback()
    finally:
        connection.close()
