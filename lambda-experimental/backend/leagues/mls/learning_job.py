"""Daily MLS Lambda recalculation and immutable pre-match snapshots."""
from __future__ import annotations

import json

from backend.leagues.mls.learning_api import run_learning_job
from backend.platform.benchmarks.mls_shadow import run_shadow_cycle


def main() -> int:
    report = run_learning_job()
    try:
        shadow = run_shadow_cycle()
    except Exception as exc:
        shadow = {"status": "error", "error": str(exc), "active_formula_changed": False}
    print(json.dumps({
        "engine_id": report["engine_id"],
        "generated_at": report["generated_at"],
        "matches_loaded": report["matches_loaded"],
        "formula_version": report["formula_version"],
        "metrics": report["metrics"],
        "fixtures_access": report["fixtures_access"],
        "scheduled_snapshots": report["scheduled_snapshots"],
        "played_lambda_coverage_12m": report.get("played_lambda_coverage_12m", {}),
        "promotion_status": report["promotion_status"],
        "shadow": shadow,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
