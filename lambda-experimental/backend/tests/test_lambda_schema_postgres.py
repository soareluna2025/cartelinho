from pathlib import Path
import os
import secrets

import psycopg2
import pytest


PROJECT = Path(__file__).resolve().parents[2]
SCHEMA_SQL = PROJECT / "deploy" / "sql" / "001-lambda-schema.sql"
CALENDAR_SQL = PROJECT / "deploy" / "sql" / "002-mls-calendar-2027.sql"
SNAPSHOT_STATUS_SQL = PROJECT / "deploy" / "sql" / "003-mls-snapshot-job-status.sql"
MATCH_EVENTS_SQL = PROJECT / "deploy" / "sql" / "004-mls-match-events.sql"
SNAPSHOT_RESCHEDULE_SQL = PROJECT / "deploy" / "sql" / "005-mls-rescheduled-snapshots.sql"
COMPETITION_ROUNDS_SQL = PROJECT / "deploy" / "sql" / "006-mls-competition-rounds.sql"


def test_lambda_schema_roles_and_snapshot_immutability_on_real_postgres():
    dsn = os.environ.get("LAMBDA_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("CI-only real PostgreSQL integration test")

    sync_password = secrets.token_urlsafe(24)
    web_password = secrets.token_urlsafe(24)
    admin = psycopg2.connect(dsn)
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS usa_mls CASCADE")
            cur.execute("DROP SCHEMA IF EXISTS common CASCADE")
            cur.execute("""
                DO $roles$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lambda_sync') THEN
                        CREATE ROLE lambda_sync LOGIN;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lambda_web') THEN
                        CREATE ROLE lambda_web LOGIN;
                    END IF;
                END
                $roles$
            """)
            cur.execute("ALTER ROLE lambda_sync PASSWORD %s", (sync_password,))
            cur.execute("ALTER ROLE lambda_web PASSWORD %s", (web_password,))
            cur.execute("GRANT CONNECT, CREATE ON DATABASE lambda_test TO lambda_sync")
            cur.execute("GRANT CONNECT ON DATABASE lambda_test TO lambda_web")
            cur.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            cur.execute("REVOKE ALL ON SCHEMA public FROM lambda_sync")
            cur.execute("REVOKE ALL ON SCHEMA public FROM lambda_web")
            cur.execute("ALTER ROLE lambda_web SET default_transaction_read_only = on")
            cur.execute("ALTER ROLE lambda_sync SET default_transaction_read_only = off")
            cur.execute("SET ROLE lambda_sync")
            cur.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
            cur.execute(CALENDAR_SQL.read_text(encoding="utf-8"))
            cur.execute(SNAPSHOT_STATUS_SQL.read_text(encoding="utf-8"))
            cur.execute(MATCH_EVENTS_SQL.read_text(encoding="utf-8"))
            cur.execute(MATCH_EVENTS_SQL.read_text(encoding="utf-8"))
            cur.execute(SNAPSHOT_RESCHEDULE_SQL.read_text(encoding="utf-8"))
            cur.execute(SNAPSHOT_RESCHEDULE_SQL.read_text(encoding="utf-8"))
            cur.execute(COMPETITION_ROUNDS_SQL.read_text(encoding="utf-8"))
            cur.execute(COMPETITION_ROUNDS_SQL.read_text(encoding="utf-8"))
            cur.execute("RESET ROLE")
            cur.execute("SELECT has_function_privilege('lambda_web', 'usa_mls.guard_lambda_snapshot_immutability()', 'EXECUTE')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT count(*) FROM usa_mls.season_calendar WHERE season_key IN ('2027-sprint', '2027-28')")
            assert cur.fetchone()[0] == 2
            cur.execute("SELECT source_url FROM usa_mls.season_calendar WHERE season_key='2027-28'")
            assert "cbssports.com" in cur.fetchone()[0]
            cur.execute("""
                INSERT INTO usa_mls.schedule
                    (fixture_id, league_id, season, match_date, status_short, status_long)
                VALUES (900002, 253, 2026, now() + interval '1 day',
                        'PST', 'Match postponed')
            """)
            cur.execute("SELECT status_short, status_long FROM usa_mls.schedule WHERE fixture_id=900002")
            assert cur.fetchone() == ("PST", "Match postponed")
            # The primary key remains fixture_id: rescheduling updates the current
            # row and archives the frozen version before replacing its kickoff.
            cur.execute("""
                INSERT INTO usa_mls.schedule
                    (fixture_id, league_id, season, match_date, status_short)
                VALUES (900005, 253, 2026, now() - interval '2 days', 'PST')
            """)
            cur.execute("""
                INSERT INTO usa_mls.lambda_snapshots
                    (fixture_id, match_start, calculated_at, lambda_home,
                     lambda_away, lambda_total, formula_version, frozen_at, legacy_import)
                VALUES (900005, now() - interval '2 days',
                        now() - interval '2 days 1 hour', 1.1, 0.9, 2.0,
                        'before-reschedule', now() - interval '2 days', TRUE)
            """)
            cur.execute("""
                UPDATE usa_mls.schedule
                SET match_date = now() + interval '2 days', status_short = 'NS'
                WHERE fixture_id = 900005
            """)
            cur.execute("""
                INSERT INTO usa_mls.lambda_snapshots
                    (fixture_id, match_start, calculated_at, lambda_home,
                     lambda_away, lambda_total, formula_version)
                SELECT 900005, match_date, now(), 1.4, 1.0, 2.4, 'after-reschedule'
                FROM usa_mls.schedule WHERE fixture_id = 900005
                ON CONFLICT (fixture_id) DO UPDATE SET
                    match_start=EXCLUDED.match_start,
                    calculated_at=EXCLUDED.calculated_at,
                    lambda_home=EXCLUDED.lambda_home,
                    lambda_away=EXCLUDED.lambda_away,
                    lambda_total=EXCLUDED.lambda_total,
                    formula_version=EXCLUDED.formula_version
                WHERE (
                    usa_mls.lambda_snapshots.frozen_at IS NULL
                    AND usa_mls.lambda_snapshots.match_start > clock_timestamp()
                ) OR (
                    usa_mls.lambda_snapshots.match_start IS DISTINCT FROM EXCLUDED.match_start
                    AND EXCLUDED.match_start > clock_timestamp()
                )
            """)
            cur.execute("SELECT count(*) FROM usa_mls.lambda_snapshots WHERE fixture_id=900005")
            assert cur.fetchone()[0] == 1
            cur.execute("""
                SELECT lambda_total, formula_version, frozen_at
                FROM usa_mls.lambda_snapshots WHERE fixture_id=900005
            """)
            current_snapshot = cur.fetchone()
            assert (float(current_snapshot[0]), current_snapshot[1], current_snapshot[2]) == (2.4, "after-reschedule", None)
            cur.execute("""
                SELECT lambda_total, formula_version, frozen_at
                FROM usa_mls.lambda_snapshots_history WHERE fixture_id=900005
            """)
            archived_snapshot = cur.fetchone()
            assert (float(archived_snapshot[0]), archived_snapshot[1]) == (2.0, "before-reschedule")
            assert archived_snapshot[2] is not None
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.lambda_snapshots_history', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.lambda_snapshots_history', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT has_table_privilege('lambda_sync', 'usa_mls.lambda_snapshots_history', 'INSERT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_column_privilege('lambda_web', 'usa_mls.schedule', 'status_short', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("""
                INSERT INTO usa_mls.matches
                    (fixture_id, league_id, season, match_date, status_short,
                     home_team_id, away_team_id, home_goals, away_goals, round, competition_phase)
                VALUES (900006, 253, 2026, now() - interval '1 day', 'FT',
                        1, 2, 1, 0, 'Regular Season - 1', 'regular_season')
            """)
            cur.execute("SELECT round, competition_phase FROM usa_mls.matches WHERE fixture_id=900006")
            assert cur.fetchone() == ("Regular Season - 1", "regular_season")
            cur.execute("""
                INSERT INTO usa_mls.lambda_snapshots
                    (fixture_id, match_start, calculated_at, lambda_home,
                     lambda_away, lambda_total, formula_version)
                VALUES (900002, now() + interval '1 day', now(),
                        1.2, 0.8, 2.0, 'test-v1')
            """)
            cur.execute("""
                UPDATE usa_mls.lambda_snapshots
                SET lambda_total = 2.1
                WHERE fixture_id = 900002
            """)
            with pytest.raises(psycopg2.errors.RaiseException):
                cur.execute("""
                    UPDATE usa_mls.lambda_snapshots
                    SET match_start = now() - interval '1 second'
                    WHERE fixture_id = 900002
                """)

            cur.execute("SELECT has_table_privilege('lambda_web', 'common.job_status', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'common.job_status', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT has_table_privilege('lambda_sync', 'common.job_status', 'INSERT')")
            assert cur.fetchone()[0] is True
            cur.execute("""
                INSERT INTO usa_mls.lambda_snapshots
                    (fixture_id, match_start, calculated_at, lambda_home,
                     lambda_away, lambda_total, formula_version, frozen_at, legacy_import)
                VALUES (900004, now() - interval '1 day', now() - interval '1 day 1 hour',
                        1.1, 0.9, 2.0, 'legacy-import-test',
                        now() - interval '1 day', TRUE)
            """)
            cur.execute("SELECT legacy_import, frozen_at IS NOT NULL FROM usa_mls.lambda_snapshots WHERE fixture_id=900004")
            assert cur.fetchone() == (True, True)
            with pytest.raises(psycopg2.errors.RaiseException):
                cur.execute("UPDATE usa_mls.lambda_snapshots SET lambda_total=2.1 WHERE fixture_id=900004")
            # A future date alone is not proof of rescheduling: the schedule row
            # must already carry exactly the same revised kickoff.
            with pytest.raises(psycopg2.errors.RaiseException):
                cur.execute("""
                    UPDATE usa_mls.lambda_snapshots
                    SET match_start = now() + interval '1 day'
                    WHERE fixture_id=900004
                """)
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.matches', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.matches', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_events', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_events', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT has_table_privilege('lambda_sync', 'usa_mls.match_events', 'INSERT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_events', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_events', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT has_table_privilege('lambda_sync', 'usa_mls.match_events', 'INSERT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_stats_xg', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.venues', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.season_calendar', 'SELECT')")
            assert cur.fetchone()[0] is True
            cur.execute("SELECT has_table_privilege('lambda_sync', 'usa_mls.matches', 'INSERT')")
            assert cur.fetchone()[0] is True
            cur.execute("""
                INSERT INTO usa_mls.standings
                    (league_id, season, group_name, team_id, team_name, rank)
                VALUES (253, 2026, 'Western Conference', 1, 'Home', 1)
            """)
            cur.execute("""
                INSERT INTO usa_mls.teams (team_id, team_name, logo, venue_id)
                VALUES (1, 'Home', 'https://example.test/home.png', 123)
            """)
            cur.execute("""
                INSERT INTO common.sync_journal (source_name, status, details)
                VALUES ('elefant+ASA', 'completed',
                        '{"source_match_count":1,"lambda_match_count":1}'::jsonb)
            """)
    finally:
        admin.close()

    from datetime import datetime, timezone
    from backend.platform.sync.mls_sync import (
        HISTORY_SQL, MATCH_EVENTS_SQL as MATCH_EVENTS_INSERT_SQL, _history_row,
        _raw_values, _write_batch,
    )

    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    history_row = {
        "fixture_id": 900001, "league_id": 253, "season": 2026,
        "match_date": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "status_short": "FT", "home_team_id": 1, "home_team_name": "Home",
        "away_team_id": 2, "away_team_name": "Away", "home_goals": 2, "away_goals": 1,
        "home_ht": 1, "away_ht": 0, "referee": "Integration Referee",
        "venue_id": 123, "venue_name": "Stadium", "venue_city": "Denver",
    }
    writer = psycopg2.connect(dsn, user="lambda_sync", password=sync_password)
    try:
        for _ in range(2):
            _write_batch(
                writer, HISTORY_SQL, [_history_row(history_row, retrieved)],
                _raw_values("elefant", "fixtures_history", [history_row], retrieved, "fixture_id"),
            )
        from psycopg2.extras import Json, execute_values
        event = (
            900001, "test-event-key", 2026, 73, 2, 1, 101, "Home Player",
            None, None, "Goal", "Normal Goal", None, "elefant", retrieved,
            Json({"fixture_id": 900001, "type": "Goal"}),
        )
        for _ in range(2):
            with writer.cursor() as cur:
                execute_values(cur, MATCH_EVENTS_INSERT_SQL, [event])
            writer.commit()
        with writer.cursor() as cur:
            cur.execute("SELECT count(*) FROM usa_mls.match_events WHERE fixture_id=900001")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT elapsed, event_type, player_name FROM usa_mls.match_events WHERE fixture_id=900001")
            assert cur.fetchone() == (73, "Goal", "Home Player")
            cur.execute("SELECT count(*) FROM usa_mls.matches WHERE fixture_id = 900001")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT home_ht, away_ht, referee FROM usa_mls.matches WHERE fixture_id=900001")
            assert cur.fetchone() == (1, 0, "Integration Referee")
            cur.execute("""
                SELECT count(*) FROM common.raw_source_records
                WHERE source_name='elefant' AND entity_type='fixtures_history'
                  AND source_id='900001' AND season=2026
            """)
            assert cur.fetchone()[0] == 1
            cur.execute("""
                INSERT INTO usa_mls.venues
                    (venue_id, name, city, country, latitude, longitude, altitude_m,
                     source_name, retrieved_at, payload)
                VALUES (123, 'Stadium', 'Denver', 'USA', 39.7392, -104.9903, 1609,
                        'elefant', now(), '{"id":123}'::jsonb)
                ON CONFLICT (venue_id) DO UPDATE SET latitude=EXCLUDED.latitude
            """)
            cur.execute("""
                INSERT INTO usa_mls.match_stats_xg
                    (fixture_id, season, home_team_id, away_team_id, home_xg,
                     away_xg, reconciliation_status, source_name, retrieved_at, payload)
                VALUES (900001, 2026, 1, 2, 1.45, 0.72, 'matched',
                        'match_stats', now(), '{"fixture_id":900001}'::jsonb)
                ON CONFLICT (fixture_id) DO UPDATE SET home_xg=EXCLUDED.home_xg
            """)
            cur.execute("SELECT count(*) FROM usa_mls.venues WHERE venue_id=123")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT count(*) FROM usa_mls.match_stats_xg WHERE fixture_id=900001")
            assert cur.fetchone()[0] == 1
            cur.execute("""
                INSERT INTO common.raw_source_records
                    (source_name, entity_type, source_id, season, retrieved_at, payload)
                VALUES ('elefant', 'match_stats', '900001:1', 2026, now(),
                        '{"fixture_id":900001,"team_id":1,"shots_on_goal":6}'::jsonb)
            """)
            benchmark_insert = """
                INSERT INTO usa_mls.test_results
                    (season, formula_version, training_cutoff, evaluation_start,
                     evaluation_end, evaluated_matches, model_poisson_deviance,
                     baseline_poisson_deviance, improvement_pct, report)
                VALUES (2026, 'integration-test', '2025-12-31', '2026-01-01',
                        '2026-01-02', 1, 0.5, 0.6, 16.6667, %s::jsonb)
                ON CONFLICT (season, formula_version, training_cutoff)
                DO UPDATE SET report = EXCLUDED.report
            """
            cur.execute(benchmark_insert, ('{"run":1}',))
            cur.execute(benchmark_insert, ('{"run":2}',))
            cur.execute("""
                SELECT count(*) FROM usa_mls.test_results
                WHERE season=2026 AND formula_version='integration-test'
            """)
            assert cur.fetchone()[0] == 1
        writer.commit()
    finally:
        writer.close()

    from backend.platform.db.lambda_preflight import run_lambda_preflight

    preflight_connection = psycopg2.connect(dsn, user="lambda_web", password=web_password)
    preflight_connection.autocommit = True
    report = run_lambda_preflight(lambda: preflight_connection)
    assert report["ready"] is True, report
    assert report["finished_matches"] == 1

    web = psycopg2.connect(dsn, user="lambda_web", password=web_password)
    web.autocommit = True
    try:
        with web.cursor() as cur:
            cur.execute("SHOW transaction_read_only")
            assert cur.fetchone()[0] == "on"
            cur.execute("SELECT fixture_id FROM usa_mls.matches WHERE fixture_id = 900001")
            assert cur.fetchone() == (900001,)
            cur.execute("SELECT venue_id FROM usa_mls.matches WHERE fixture_id = 900001")
            assert cur.fetchone() == (123,)
            cur.execute("SELECT count(*) FROM usa_mls.match_events WHERE fixture_id = 900001")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT count(*) FROM usa_mls.match_events WHERE fixture_id = 900001")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_events', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT count(*) FROM usa_mls.match_stats_xg WHERE fixture_id = 900001")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT payload->>'shots_on_goal' FROM common.raw_source_records WHERE entity_type='match_stats' AND source_id='900001:1'")
            assert cur.fetchone() == ("6",)
            cur.execute("SELECT count(*) FROM usa_mls.venues WHERE venue_id = 123")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.match_stats_xg', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SELECT has_table_privilege('lambda_web', 'usa_mls.venues', 'INSERT')")
            assert cur.fetchone()[0] is False
            cur.execute("SET default_transaction_read_only = off")
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cur.execute("""
                    INSERT INTO usa_mls.matches
                        (fixture_id, league_id, status_short)
                    VALUES (900003, 253, 'FT')
                """)
    finally:
        web.close()
