"""Offline contract tests for the Lambda league-screen API."""
from datetime import datetime, timezone
from unittest.mock import MagicMock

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
    assert response.json()["data"] == [
        {"id": "mls", "name": "Major League Soccer (MLS)", "country": "USA"}
    ]


def test_overview_has_three_required_sections_and_no_database_schema(monkeypatch):
    from backend.leagues.mls import screens
    monkeypatch.setattr(screens, "_database_status", lambda: "connected_read_only")
    response = client.get("/api/v1/mls/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["lambda_total"] == "—"
    assert [item["id"] for item in payload["data"]["sections"]] == ["west", "east", "cup"]
    assert payload["database"] == "connected_read_only"
    assert "tables" not in payload and "columns" not in payload


def test_conference_and_cup_do_not_fabricate_teams_or_scores(monkeypatch):
    from backend.leagues.mls import screens
    monkeypatch.setattr(screens, "_database_status", lambda: "unavailable")
    west = client.get("/api/v1/mls/standings/west")
    east = client.get("/api/v1/mls/standings/east")
    cup = client.get("/api/v1/mls/cup")
    assert west.json()["data"] == []
    assert east.json()["data"] == []
    assert cup.json()["data"] == {"west": [], "final": None, "east": []}
    assert west.json()["lambda"] == "—"


def test_unknown_conference_is_explicit():
    response = client.get("/api/v1/mls/standings/north")
    assert response.status_code == 200
    assert response.json()["error"] == "unknown_conference"


def test_team_endpoint_returns_five_match_fields_and_lambda_placeholders(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [
        (101, datetime(2026, 12, 1, tzinfo=timezone.utc), 7, "Team A", 9, "Team B", 2, 1)
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    response = client.get("/api/v1/mls/teams/7")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "Team A"
    assert data["lambda"] == data["lambda_total"] == "—"
    assert len(data["last_five"]) == 1
    match = data["last_five"][0]
    assert match["date"].startswith("2026-12-01")
    assert match["opponent"] == "Team B"
    assert match["venue"] == "Acasă"
    assert match["score"] == "2 : 1"
    assert match["lambda"] == "—"
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_invalid_team_id_does_not_query_database():
    response = client.get("/api/v1/mls/teams/not-a-number")
    assert response.status_code == 200
    assert response.json()["data"]["last_five"] == []
    assert response.json()["data"]["lambda_total"] == "—"


def test_dashboard_has_navigation_and_team_match_fields():
    response = client.get("/")
    assert response.status_code == 200
    assert "Λ LAMBDA" in response.text
    assert "Major League Soccer (MLS)" in response.text
    assert "show('splash')" in response.text
    assert "teamLambdaTotal" in response.text
    assert "m.opponent" in response.text
    assert "m.venue" in response.text
