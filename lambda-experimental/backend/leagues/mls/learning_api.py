"""Read-only MLS learning status API; only the lambda_sync job writes state."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg2
from fastapi import APIRouter, HTTPException

from backend.platform.db.lambda_database import (
    connect_lambda_read_only,
    connect_lambda_writer,
)
from backend.leagues.mls.engine import ACTIVE_CONFIG, calculate_fixture_lambda, run_chronological_engine
from backend.leagues.mls.snapshots import persist_database_snapshots

router = APIRouter(prefix="/api/v1/engines/mls-usa", tags=["MLS Lambda"])
DEFAULT_LEAGUE_ID = 253


def _data_dir() -> Path:
    default_root = Path(__file__).resolve().parents[3] / "data"
    return Path(os.environ.get("LAMBDA_MLS_DATA_DIR", str(default_root))).expanduser()


def _configured_league_id() -> int:
    value = int(os.environ.get("LAMBDA_MLS_POSTGRES_LEAGUE_ID", str(DEFAULT_LEAGUE_ID)))
    if value <= 0:
        raise RuntimeError("LAMBDA_MLS_POSTGRES_LEAGUE_ID must be positive")
    return value


def _rows(cursor: Any) -> list[dict[str, Any]]:
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _read_mls_history(cursor: Any) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT fixture_id::text AS fixture_id,
               match_date::text AS match_date,
               to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
               home_team_id::text AS home_team_id,
               away_team_id::text AS away_team_id,
               home_goals, away_goals
        FROM usa_mls.matches
        WHERE league_id = %s AND status_short = 'FT'
          AND competition_phase = 'regular_season'
          AND match_date IS NOT NULL
          AND home_team_id IS NOT NULL AND away_team_id IS NOT NULL
          AND home_goals IS NOT NULL AND away_goals IS NOT NULL
        ORDER BY match_date ASC, fixture_id ASC
        """,
        (_configured_league_id(),),
    )
    return _rows(cursor)


def _read_upcoming_fixtures(cursor: Any) -> tuple[list[dict[str, Any]], str]:
    """Read every future MLS fixture, including next-season fixtures.

    Standings only describe the latest published table and must not gate the
    schedule horizon: the next season can be published before its standings.
    """
    cursor.execute(
        """
        SELECT fixture_id::text AS fixture_id,
               match_date::text AS match_date,
               to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
               home_team_id::text AS home_team_id,
               away_team_id::text AS away_team_id
        FROM usa_mls.schedule
        WHERE league_id = %s
          AND match_date > NOW()
          AND UPPER(BTRIM(COALESCE(status_short, 'NS'))) NOT IN
              ('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')
        ORDER BY match_date ASC, fixture_id ASC
        """,
        (_configured_league_id(),),
    )
    return _rows(cursor), "available"


