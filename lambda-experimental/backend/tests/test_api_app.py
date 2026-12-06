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
