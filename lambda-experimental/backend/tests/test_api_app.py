"""Offline contract tests for the Lambda-learning FastAPI entrypoint."""
from fastapi.testclient import TestClient

from backend.platform.api.app import app

client = TestClient(app)


def test_health_reports_process_health_without_claiming_engine_is_learning():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"] == {
        "status": "ok",
        "service": "lambda-experimental",
    }
    assert payload["meta"]["api_version"] == "v1"
    assert payload["error"] is None


def test_engine_registry_contains_only_the_first_selected_mls_engine():
    response = client.get("/api/v1/engines")
    assert response.status_code == 200
    engines = response.json()["data"]
    assert len(engines) == 1
    engine = engines[0]
    assert engine["engine_id"] == "mls-usa"
    assert engine["selected"] is True
    assert engine["product_type"] == "lambda_learning_engine"
    assert engine["implementation_status"] == "lambda_engine_and_dashboard_implemented"
    assert engine["learning_status"] == "daily_job_code_ready_timer_not_installed"
    assert engine["prediction_features"] is False
    assert engine["betting_features"] is False


def test_engine_metadata_is_available():
    response = client.get("/api/v1/engines/mls-usa")
    assert response.status_code == 200
    assert response.json()["data"]["display_name"] == "Major League Soccer"


def test_engine_status_reports_persisted_state_without_claiming_a_database_connection():
    response = client.get("/api/v1/engines/mls-usa/status")
    assert response.status_code == 200
    status = response.json()["data"]
    assert status["status"] == "available"
    assert status["scheduled_automation"] == "configured_in_repository_not_installed"
    assert status["learning_status"] in (
        "ready_to_run",
        "candidate_comparison_complete",
        "insufficient_data",
        "chronological_holdout_selection_complete",
        "insufficient_validation_history",
        "report_error",
    )
    assert status["data_source_status"] in (
        "not_yet_checked",
        "verified_read_only_on_last_run",
        "latest_report_invalid",
    )
    assert status["last_learning_run_at"] is None or isinstance(
        status["last_learning_run_at"], str
    )


def test_unknown_engine_returns_contract_error_envelope():
    response = client.get("/api/v1/engines/ecuador-ligapro")
    assert response.status_code == 404
    payload = response.json()
    assert payload["data"] is None
    assert payload["error"]["code"] == "HTTP_404"
    assert payload["error"]["message"] == "Engine not found"


def test_dashboard_is_served_from_the_frontend_directory():
    response = client.get("/")
    assert response.status_code == 200
    assert "Lambda Experimental" in response.text
    assert "Rulează calculul pe date reale" in response.text


def test_lambda_api_does_not_label_in_sample_mae_as_holdout_validation(monkeypatch):
    from backend.platform.api import mls_lambda_routes as routes

    captured = {}
    monkeypatch.setattr(routes, "_read_mls_history", lambda: [{"fixture_id": "1"}])
    monkeypatch.setattr(routes, "_configured_league_id", lambda: 253)
    monkeypatch.setattr(
        routes,
        "select_candidate",
        lambda rows: {
            "best_candidate": None,
            "promotion_status": "no_candidate_selected_insufficient_validation",
            "learning_status": "insufficient_validation_history",
        },
    )
    monkeypatch.setattr(routes, "select_active_config", lambda learning: object())
    monkeypatch.setattr(
        routes,
        "run_chronological_engine",
        lambda rows, config: {
            "formula_version": "mls-lambda-w20-p8",
            "latest_historical_lambda": None,
            "metrics": {"mae_goals": 1.234, "evaluation": "in_sample_diagnostic"},
            "lambda_rows": [],
        },
    )
    monkeypatch.setattr(routes, "_persist_report", lambda report: captured.update(report))

    response = client.post("/api/v1/engines/mls-usa/run")

    assert response.status_code == 200
    assert response.json()["metrics"] is None
    assert captured["active_diagnostic"]["metrics"]["evaluation"] == "in_sample_diagnostic"
    assert captured["learning"]["best_candidate"] is None


def test_lambda_data_directory_honors_shared_data_root_environment(monkeypatch, tmp_path):
    from backend.platform.api.mls_lambda_routes import _data_dir

    monkeypatch.setenv("LAMBDA_MLS_DATA_DIR", str(tmp_path))
    assert _data_dir() == tmp_path / "mls-usa" / "lambda"


def test_persisted_run_archives_do_not_duplicate_full_lambda_history(monkeypatch, tmp_path):
    import json
    from backend.platform.api import mls_lambda_routes as routes

    monkeypatch.setattr(routes, "_data_dir", lambda: tmp_path)
    report = {
        "engine_id": "mls-usa",
        "generated_at": "2026-12-06T00:00:00+00:00",
        "active_diagnostic": {
            "formula_version": "mls-lambda-w20-p8",
            "matches_calculated": 1,
            "lambda_rows": [{"fixture_id": "1"}],
        },
        "learning": {"promotion_status": "not_promoted"},
        "lambda_history": [{"fixture_id": "1", "lambda_total": 2.5}],
    }

    routes._persist_report(report)

    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    archives = list((tmp_path / "runs").glob("*.json"))
    assert latest["lambda_history"] == report["lambda_history"]
    assert len(archives) == 1
    archived = json.loads(archives[0].read_text(encoding="utf-8"))
    assert "lambda_history" not in archived
    assert "lambda_rows" not in archived["active_diagnostic"]
    assert archived["lambda_points"] == 1
