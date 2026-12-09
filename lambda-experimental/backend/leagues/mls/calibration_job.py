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
                    status = EXCLUDED.status,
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
    now = datetime.now(timezone.utc)
    generated_at = now.isoformat()
    if os.environ.get("LAMBDA_MLS_CALIBRATION_WEEKLY_ONLY") == "1":
        if now.weekday() != 0:
            return {
                "engine_id": "mls-usa-automatic-calibration",
                "generated_at": generated_at, "status": "skipped",
                "test_seasons": [2024, 2025, 2026], "eligible_features": [],
                "active_formula_version": ACTIVE_CONFIG.version,
                "active_formula_changed": False, "automatic_promotion": False,
                "formula_approval_required_before_promotion": True,
                "skip_reason": "weekly_calibration_runs_on_monday_only",
            }
        connection = connect_lambda_writer()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT job_name, last_success_at, status
                    FROM common.job_status
                    WHERE job_name IN ('mls_sync', 'mls_learning', 'lambda_backup', 'mls_calibration')
                    """
                )
                states = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}
            connection.rollback()
        finally:
            connection.close()
        required = ("mls_sync", "mls_learning", "lambda_backup")
        ready = all(
            name in states and states[name][0] is not None
            and states[name][0].astimezone(timezone.utc).date() == now.date()
            and states[name][1] == "success"
            for name in required
        )
        if not ready:
            return {
                "engine_id": "mls-usa-automatic-calibration",
                "generated_at": generated_at, "status": "skipped",
                "test_seasons": [2024, 2025, 2026], "eligible_features": [],
                "active_formula_version": ACTIVE_CONFIG.version,
                "active_formula_changed": False, "automatic_promotion": False,
                "formula_approval_required_before_promotion": True,
                "skip_reason": "daily_sync_learning_and_backup_must_succeed_first",
            }
        previous = states.get("mls_calibration")
        if previous and previous[0] and previous[0].astimezone(timezone.utc).date() == now.date():
            return {
                "engine_id": "mls-usa-automatic-calibration",
                "generated_at": generated_at, "status": "skipped",
                "test_seasons": [2024, 2025, 2026], "eligible_features": [],
                "active_formula_version": ACTIVE_CONFIG.version,
                "active_formula_changed": False, "automatic_promotion": False,
                "formula_approval_required_before_promotion": True,
                "skip_reason": "calibration_already_succeeded_today",
            }
    chronological = run_database_benchmarks()
    features = run_database_feature_benchmarks()
    completed = chronological.get("status") == "completed" and features.get("status") == "completed"
    eligible_base = chronological.get(
        "eligible_base_candidates_all_validation_and_test_seasons",
        chronological.get("eligible_base_candidates_all_validation_seasons", []),
    )
    eligible_feature = features.get("eligible_features", [])
    season_comparison = []
    for season_report in chronological.get("results", []):
        selected = season_report.get("test") or {}
        active_test = season_report.get("active_formula_test") or {}
        validation = season_report.get("validation") or {}
        active_validation = season_report.get("active_formula_validation") or {}
        paired = season_report.get("paired_evaluation") or {}
        selected_deviance = selected.get("model_poisson_deviance_per_match")
        active_deviance = active_test.get("model_poisson_deviance_per_match")
        improvement_vs_active = (
            (active_deviance - selected_deviance) / active_deviance * 100.0
            if selected_deviance is not None and active_deviance is not None
            and active_deviance > 0 else None
        )
        season_comparison.append({
            "season": season_report.get("season"),
            "selected_formula": (season_report.get("selected_parameters") or {}).get("formula_version"),
            "selected_model_kind": (season_report.get("selected_parameters") or {}).get("model_kind"),
            "selected_recency_half_life_days": (season_report.get("selected_parameters") or {}).get("recency_half_life_days"),
            "selected_prior_matches": (season_report.get("selected_parameters") or {}).get("prior_matches"),
            "selected_league_base": (season_report.get("selected_parameters") or {}).get("league_base"),
            "test_matches": selected.get("evaluated_matches"),
            "paired_test_matches": paired.get("selected_test_matches"),
            "active_test_matches": active_test.get("evaluated_matches"),
            "test_same_sample": paired.get("test_same_sample"),
            "test_12m_baseline_deviance": selected.get("baseline_12m_poisson_deviance_per_match"),
            "selected_test_deviance": selected_deviance,
            "selected_test_improvement_vs_12m_pct": selected.get("improvement_vs_12m_baseline_pct"),
            "active_test_deviance": active_deviance,
            "active_test_improvement_vs_12m_pct": active_test.get("improvement_vs_12m_baseline_pct"),
            "selected_test_improvement_vs_active_pct": (
                round(improvement_vs_active, 3) if improvement_vs_active is not None else None
            ),
            "selected_test_mean_lambda_home": selected.get("mean_lambda_home"),
            "selected_test_mean_goals_home": selected.get("mean_goals_home"),
            "selected_test_mean_lambda_away": selected.get("mean_lambda_away"),
            "selected_test_mean_goals_away": selected.get("mean_goals_away"),
            "selected_test_home_advantage_ratio": selected.get("mean_home_advantage_ratio"),
            "selected_test_lambda_bands": selected.get("lambda_bands"),
            "selected_test_rating_fit": selected.get("rating_fit"),
            "selected_test_team_ratings": selected.get("team_ratings"),
            "selected_validation_improvement_vs_12m_pct": validation.get("improvement_vs_12m_baseline_pct"),
            "active_validation_improvement_vs_12m_pct": active_validation.get("improvement_vs_12m_baseline_pct"),
        })
    eligible_candidates = (
        [{
            "kind": (
                "simultaneous_poisson_attack_defence"
                if version.startswith("mls-poisson-simultaneous-")
                else "12m_rolling_window"
            ),
            "formula_version": version,
        } for version in eligible_base]
        + [{"kind": "feature", "feature": str(item)} for item in eligible_feature]
    )
    report = {
        "engine_id": "mls-usa-automatic-calibration",
        "generated_at": generated_at,
        "status": "completed" if completed else "partial",
        "test_seasons": [2024, 2025, 2026],
        "chronological_benchmark": chronological,
        "feature_benchmark": features,
        "same_match_comparison": features.get("same_match_comparison", []),
        "eligible_features": features.get("eligible_features", []),
        "eligible_base_candidates": eligible_base,
        "eligible_base_candidates_all_validation_and_test_seasons": eligible_base,
        "base_candidate_promotion_gate": "same formula must beat 12m baseline and active formula in validation and test samples for 2024, 2025 and 2026",
        "eligible_candidates": eligible_candidates,
        "season_comparison": season_comparison,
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
        "eligible_candidates": report.get("eligible_candidates", []),
        "season_comparison": report.get("season_comparison", []),
        "same_match_comparison": report.get("same_match_comparison", []),
        "active_formula_version": report["active_formula_version"],
        "active_formula_changed": report["active_formula_changed"],
        "automatic_promotion": report["automatic_promotion"],
        "report_path": str(_report_dir() / "latest.json"),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if report["status"] in {"completed", "partial", "skipped"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
