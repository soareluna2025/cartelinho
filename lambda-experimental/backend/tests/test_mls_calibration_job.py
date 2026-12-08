import json
from unittest.mock import MagicMock

from backend.leagues.mls import calibration_job


def test_run_calibration_persists_report_without_changing_active_formula(monkeypatch, tmp_path):
    monkeypatch.setenv("LAMBDA_MLS_CALIBRATION_REPORT_DIR", str(tmp_path))
    monkeypatch.setattr(calibration_job, "connect_lambda_writer", lambda: MagicMock())
    monkeypatch.setattr(calibration_job, "run_database_benchmarks", lambda: {
        "status": "completed", "active_formula_changed": False,
    })
    monkeypatch.setattr(calibration_job, "run_database_feature_benchmarks", lambda: {
        "status": "completed", "eligible_features": [],
        "active_formula_changed": False,
    })

    report = calibration_job.run_calibration()

    assert report["status"] == "completed"
    assert report["active_formula_version"] == "mls-lambda-w20-p8-v1"
    assert report["active_formula_changed"] is False
    assert report["automatic_promotion"] is False
    assert json.loads((tmp_path / "latest.json").read_text()) == report
    archives = list(tmp_path.glob("*.json"))
    assert len(archives) == 2


def test_run_calibration_reports_partial_when_experiment_is_incomplete(monkeypatch, tmp_path):
    monkeypatch.setenv("LAMBDA_MLS_CALIBRATION_REPORT_DIR", str(tmp_path))
    monkeypatch.setattr(calibration_job, "connect_lambda_writer", lambda: MagicMock())
    monkeypatch.setattr(calibration_job, "run_database_benchmarks", lambda: {
        "status": "completed",
    })
    monkeypatch.setattr(calibration_job, "run_database_feature_benchmarks", lambda: {
        "status": "partial", "eligible_features": [],
    })

    report = calibration_job.run_calibration()

    assert report["status"] == "partial"
    assert report["active_formula_changed"] is False
    assert report["automatic_promotion"] is False


def test_partial_calibration_exit_code_is_nonfatal(monkeypatch):
    monkeypatch.setattr(calibration_job, "run_calibration", lambda: {
        "engine_id": "mls-usa-automatic-calibration",
        "generated_at": "2026-12-08T00:00:00+00:00",
        "status": "partial",
        "test_seasons": [2024, 2025, 2026],
        "eligible_features": [],
        "eligible_candidates": [],
        "season_comparison": [],
        "active_formula_version": "mls-lambda-w20-p8-v1",
        "active_formula_changed": False,
        "automatic_promotion": False,
    })
    assert calibration_job.main() == 0
