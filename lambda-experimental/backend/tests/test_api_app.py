"""Contract and SQL-shape tests for read-only MLS screen endpoints."""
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


def test_overview_has_only_west_and_east(monkeypatch):
    from backend.leagues.mls import screens

    monkeypatch.setattr(screens, "_database_status", lambda: "connected_read_only")
    response = client.get("/api/v1/mls/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["lambda_total"] == "—"
    assert [item["id"] for item in payload["data"]["sections"]] == ["west", "east"]
    assert payload["database"] == "connected_read_only"


def test_cup_endpoint_is_removed():
    response = client.get("/api/v1/mls/cup")
    assert response.status_code == 404


def test_standings_query_uses_latest_row_and_exact_conference(monkeypatch):
    from backend.leagues.mls import screens

    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [
        (101, "West Test FC", 1),
        (102, "Second West FC", 2),
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    response = client.get("/api/v1/mls/standings/west")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"] == [
        {"id": 101, "name": "West Test FC", "position": 1},
        {"id": 102, "name": "Second West FC", "position": 2},
    ]
    assert payload["lambda"] == "—"
    sql = cursor.execute.call_args.args[0]
    params = cursor.execute.call_args.args[1]
    assert "ROW_NUMBER() OVER" in sql
    assert "PARTITION BY team_id" in sql
    assert "ORDER BY updated_at DESC NULLS LAST" in sql
    assert "ORDER BY rank ASC" in sql
    assert "group_name = %s" in sql
    assert params == (253, 2026, "Western Conference")
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_east_standings_uses_eastern_conference(monkeypatch):
    from backend.leagues.mls import screens

    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [(201, "East Test FC", 1)]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    response = client.get("/api/v1/mls/standings/east")
    assert response.json()["data"] == [
        {"id": 201, "name": "East Test FC", "position": 1}
    ]
    assert cursor.execute.call_args.args[1] == (253, 2026, "Eastern Conference")


def test_unknown_conference_is_explicit():
    response = client.get("/api/v1/mls/standings/north")
    assert response.status_code == 200
    assert response.json()["error"] == "unknown_conference"


def test_standings_database_failure_is_explicit(monkeypatch):
    from backend.leagues.mls import screens

    monkeypatch.setattr(
        screens, "connect_read_only", lambda: (_ for _ in ()).throw(RuntimeError("offline"))
    )
    response = client.get("/api/v1/mls/standings/west")
    assert response.json()["data"] == []
    assert response.json()["database"] == "unavailable"


def test_team_endpoint_returns_five_real_match_fields_and_date_format(monkeypatch):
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
    assert match["date"] == "01.12.2026"
    assert match["opponent"] == "Team B"
    assert match["venue"] == "Acasă"
    assert match["score"] == "2 : 1"
    assert match["lambda"] == "—"
    sql = cursor.execute.call_args.args[0]
    params = cursor.execute.call_args.args[1]
    assert "FROM public.fixtures_history" in sql
    assert "league_id = %s" in sql
    assert "status_short IN ('FT', 'AET', 'PEN')" in sql
    assert "LIMIT 5" in sql
    assert params == (253, 7, 7)
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_team_database_failure_is_explicit(monkeypatch):
    from backend.leagues.mls import screens

    monkeypatch.setattr(
        screens, "connect_read_only", lambda: (_ for _ in ()).throw(RuntimeError("offline"))
    )
    response = client.get("/api/v1/mls/teams/7")
    assert response.json()["data"]["last_five"] == []
    assert response.json()["database"] == "unavailable"


def test_invalid_team_id_does_not_query_database():
    response = client.get("/api/v1/mls/teams/not-a-number")
    assert response.status_code == 200
    assert response.json()["data"]["last_five"] == []
    assert response.json()["data"]["lambda_total"] == "—"


def test_dashboard_has_only_two_conference_cards_and_no_cup_markup():
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "Λ LAMBDA" in html
    assert "Major League Soccer (MLS)" in html
    assert "MLS Vest" in html and "MLS Est" in html
    assert "teamLambdaTotal" not in html
    assert "loadCup" not in html
    assert "MLS Cup" not in html
    assert "id=\"cup\"" not in html
