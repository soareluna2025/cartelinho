"""Offline contract tests for the Lambda league-screen API."""
from fastapi.testclient import TestClient
from backend.platform.api.app import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["data"]["service"] == "lambda"

def test_leagues_lists_only_mls_for_now():
    response = client.get("/api/v1/leagues")
    assert response.status_code == 200
    assert response.json()["data"] == [{"id": "mls", "name": "Major League Soccer (MLS)", "country": "USA"}]

def test_overview_has_three_required_sections_and_lambda_placeholder():
    response = client.get("/api/v1/mls/overview")
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["lambda_total"] == "—"
    assert [x["id"] for x in payload["sections"]] == ["west", "east", "cup"]

def test_conference_and_cup_do_not_fabricate_teams_or_scores(monkeypatch):
    from backend.platform.api import mls_screens_routes as routes
    monkeypatch.setattr(routes, "_base", lambda: {"database": "unavailable", "tables": {}})
    west = client.get("/api/v1/mls/standings/west")
    east = client.get("/api/v1/mls/standings/east")
    cup = client.get("/api/v1/mls/cup")
    assert west.json()["data"] == []
    assert east.json()["data"] == []
    assert cup.json()["data"] == {"west": [], "final": None, "east": []}
    assert west.json()["lambda"] == "—"

def test_unknown_conference_is_empty_and_explicit():
    response = client.get("/api/v1/mls/standings/north")
    assert response.status_code == 200
    assert response.json()["error"] == "unknown_conference"

def test_team_endpoint_uses_placeholders_without_fabrication():
    response = client.get("/api/v1/mls/teams/example")
    assert response.status_code == 200
    assert response.json()["data"] == {"team_id": "example", "name": "—", "lambda": "—", "last_five": []}

def test_dashboard_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "Λ LAMBDA" in response.text
    assert "Major League Soccer (MLS)" in response.text
