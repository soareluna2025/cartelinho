"""Daily MLS Lambda recalculation entrypoint for cron/systemd timer.

Run from lambda-experimental/ with the project's dedicated virtualenv.
All PostgreSQL access is SELECT-only; only the Lambda report under data/ is written.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from backend.engines.mls_usa.lambda_engine import (
    run_chronological_engine,
    select_active_config,
    select_candidate,
)
from backend.platform.api.mls_lambda_routes import (
    _configured_league_id,
    _persist_report,
    _read_mls_history,
)


def main() -> int:
    rows = _read_mls_history()
    if not rows:
        raise RuntimeError("No completed MLS FT history returned; refusing empty learning run")
    learning = select_candidate(rows)
    active = run_chronological_engine(rows, select_active_config(learning))
    report = {
        "engine_id": "mls-usa",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_type": "scheduled_daily",
        "data_source": "PostgreSQL elefant / fixtures_history",
        "database_access": "SELECT_ONLY_TRANSACTION_READ_ONLY_VERIFIED",
        "scope": {"league_id": _configured_league_id(), "seasons": [2018, 2026], "status": "FT"},
        "matches_loaded": len(rows),
        "active_diagnostic": active,
        "learning": learning,
        "lambda_history": active["lambda_rows"],
    }
    _persist_report(report)
    print(json.dumps({
        "engine_id": "mls-usa",
        "generated_at": report["generated_at"],
        "matches_loaded": len(rows),
        "lambda_points": len(active["lambda_rows"]),
        "formula_version": active["formula_version"],
        "learning_status": learning["learning_status"],
        "promotion_status": learning["promotion_status"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
