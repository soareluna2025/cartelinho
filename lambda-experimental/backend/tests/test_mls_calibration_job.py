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
    assert report["active_formula_version"] == "mls-lambda-w20-p8-all-phases-v2"
    assert report["active_formula_changed"] is False
    assert report["automatic_promotion"] is False
    assert json.loads((tmp_path / "latest.json").read_text()) == report
    archives = list(tmp_path.glob("*.json"))
    assert len(archives) == 2


def test_calibration_report_exposes_paired_active_test_comparison(monkeypatch, tmp_path):
    monkeypatch.setenv("LAMBDA_MLS_CALIBRATION_REPORT_DIR", str(tmp_path))
    monkeypatch.setattr(calibration_job, "connect_lambda_writer", lambda: MagicMock())
    monkeypatch.setattr(calibration_job, "run_database_benchmarks", lambda: {
        "status": "completed",
        "eligible_base_candidates_all_validation_seasons": ["mls-lambda-12m-w20-p12-experiment"],
        "results": [{
            "season": 2026,
            "selected_parameters": {
                "formula_version": "mls-lambda-12m-w20-p12-experiment",
                "league_base": "12m",
                "model_kind": "opponent_adjusted",
                "recency_half_life_days": 180,
                "prior_matches": 12.0,
            },
            "test": {
                "evaluated_matches": 500,
                "model_poisson_deviance_per_match": 2.2,
                "baseline_12m_poisson_deviance_per_match": 2.3,
                "improvement_vs_12m_baseline_pct": 4.348,
                "mean_lambda_home": 1.5,
                "mean_goals_home": 1.4,
                "mean_lambda_away": 1.1,
                "mean_goals_away": 1.0,
                "mean_home_advantage_ratio": 1.35,
                "lambda_bands": {"low": {"matches": 10}},
                "rating_fit": {"data_leakage": False, "training_matches": 350},
                "team_ratings": {"A": {"attack": 1.2, "defence_strength": 1.1}},
            },
            "active_formula_test": {
                "evaluated_matches": 500,
                "model_poisson_deviance_per_match": 2.4,
                "improvement_vs_12m_baseline_pct": -4.348,
            },
            "paired_evaluation": {
                "test_same_sample": True,
                "selected_test_matches": 500,
            },
        }],
    })
    monkeypatch.setattr(calibration_job, "run_database_feature_benchmarks", lambda: {
        "status": "completed", "eligible_features": [],
    })

    report = calibration_job.run_calibration()
    comparison = report["season_comparison"][0]

    assert comparison["test_same_sample"] is True
    assert comparison["paired_test_matches"] == 500
    assert comparison["active_test_matches"] == 500
    assert comparison["selected_test_improvement_vs_active_pct"] == 8.333
    assert comparison["selected_model_kind"] == "opponent_adjusted"
    assert comparison["selected_recency_half_life_days"] == 180
    assert comparison["selected_test_mean_lambda_home"] == 1.5
    assert comparison["selected_test_home_advantage_ratio"] == 1.35
    assert comparison["selected_test_lambda_bands"]["low"]["matches"] == 10
    assert comparison["selected_test_rating_fit"]["data_leakage"] is False
    assert comparison["selected_test_team_ratings"]["A"]["attack"] == 1.2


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
        "active_formula_version": "mls-lambda-w20-p8-all-phases-v2",
        "active_formula_changed": False,
        "automatic_promotion": False,
    })
    assert calibration_job.main() == 0
