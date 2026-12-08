"""Scheduled MLS calibration experiments; never changes the active formula."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.leagues.mls.engine import ACTIVE_CONFIG
from backend.platform.benchmarks.mls_chronological import run_database_benchmarks
from backend.platform.benchmarks.mls_feature_candidates import run_database_feature_benchmarks
from backend.platform.db.lambda_database import connect_lambda_writer


def _report_dir() -> Path:
    return Path(os.environ.get(
        "LAMBDA_MLS_CALIBRATION_REPORT_DIR",
        "/var/lib/lambda-mls-calibration",
    )).expanduser()


def _write_atomic(path: Path, payload: str) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".calibration-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _persist(report: dict[str, Any]) -> None:
    directory = _report_dir()
    directory.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    _write_atomic(directory / "latest.json", payload)
    _write_atomic(directory / f"{stamp}.json", payload)


def _record_status(report: dict[str, Any]) -> None:
    connection = connect_lambda_writer()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO common.job_status
                    (job_name, last_started_at, last_success_at, last_finished_at,
                     status, result, error_message, updated_at)
                VALUES ('mls_calibration', clock_timestamp(),
                        CASE WHEN %s = 'completed' THEN clock_timestamp() ELSE NULL END,
                        clock_timestamp(), %s, %s::jsonb, NULL, clock_timestamp())
                ON CONFLICT (job_name) DO UPDATE SET
                    last_started_at = clock_timestamp(),
                    last_success_at = CASE WHEN EXCLUDED.status = 'success'
                                           THEN clock_timestamp()
                                           ELSE common.job_status.last_success_at END,
                    last_finished_at = clock_timestamp(),
                    status = CASE WHEN EXCLUDED.status = 'completed'
                                  THEN 'success' ELSE 'partial' END,
                    result = EXCLUDED.result,
                    error_message = NULL,
                    updated_at = clock_timestamp()
                """,
                (
                    report["status"],
                    "success" if report["status"] == "completed" else "partial",
                    json.dumps(report, ensure_ascii=False, default=str),
                ),
            )
        connection.commit()
    finally:
        if not connection.closed:
            connection.close()


def run_calibration() -> dict[str, Any]:
    """Run season-separated base and feature experiments without promotion."""
    generated_at = datetime.now(timezone.utc).isoformat()
    chronological = run_database_benchmarks()
    features = run_database_feature_benchmarks()
    completed = chronological.get("status") == "completed" and features.get("status") == "completed"
    report = {
        "engine_id": "mls-usa-automatic-calibration",
        "generated_at": generated_at,
        "status": "completed" if completed else "partial",
        "test_seasons": [2024, 2025, 2026],
        "chronological_benchmark": chronological,
        "feature_benchmark": features,
        "eligible_features": features.get("eligible_features", []),
        "active_formula_version": ACTIVE_CONFIG.version,
        "active_formula_changed": False,
        "automatic_promotion": False,
        "formula_approval_required_before_promotion": True,
    }
    _persist(report)
    _record_status(report)
    return report


def main() -> int:
    report = run_calibration()
    summary = {
        "engine_id": report["engine_id"],
        "generated_at": report["generated_at"],
        "status": report["status"],
        "test_seasons": report["test_seasons"],
        "eligible_features": report["eligible_features"],
        "active_formula_version": report["active_formula_version"],
        "active_formula_changed": report["active_formula_changed"],
        "automatic_promotion": report["automatic_promotion"],
        "report_path": str(_report_dir() / "latest.json"),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
