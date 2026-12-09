import os
from datetime import date, datetime, timedelta, timezone

import psycopg2
import pytest

from backend.leagues.mls.engine import ACTIVE_CONFIG, calculate_fixture_lambda


def test_postgres_playoff_lambda_uses_only_prior_regular_season_and_audits_missing():
    dsn = os.environ.get("LAMBDA_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("CI-only real PostgreSQL service URL not configured")

    connection = psycopg2.connect(dsn)
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TEMP TABLE mls_lambda_ci_matches (
                    fixture_id BIGINT PRIMARY KEY,
                    match_date TIMESTAMPTZ NOT NULL,
                    status_short TEXT NOT NULL,
                    competition_phase TEXT NOT NULL,
                    home_team_id BIGINT NOT NULL,
                    away_team_id BIGINT NOT NULL,
                    home_goals INTEGER NOT NULL,
                    away_goals INTEGER NOT NULL
                ) ON COMMIT DROP
            """)
            first_day = date(2026, 1, 1)
            regular_rows = []
            for index in range(40):
                day = first_day + timedelta(days=index)
                home, away = ((10, 20) if index % 2 == 0 else (20, 10))
                regular_rows.append((
                    800000 + index,
                    datetime(day.year, day.month, day.day, 18, tzinfo=timezone.utc),
                    "FT", "regular_season", home, away,
                    1 + (index % 3 == 0), 1 if index % 4 else 0,
                ))
            cursor.executemany("""
                INSERT INTO mls_lambda_ci_matches
                    (fixture_id, match_date, status_short, competition_phase,
                     home_team_id, away_team_id, home_goals, away_goals)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """, regular_rows)

            playoff_day = first_day + timedelta(days=40)
            cursor.executemany("""
                INSERT INTO mls_lambda_ci_matches
                    (fixture_id, match_date, status_short, competition_phase,
                     home_team_id, away_team_id, home_goals, away_goals)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """, [
                (800100, datetime(2026, 2, 1, 18, tzinfo=timezone.utc),
                 "FT", "playoff", 10, 20, 12, 0),
                (800101, datetime(playoff_day.year, playoff_day.month, playoff_day.day, 18,
                                  tzinfo=timezone.utc),
                 "FT", "playoff", 10, 20, 2, 1),
                (800102, datetime(playoff_day.year, playoff_day.month, playoff_day.day, 20,
                                  tzinfo=timezone.utc),
                 "FT", "playoff", 30, 40, 1, 0),
            ])

            cursor.execute("""
                SELECT fixture_id::text, match_date::text,
                       to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD'),
                       home_team_id::text, away_team_id::text, home_goals, away_goals
                FROM mls_lambda_ci_matches
                WHERE status_short = 'FT'
                  AND competition_phase = 'regular_season'
                  AND match_date < %s::date
                ORDER BY match_date, fixture_id
            """, (playoff_day.isoformat(),))
            names = [column[0] for column in cursor.description]
            history = [dict(zip(names, row)) for row in cursor.fetchall()]
            assert len(history) == 40
            assert all(row["fixture_id"] not in {"800100", "800101", "800102"} for row in history)

            cursor.execute("""
                SELECT fixture_id::text, match_date::text,
                       to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD'),
                       home_team_id::text, away_team_id::text, home_goals, away_goals,
                       competition_phase
                FROM mls_lambda_ci_matches
                WHERE status_short IN ('FT', 'AET', 'PEN')
                ORDER BY match_date, fixture_id
            """)
            names = [column[0] for column in cursor.description]
            played = [dict(zip(names, row)) for row in cursor.fetchall()]

            target = next(row for row in played if row["fixture_id"] == "800101")
            playoff_lambda = calculate_fixture_lambda(history, target, ACTIVE_CONFIG)
            assert playoff_lambda is not None
            assert playoff_lambda["lambda_total"] == round(
                playoff_lambda["lambda_home"] + playoff_lambda["lambda_away"], 4
            )

            cursor.execute("""
                UPDATE mls_lambda_ci_matches
                SET home_goals = 9, away_goals = 9
                WHERE fixture_id = 800100
            """)
            cursor.execute("""
                SELECT fixture_id::text, match_date::text,
                       to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD'),
                       home_team_id::text, away_team_id::text, home_goals, away_goals
                FROM mls_lambda_ci_matches
                WHERE status_short = 'FT'
                  AND competition_phase = 'regular_season'
                  AND match_date < %s::date
                ORDER BY match_date, fixture_id
            """, (playoff_day.isoformat(),))
            names = [column[0] for column in cursor.description]
            unchanged_history = [dict(zip(names, row)) for row in cursor.fetchall()]
            assert calculate_fixture_lambda(unchanged_history, target, ACTIVE_CONFIG) == playoff_lambda

            missing_by_phase = {}
            insufficient_by_phase = {}
            for match in played:
                value = calculate_fixture_lambda(history, match, ACTIVE_CONFIG)
                phase = match["competition_phase"]
                missing_by_phase.setdefault(phase, 0)
                insufficient_by_phase.setdefault(phase, 0)
                if value is None:
                    missing_by_phase[phase] += 1
                    insufficient_by_phase[phase] += 1
            assert missing_by_phase == insufficient_by_phase
            assert missing_by_phase.get("playoff", 0) == 1
            assert insufficient_by_phase.get("playoff", 0) == 1
            assert calculate_fixture_lambda(history, target, ACTIVE_CONFIG) is not None
        connection.rollback()
    finally:
        connection.close()
