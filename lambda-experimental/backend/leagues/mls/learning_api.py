"""Operational MLS Lambda routes backed by the existing read-only database role."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg2
from fastapi import APIRouter, HTTPException

from backend.leagues.mls.engine import (
    run_chronological_engine,
    select_active_config,
    select_candidate,
)
from backend.core.read_only_db import connect_read_only
_connect_read_only = connect_read_only

router = APIRouter(prefix="/api/v1/engines/mls-usa", tags=["MLS Lambda"])
DEFAULT_LEAGUE_ID = 253


def _data_dir() -> Path:
    default_root = Path(__file__).resolve().parents[3] / "data"
    root = Path(os.environ.get("LAMBDA_MLS_DATA_DIR", str(default_root))).expanduser()
    return root / "mls-usa" / "lambda"


def _configured_league_id() -> int:
    raw_id = os.environ.get("LAMBDA_MLS_POSTGRES_LEAGUE_ID", str(DEFAULT_LEAGUE_ID))
    try:
        league_id = int(raw_id)
    except ValueError as exc:
        raise RuntimeError("LAMBDA_MLS_POSTGRES_LEAGUE_ID must be an integer") from exc
    if league_id <= 0:
        raise RuntimeError("LAMBDA_MLS_POSTGRES_LEAGUE_ID must be positive")
    return league_id


def _read_mls_history() -> list[dict[str, Any]]:
    league_id = _configured_league_id()
    connection = _connect_read_only()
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
                       home_team_name AS home_team,
                       away_team_name AS away_team,
                       home_goals,
                       away_goals
                FROM public.fixtures_history
                WHERE league_id = %s
                  AND season BETWEEN 2018 AND 2026
                  AND status_short = 'FT'
                  AND home_goals IS NOT NULL
                  AND away_goals IS NOT NULL
                  AND home_team_name IS NOT NULL
                  AND away_team_name IS NOT NULL
                  AND match_date IS NOT NULL
                ORDER BY match_date ASC, fixture_id ASC
                """,
                (league_id,),
            )
            columns = [item[0] for item in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def _atomic_json_write(destination: Path, payload: str, prefix: str) -> None:
    fd, temp_name = tempfile.mkstemp(
        prefix=prefix, suffix=".tmp", dir=destination.parent
    )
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
    directory = _data_dir()
    runs_dir = directory / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archived_path = runs_dir / (stamp + ".json")
    latest_path = directory / "latest.json"

    # Keep full history in latest.json, not duplicated in every run archive.
    history = report.get("lambda_history", [])
    archive = dict(report)
    archive.pop("lambda_history", None)
    archive["lambda_points"] = len(history)
    active = archive.get("active_diagnostic")
    if isinstance(active, dict):
        active = dict(active)
        active.pop("lambda_rows", None)
        archive["active_diagnostic"] = active

    archive_payload = json.dumps(archive, ensure_ascii=False, indent=2) + "\n"
    latest_payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    _atomic_json_write(archived_path, archive_payload, ".run-")
    _atomic_json_write(latest_path, latest_payload, ".latest-")


@router.post("/run")
def run_lambda_learning() -> dict[str, Any]:
    """Read real MLS history, calculate chronological Lambda, compare candidates."""
    try:
        rows = _read_mls_history()
        if not rows:
            raise RuntimeError("No completed MLS FT history was returned")
        learning = select_candidate(rows)
        active = run_chronological_engine(rows, select_active_config(learning))
        report = {
            "engine_id": "mls-usa",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "data_source": "PostgreSQL elefant / fixtures_history",
            "database_access": "SELECT_ONLY_TRANSACTION_READ_ONLY_VERIFIED",
            "scope": {"league_id": _configured_league_id(), "seasons": [2018, 2026], "status": "FT"},
            "matches_loaded": len(rows),
            "active_diagnostic": active,
            "learning": learning,
            "lambda_history": active["lambda_rows"],
        }
        _persist_report(report)
        return {
            "engine_id": report["engine_id"],
            "generated_at": report["generated_at"],
            "data_source": report["data_source"],
            "database_access": report["database_access"],
            "matches_loaded": report["matches_loaded"],
            "formula_version": active["formula_version"],
            "latest_historical_lambda": active["latest_historical_lambda"],
            "metrics": (learning.get("best_candidate") or {}).get("metrics"),
            "learning": learning,
            "history_points": len(active["lambda_rows"]),
            "promotion_status": learning["promotion_status"],
        }
    except (OSError, ValueError, RuntimeError, psycopg2.Error) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"MLS Lambda run unavailable: {exc}",
        ) from exc


@router.get("/latest")
def get_latest_lambda_run() -> dict[str, Any]:
    path = _data_dir() / "latest.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No MLS Lambda run exists yet")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        active = report["active_diagnostic"]
        return {
            "engine_id": report["engine_id"],
            "generated_at": report["generated_at"],
            "data_source": report["data_source"],
            "database_access": report["database_access"],
            "matches_loaded": report["matches_loaded"],
            "formula_version": active["formula_version"],
            "latest_historical_lambda": active["latest_historical_lambda"],
            "metrics": (report["learning"].get("best_candidate") or {}).get("metrics"),
            "learning": report["learning"],
            "history_points": len(report.get("lambda_history", [])),
            "promotion_status": report["learning"]["promotion_status"],
        }
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=500, detail="Stored MLS Lambda report is invalid"
        ) from exc


@router.get("/runs")
def get_learning_runs(limit: int = 30) -> dict[str, Any]:
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100")
    runs_dir = _data_dir() / "runs"
    if not runs_dir.is_dir():
        return {"engine_id": "mls-usa", "total_runs": 0, "items": []}
    items = []
    for path in sorted(runs_dir.glob("*.json"), reverse=True)[:limit]:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            active = report.get("active_diagnostic", {})
            learning = report.get("learning", {})
            items.append({
                "run_id": path.stem,
                "generated_at": report.get("generated_at"),
                "run_type": report.get("run_type", "manual"),
                "matches_loaded": report.get("matches_loaded"),
                "lambda_points": report.get("lambda_points", len(report.get("lambda_history", []))),
                "formula_version": active.get("formula_version"),
                "mae_goals": ((learning.get("best_candidate") or {}).get("metrics") or {}).get("mae_goals"),
                "learning_status": learning.get("learning_status"),
                "best_candidate": learning.get("best_candidate"),
                "promotion_status": learning.get("promotion_status"),
            })
        except (OSError, json.JSONDecodeError, TypeError):
            continue
    return {"engine_id": "mls-usa", "total_runs": len(items), "items": items}


@router.get("/history")
def get_lambda_history(limit: int = 100) -> dict[str, Any]:
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 1000")
    path = _data_dir() / "latest.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No MLS Lambda history exists yet")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        points = report.get("lambda_history", [])
        return {
            "engine_id": "mls-usa",
            "generated_at": report.get("generated_at"),
            "total_points": len(points),
            "items": points[-limit:],
        }
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="Stored MLS history is invalid") from exc
