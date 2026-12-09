"""Real PostgreSQL integration coverage for SQL executed by MLS calibration and shadow jobs."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets

import psycopg2
import pytest
from psycopg2.extras import Json

from backend.leagues.mls import calibration_job
from backend.leagues.mls.engine import ACTIVE_CONFIG
from backend.platform.benchmarks import mls_chronological, mls_feature_data, mls_shadow


def test_calibration_and_shadow_queries_execute_against_real_postgres(monkeypatch):
    dsn = os.environ.get("LAMBDA_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("CI-only real PostgreSQL integration test")

    admin = psycopg2.connect(dsn)
    ids = [secrets.randbelow(8_000_000_000) + 1_000_000_000 for _ in range(4)]
    previous_fixture, followup_fixture, upcoming_fixture, venue_id = ids
    now = datetime.now(timezone.utc)
    previous_day = now - timedelta(days=8)
    followup_day = now - timedelta(days=5)
    upcoming_kickoff = now + timedelta(days=2)
    candidate_version = "postgres-sql-integration-candidate"

    try:
        migration = (
            Path(__file__).resolve().parents[2]
            / "deploy" / "sql" / "007-mls-shadow-predictions.sql"
        ).read_text(encoding="utf-8")
        with admin.cursor() as cursor:
            cursor.execute(migration)
            cursor.execute(
                """
                INSERT INTO usa_mls.venues
                    (venue_id, name, city, country, latitude, longitude,
                     altitude_m, retrieved_at, payload)
                VALUES (%s, 'CI venue', 'Test city', 'USA', 39.7, -105.0,
                        1600, clock_timestamp(), '{}'::jsonb)
                ON CONFLICT (venue_id) DO NOTHING
                """,
                (venue_id,),
            )
            cursor.execute(
                """
                INSERT INTO usa_mls.teams (team_id, team_name, venue_id)
                VALUES (%s, 'CI home', %s), (%s, 'CI away', %s)
                ON CONFLICT (team_id) DO UPDATE SET venue_id = EXCLUDED.venue_id
                """,
                (previous_fixture, venue_id, followup_fixture, venue_id),
            )
            cursor.execute(
                """
                INSERT INTO usa_mls.matches
                    (fixture_id, league_id, season, match_date, status_short,
                     home_team_id, home_team_name, away_team_id, away_team_name,
                     home_goals, away_goals, venue_id, competition_phase)
                VALUES
                    (%s, 253, 2026, %s, 'FT', %s, 'CI home', %s, 'CI away',
                     1, 0, %s, 'regular_season'),
                    (%s, 253, 2026, %s, 'FT', %s, 'CI home', %s, 'CI away',
                     2, 1, %s, 'regular_season'),
                    (%s, 253, 2026, %s, 'NS', %s, 'CI home', %s, 'CI away',
                     NULL, NULL, %s, 'regular_season')
                """,
                (
                    previous_fixture, previous_day, previous_fixture, followup_fixture, venue_id,
                    followup_fixture, followup_day, previous_fixture, followup_fixture, venue_id,
                    upcoming_fixture, upcoming_kickoff, previous_fixture, followup_fixture, venue_id,
                ),
            )
            cursor.execute(
                """
                INSERT INTO usa_mls.match_events
                    (fixture_id, event_key, season, elapsed, team_id, event_type,
                     detail, retrieved_at, payload)
                VALUES
                    (%s, 'red-card', 2026, 70, %s, 'Card', 'Red Card',
                     clock_timestamp(), '{}'::jsonb),
                    (%s, 'second-yellow', 2026, 75, %s, 'Card', 'Second Yellow Card',
                     clock_timestamp(), '{}'::jsonb),
                    (%s, 'yellow-card-away', 2026, 60, %s, 'Card', 'Yellow Card',
                     clock_timestamp(), '{}'::jsonb)
                """,
                (
                    previous_fixture, previous_fixture,
                    previous_fixture, previous_fixture,
                    previous_fixture, followup_fixture,
                ),
            )
        admin.commit()

        # The production calibration readers must execute their actual SQL and
        # bind the same six/two parameters used by the scheduled jobs.
        monkeypatch.setattr(
            mls_chronological, "connect_lambda_writer", lambda: psycopg2.connect(dsn)
        )
        chronological_rows = list(mls_chronological._database_rows(2026))
        assert any(row["fixture_id"] == followup_fixture for row in chronological_rows)

        monkeypatch.setattr(
            mls_feature_data, "connect_lambda_writer", lambda: psycopg2.connect(dsn)
        )
        feature_rows = list(mls_feature_data.database_feature_rows(2026))
        feature_match = next(row for row in feature_rows if row["fixture_id"] == followup_fixture)
        assert feature_match["home_previous_red_cards"] == 2
        assert feature_match["previous_match_red_card_advantage"] == -2

        # Run every SQL statement used by the daily shadow read/write/scoring
        # cycle against PostgreSQL, including both event-pattern literals.
        shadow_read = psycopg2.connect(dsn)
        try:
            with shadow_read.cursor() as cursor:
                cursor.execute(mls_shadow.HISTORY_SQL)
                history = cursor.fetchall()
                assert any(row[0] == followup_fixture for row in history)

                cursor.execute(mls_shadow.UPCOMING_SQL)
                upcoming = cursor.fetchall()
                assert any(row[0] == upcoming_fixture for row in upcoming)

                cursor.execute(mls_shadow.CALIBRATION_REPORT_SQL)
                assert cursor.fetchall() == []
            shadow_read.rollback()
        finally:
            shadow_read.close()

        status_report = {
            "status": "completed", "engine_id": "postgres-sql-integration",
            "active_formula_changed": False, "automatic_promotion": False,
        }
        monkeypatch.setattr(
            calibration_job, "connect_lambda_writer", lambda: psycopg2.connect(dsn)
        )
        calibration_job._record_status(status_report)

        shadow_write = psycopg2.connect(dsn)
        try:
            with shadow_write.cursor() as cursor:
                cursor.execute(mls_shadow.CALIBRATION_REPORT_SQL)
                stored = cursor.fetchone()[0]
                assert stored["engine_id"] == "postgres-sql-integration"

                for role, version in (
                    ("active", ACTIVE_CONFIG.version),
                    ("candidate", candidate_version),
                ):
                    cursor.execute(mls_shadow.INSERT_SHADOW_SQL, (
                        upcoming_fixture, upcoming_kickoff, role, version,
                        now, 1.4, 0.9, 1.3, 1.0, Json({"ci": True}),
                    ))

                cursor.execute(
                    "UPDATE usa_mls.matches SET status_short='FT', home_goals=2, away_goals=1 "
                    "WHERE fixture_id=%s",
                    (upcoming_fixture,),
                )
                cursor.execute(mls_shadow.SCORE_SHADOW_SQL)
                assert cursor.rowcount == 2

                cursor.execute(
                    mls_shadow.SHADOW_SCORES_SQL,
                    (ACTIVE_CONFIG.version, candidate_version),
                )
                scored = cursor.fetchall()
                assert len(scored) == 2
                assert all(row[8:10] == (2, 1) for row in scored)
            shadow_write.commit()
        finally:
            shadow_write.close()

        # The calibration job's status-read query also executes on PostgreSQL.
        readiness = psycopg2.connect(dsn)
        try:
            with readiness.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT job_name, last_success_at, status
                    FROM common.job_status
                    WHERE job_name IN
                        ('mls_sync', 'mls_learning', 'lambda_backup', 'mls_calibration')
                    """
                )
                states = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}
                assert states["mls_calibration"][1] == "success"
            readiness.rollback()
        finally:
            readiness.close()
    finally:
        try:
            with admin.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM usa_mls.shadow_predictions WHERE fixture_id = ANY(%s)",
                    (ids[:3],),
                )
                cursor.execute(
                    "DELETE FROM usa_mls.match_events WHERE fixture_id = ANY(%s)",
                    (ids[:3],),
                )
                cursor.execute(
                    "DELETE FROM usa_mls.matches WHERE fixture_id = ANY(%s)",
                    (ids[:3],),
                )
                cursor.execute(
                    "DELETE FROM usa_mls.teams WHERE team_id = ANY(%s)",
                    (ids[:2],),
                )
                cursor.execute("DELETE FROM usa_mls.venues WHERE venue_id = %s", (venue_id,))
                cursor.execute(
                    "DELETE FROM common.job_status WHERE job_name = 'mls_calibration'"
                )
            admin.commit()
        finally:
            admin.close()
