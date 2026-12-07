"""MLS Lambda run/report API. Active W20/P8 is fixed; no candidate auto-promotion."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg2
from fastapi import APIRouter, HTTPException

from backend.platform.db.lambda_database import connect_lambda_read_only as connect_read_only
from backend.leagues.mls.engine import ACTIVE_CONFIG, run_chronological_engine
from backend.leagues.mls.snapshots import persist_pre_match_snapshots

router = APIRouter(prefix="/api/v1/engines/mls-usa", tags=["MLS Lambda"])
DEFAULT_LEAGUE_ID = 253


def _data_dir() -> Path:
    default_root = Path(__file__).resolve().parents[3] / "data"
    root = Path(os.environ.get("LAMBDA_MLS_DATA_DIR", str(default_root))).expanduser()
    return root / "mls-usa" / "lambda"


def _configured_league_id() -> int:
    try:
        value = int(os.environ.get("LAMBDA_MLS_POSTGRES_LEAGUE_ID", str(DEFAULT_LEAGUE_ID)))
    except ValueError as exc:
        raise RuntimeError("LAMBDA_MLS_POSTGRES_LEAGUE_ID must be an integer") from exc
    if value <= 0:
        raise RuntimeError("LAMBDA_MLS_POSTGRES_LEAGUE_ID must be positive")
    return value


def _read_mls_history() -> list[dict[str, Any]]:
    connection = connect_read_only()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise RuntimeError("Database transaction is not read-only")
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
                  AND match_date IS NOT NULL
                  AND home_team_id IS NOT NULL AND away_team_id IS NOT NULL
                  AND home_goals IS NOT NULL AND away_goals IS NOT NULL
                ORDER BY match_date ASC, fixture_id ASC
                """,
                (_configured_league_id(),),
            )
            names = [item[0] for item in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()]
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def _read_upcoming_fixtures() -> tuple[list[dict[str, Any]], str]:
    connection = connect_read_only()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """
                SELECT MAX(season)
                FROM usa_mls.standings
                WHERE league_id = %s
                  AND group_name IN ('Western Conference', 'Eastern Conference')
                """,
                (_configured_league_id(),),
            )
            season_row = cursor.fetchone()
            season = season_row[0] if season_row else None
            if season is None:
                return [], "no_current_season"
            cursor.execute(
                """
                SELECT fixture_id::text AS fixture_id,
                       match_date::text AS match_date,
                       to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
                       home_team_id::text AS home_team_id,
                       away_team_id::text AS away_team_id
                FROM usa_mls.schedule
                WHERE league_id = %s AND season = %s AND match_date > NOW()
                ORDER BY match_date ASC, fixture_id ASC
                """,
                (_configured_league_id(), season),
            )
            names = [item[0] for item in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()], "available"
    except psycopg2.Error:
        return [], "permission_denied"
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def _atomic_json_write(destination: Path, payload: str, prefix: str) -> None:
    fd, temp_name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, destination)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _persist_report(report: dict[str, Any]) -> None:
    directory = _data_dir() / "historical"
    runs_dir = directory / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archive = dict(report)
    history = archive.pop("lambda_history", [])
    archive["lambda_points"] = len(history)
    payload = json.dumps(archive, ensure_ascii=False, indent=2) + "\n"
    latest_payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    _atomic_json_write(runs_dir / (stamp + ".json"), payload, ".run-")
    _atomic_json_write(directory / "latest.json", latest_payload, ".latest-")


def _run() -> dict[str, Any]:
    rows = _read_mls_history()
    if not rows:
        raise RuntimeError("No completed MLS FT history was returned")
    active = run_chronological_engine(rows, ACTIVE_CONFIG)
    fixtures, fixtures_access = _read_upcoming_fixtures()
    snapshots = persist_pre_match_snapshots(rows, fixtures, _data_dir())
    report = {
        "engine_id": "mls-usa",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_type": "manual_or_scheduled",
        "data_source": "Lambda PostgreSQL / usa_mls.matches",
        "database_access": "LAMBDA_WEB_SELECT_ONLY_TRANSACTION_READ_ONLY_VERIFIED",
        "scope": {"league_id": _configured_league_id(), "status": "FT"},
        "matches_loaded": len(rows),
        "formula_version": ACTIVE_CONFIG.version,
        "active_diagnostic": active,
        "metrics": active.get("metrics"),
        "fixtures_access": fixtures_access,
        "scheduled_snapshots": snapshots,
        "lambda_history": active.get("lambda_rows", []),
        "promotion_status": "fixed_active_formula_no_automatic_promotion",
    }
    _persist_report(report)
    return report


@router.post("/run")
def run_lambda_learning() -> dict[str, Any]:
    try:
        report = _run()
        return {
            "engine_id": report["engine_id"],
            "generated_at": report["generated_at"],
            "matches_loaded": report["matches_loaded"],
            "formula_version": report["formula_version"],
            "metrics": report["metrics"],
            "history_points": len(report["lambda_history"]),
            "fixtures_access": report["fixtures_access"],
            "scheduled_snapshots": report["scheduled_snapshots"],
            "promotion_status": report["promotion_status"],
        }
    except (OSError, ValueError, RuntimeError, psycopg2.Error) as exc:
        raise HTTPException(status_code=503, detail=f"MLS Lambda run unavailable: {exc}") from exc


@router.get("/latest")
def get_latest_lambda_run() -> dict[str, Any]:
    path = _data_dir() / "historical" / "latest.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No MLS Lambda run exists yet")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        return {key: report.get(key) for key in (
            "engine_id", "generated_at", "matches_loaded", "formula_version",
            "metrics", "fixtures_access", "scheduled_snapshots", "promotion_status"
        )}
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="Stored MLS report is invalid") from exc


@router.get("/history")
def get_lambda_history(limit: int = 100) -> dict[str, Any]:
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 1000")
    path = _data_dir() / "historical" / "latest.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No retroactive MLS Lambda history exists")
    report = json.loads(path.read_text(encoding="utf-8"))
    points = report.get("lambda_history", [])
    return {"engine_id": "mls-usa", "total_points": len(points), "items": points[-limit:]}
