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
    assert engine["league_id"] == "mls-usa"
    assert engine["selected"] is True
    assert engine["product_type"] == "lambda_learning_engine"
    assert engine["implementation_status"] == (
        "source_recovery_available_lambda_engine_pending"
    )
    assert engine["learning_status"] == "not_implemented"
    assert engine["prediction_features"] is False
    assert engine["betting_features"] is False


def test_engine_metadata_is_available():
    response = client.get("/api/v1/engines/mls-usa")
    assert response.status_code == 200
    assert response.json()["data"]["display_name"] == "Major League Soccer"


def test_unstarted_engine_is_never_reported_as_live_or_learning():
    response = client.get("/api/v1/engines/mls-usa/status")
    assert response.status_code == 200
    status = response.json()["data"]
    assert status["status"] == "stopped"
    assert status["learning_status"] == "not_implemented"
    assert status["data_source_status"] == "unknown"
    assert status["last_learning_run_at"] is None
    assert status["last_updated_at"] is None


def test_unknown_engine_returns_contract_error_envelope():
    response = client.get("/api/v1/engines/ecuador-ligapro")
    assert response.status_code == 404
    payload = response.json()
    assert payload["data"] is None
    assert payload["error"]["code"] == "HTTP_404"
    assert payload["error"]["message"] == "Engine not found"
