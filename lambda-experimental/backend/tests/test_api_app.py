"""Offline contract tests for the Lambda Experimental FastAPI entrypoint."""
from fastapi.testclient import TestClient

from backend.platform.api.app import app

client = TestClient(app)


def test_health_reports_process_health_without_claiming_engine_is_live():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"] == {
        "status": "ok",
        "service": "lambda-experimental",
    }
    assert payload["meta"]["api_version"] == "v1"
    assert payload["error"] is None


def test_engine_registry_contains_only_the_explicitly_selected_ecuador_engine():
    response = client.get("/api/v1/engines")
    assert response.status_code == 200
    engines = response.json()["data"]
    assert len(engines) == 1
    assert engines[0]["engine_id"] == "ecuador-ligapro"
    assert engines[0]["league_id"] == "ecuador-ligapro"
    assert engines[0]["selected"] is True


def test_engine_metadata_is_available():
    response = client.get("/api/v1/engines/ecuador-ligapro")
    assert response.status_code == 200
    assert response.json()["data"]["display_name"] == "Ecuador LigaPro"


def test_unstarted_engine_is_never_reported_as_live():
    response = client.get("/api/v1/engines/ecuador-ligapro/status")
    assert response.status_code == 200
    status = response.json()["data"]
    assert status["status"] == "stopped"
    assert status["data_source_status"] == "unknown"
    assert status["last_updated_at"] is None


def test_unknown_engine_returns_contract_error_envelope():
    response = client.get("/api/v1/engines/unknown-league")
    assert response.status_code == 404
    payload = response.json()
    assert payload["data"] is None
    assert payload["error"]["code"] == "HTTP_404"
    assert payload["error"]["message"] == "Engine not found"


def test_mls_audit_is_not_exposed_by_the_ecuador_serving_api():
    paths = {route.path for route in app.routes}
    assert "/api/audit/mls" not in paths
    assert "/api/audit/mls/latest" not in paths
