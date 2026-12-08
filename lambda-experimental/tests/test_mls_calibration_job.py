"""Unit tests for the scheduled MLS calibration wrapper."""
from __future__ import annotations

import json
from unittest.mock import MagicMock

from backend.leagues.mls import calibration_job
from backend.leagues.mls.engine import ACTIVE_CONFIG


def test_run_calibration_persists_report_without_promoting_formula(tmp_path, monkeypatch):
    chronological = {"status": "completed", "results": [{"season": 2024}]}
    features = {"status": "completed", "eligible_features": []}
    monkeypatch.setattr(calibration_job, "_report_dir", lambda: tmp_path)
    monkeypatch.setattr(calibration_job, "connect_lambda_writer", lambda: MagicMock())
    monkeypatch.setattr(calibration_job, "run_database_benchmarks", lambda: chronological)
    monkeypatch.setattr(calibration_job, "run_database_feature_benchmarks", lambda: features)

    report = calibration_job.run_calibration()

    assert report["status"] == "completed"
    assert report["active_formula_version"] == ACTIVE_CONFIG.version
    assert report["active_formula_changed"] is False
    assert report["automatic_promotion"] is False
    assert report["formula_approval_required_before_promotion"] is True
    assert report["chronological_benchmark"] == chronological
    assert report["feature_benchmark"] == features

    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest == report
    archives = list(tmp_path.glob("*.json"))
    assert len(archives) == 2
    assert any(path.name != "latest.json" for path in archives)


def test_run_calibration_marks_partial_when_one_benchmark_is_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(calibration_job, "_report_dir", lambda: tmp_path)
    monkeypatch.setattr(calibration_job, "connect_lambda_writer", lambda: MagicMock())
    monkeypatch.setattr(
        calibration_job, "run_database_benchmarks", lambda: {"status": "completed"}
    )
    monkeypatch.setattr(
        calibration_job, "run_database_feature_benchmarks", lambda: {"status": "partial"}
    )

    report = calibration_job.run_calibration()

    assert report["status"] == "partial"
    assert report["active_formula_changed"] is False
    assert report["automatic_promotion"] is False
    assert json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))["status"] == "partial"
