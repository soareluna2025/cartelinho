"""HTTP routes for manually running and retrieving the latest MLS data audit.

No database connection is opened at import/startup time. A connection is opened
only when POST /api/audit/mls is explicitly called.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import psycopg2
from fastapi import APIRouter, HTTPException

from backend.platform.audit.mls_postgres import MLSAuditConfig, run_mls_postgres_audit

router = APIRouter(prefix="/api/audit/mls", tags=["MLS Data Audit"])


def _report_path() -> Path:
    default_root = Path(__file__).resolve().parents[3] / "data" / "mls-usa"
    root = Path(os.environ.get("LAMBDA_MLS_DATA_DIR", str(default_root))).expanduser()
    return root / "audit" / "latest.json"


def _connect_read_only():
    host = os.environ.get("PGHOST")
    if not host:
        raise RuntimeError("PGHOST is not configured; no database connection attempted")

    passfile = Path(os.environ.get(
        "PGPASSFILE",
        "/opt/lambda-experimental/.pgpass",
    )).expanduser()
    if not passfile.is_file():
        raise RuntimeError(f"PostgreSQL password file not found: {passfile}")

    # Fixed database and least-privilege role; password is read by libpq from
    # the protected passfile and is never placed in code or report output.
    return psycopg2.connect(
        host=host,
        port=int(os.environ.get("PGPORT", "5432")),
        dbname="elefant",
        user="cartelinho_reader",
        passfile=str(passfile),
        connect_timeout=5,
        application_name="lambda-experimental-mls-audit",
        options="-c default_transaction_read_only=on",
    )


def _save_latest_report(report: dict[str, Any]) -> Path:
    destination = _report_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=".latest-",
        suffix=".tmp",
        dir=str(destination.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, destination)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return destination


@router.post("")
def run_mls_audit() -> dict[str, Any]:
    """Run one read-only audit only after an explicit dashboard/API request."""
    connection = None
    try:
        connection = _connect_read_only()
        raw_league_id = os.environ.get("LAMBDA_MLS_POSTGRES_LEAGUE_ID")
        if not raw_league_id:
            raise RuntimeError(
                "LAMBDA_MLS_POSTGRES_LEAGUE_ID is not configured; "
                "discover the internal MLS league_id before running this audit"
            )
        try:
            postgres_league_id = int(raw_league_id)
        except ValueError as exc:
            raise RuntimeError(
                "LAMBDA_MLS_POSTGRES_LEAGUE_ID must be a positive integer"
            ) from exc
        if postgres_league_id <= 0:
            raise RuntimeError(
                "LAMBDA_MLS_POSTGRES_LEAGUE_ID must be a positive integer"
            )
        report = run_mls_postgres_audit(
            connection,
            MLSAuditConfig(
                league_id=postgres_league_id,
                first_season=2024,
                last_season=2026,
            ),
        )
        _save_latest_report(report)
        return report
    except (OSError, ValueError, psycopg2.Error, RuntimeError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"MLS audit could not be completed: {exc}",
        ) from exc
    finally:
        if connection is not None and not connection.closed:
            connection.close()


@router.get("/latest")
def get_latest_mls_audit() -> dict[str, Any]:
    """Return the one retained audit report; do not trigger a new audit."""
    path = _report_path()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No MLS audit report exists yet.")
    try:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise ValueError("Stored report is not a JSON object")
        return payload
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail="The latest MLS audit report cannot be read.",
        ) from exc