def _played_lambda_coverage(cursor: Any, history_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Count 12-month completed matches without frozen or strictly pre-match Lambda."""
    cursor.execute(
        """
        SELECT m.fixture_id::text AS fixture_id,
               m.match_date::text AS match_date,
               to_char(m.match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
               m.home_team_id::text AS home_team_id,
               m.away_team_id::text AS away_team_id,
               m.home_goals, m.away_goals,
               COALESCE(m.competition_phase, 'unknown') AS competition_phase,
               s.lambda_home, s.lambda_away, s.lambda_total
        FROM usa_mls.matches AS m
        LEFT JOIN usa_mls.lambda_snapshots AS s
               ON s.fixture_id = m.fixture_id
              AND s.match_start = m.match_date
              AND s.calculated_at < s.match_start
              AND s.frozen_at IS NOT NULL
        WHERE m.league_id = %s
          AND m.status_short IN ('FT', 'AET', 'PEN')
          AND m.match_date >= NOW() - INTERVAL '12 months'
          AND m.match_date <= NOW()
          AND m.home_team_id IS NOT NULL
          AND m.away_team_id IS NOT NULL
          AND m.home_goals IS NOT NULL
          AND m.away_goals IS NOT NULL
        ORDER BY m.match_date ASC, m.fixture_id ASC
        """,
        (_configured_league_id(),),
    )
    names = [item[0] for item in cursor.description]
    matches = [dict(zip(names, row)) for row in cursor.fetchall()]
    phases = ("regular_season", "playoff", "cup", "unknown")
    without_lambda = {phase: 0 for phase in phases}
    insufficient_history = {phase: 0 for phase in phases}
    with_lambda = {phase: 0 for phase in phases}
    for match in matches:
        phase = str(match.get("competition_phase") or "unknown")
        if phase not in without_lambda:
            without_lambda[phase] = 0
            insufficient_history[phase] = 0
            with_lambda[phase] = 0
        has_snapshot = all(
            match.get(key) is not None
            for key in ("lambda_home", "lambda_away", "lambda_total")
        )
        calculated = (
            {"lambda_home": match["lambda_home"], "lambda_away": match["lambda_away"],
             "lambda_total": match["lambda_total"]}
            if has_snapshot else calculate_fixture_lambda(history_rows, match, ACTIVE_CONFIG)
        )
        if calculated is None:
            without_lambda[phase] += 1
            insufficient_history[phase] += 1
        else:
            with_lambda[phase] += 1
    return {
        "window": "previous_12_calendar_months",
        "played_matches": len(matches),
        "with_lambda_by_phase": with_lambda,
        "without_lambda_by_phase": without_lambda,
        "without_lambda_due_to_insufficient_history_by_phase": insufficient_history,
        "exception": "only matches without sufficient regular-season history may lack Lambda",
    }


def _upsert_job_status(cursor: Any, status: str, result: dict[str, Any],
                       error: str | None = None) -> None:
    cursor.execute(
        """
        INSERT INTO common.job_status
            (job_name, last_started_at, last_success_at, last_finished_at,
             status, result, error_message, updated_at)
        VALUES ('mls_learning', clock_timestamp(),
                CASE WHEN %s = 'success' THEN clock_timestamp() ELSE NULL END,
                clock_timestamp(), %s, %s::jsonb, %s, clock_timestamp())
        ON CONFLICT (job_name) DO UPDATE SET
            last_started_at = clock_timestamp(),
            last_success_at = CASE WHEN EXCLUDED.status = 'success'
                                   THEN clock_timestamp()
                                   ELSE common.job_status.last_success_at END,
            last_finished_at = clock_timestamp(),
            status = EXCLUDED.status,
            result = EXCLUDED.result,
            error_message = EXCLUDED.error_message,
            updated_at = clock_timestamp()
        """,
        (status, status, json.dumps(result, ensure_ascii=False, default=str), error),
    )


def run_learning_job() -> dict[str, Any]:
    """Run the scheduled learning job as lambda_sync; web routes never write."""
    connection = connect_lambda_writer()
    try:
        with connection.cursor() as cursor:
            rows = _read_mls_history(cursor)
            if not rows:
                raise RuntimeError("No completed MLS FT history was returned")
            active = run_chronological_engine(rows, ACTIVE_CONFIG)
            fixtures, fixtures_access = _read_upcoming_fixtures(cursor)
            snapshots = persist_database_snapshots(
                cursor, rows, fixtures, _data_dir()
            )
            played_lambda_coverage = _played_lambda_coverage(cursor, rows)
            report = {
                "engine_id": "mls-usa",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "matches_loaded": len(rows),
                "formula_version": ACTIVE_CONFIG.version,
                "metrics": active.get("metrics"),
                "fixtures_access": fixtures_access,
                "scheduled_snapshots": snapshots,
                "played_lambda_coverage_12m": played_lambda_coverage,
                "promotion_status": "fixed_active_formula_no_automatic_promotion",
                "active_formula_changed": False,
            }
            _upsert_job_status(cursor, "success", report)
        connection.commit()
        return report
    except Exception as exc:
        connection.rollback()
        try:
            with connection.cursor() as cursor:
                _upsert_job_status(cursor, "failed", {}, f"{type(exc).__name__}: {exc}"[:1000])
            connection.commit()
        except Exception:
            connection.rollback()
        raise
    finally:
        if not connection.closed:
            connection.close()


@router.get("/latest")
def get_latest_lambda_run() -> dict[str, Any]:
    connection = connect_lambda_read_only()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT last_started_at, last_success_at, last_finished_at,
                       status, result, error_message
                FROM common.job_status WHERE job_name = 'mls_learning'
                """
            )
            row = cursor.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="No MLS Lambda run exists yet")
            return {
                "last_started_at": row[0], "last_success_at": row[1],
                "last_finished_at": row[2], "status": row[3],
                "result": row[4], "error_message": row[5],
            }
    finally:
        connection.rollback()
        connection.close()


@router.get("/history")
def get_lambda_history(limit: int = 100) -> dict[str, Any]:
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 1000")
    connection = connect_lambda_read_only()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT season, formula_version, training_cutoff, evaluation_start,
                       evaluation_end, evaluated_matches, improvement_pct, created_at
                FROM usa_mls.test_results
                ORDER BY created_at DESC LIMIT %s
                """,
                (limit,),
            )
            names = [item[0] for item in cursor.description]
            return {"engine_id": "mls-usa", "items": [
                dict(zip(names, row)) for row in cursor.fetchall()
            ]}
    finally:
        connection.rollback()
        connection.close()


@router.post("/run")
def run_lambda_learning() -> dict[str, Any]:
    raise HTTPException(status_code=405, detail="MLS recalculation is systemd-job-only")
