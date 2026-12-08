from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from backend.platform.api.app import app
from backend.leagues.mls import asa_api, asa_source

client = TestClient(app)


def test_asa_game_endpoint_reads_synchronized_lambda_payloads_only(monkeypatch):
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [({"game_id": "asa-1", "season": 2026},)]
    monkeypatch.setattr(asa_api, "connect_lambda_read_only", lambda: connection)
    monkeypatch.setattr(
        asa_source, "get_games",
        lambda season: (_ for _ in ()).throw(AssertionError("web route must not call ASA")),
    )

    response = client.get("/api/v1/mls/sources/asa/games?season=2026")

    assert response.status_code == 200
    assert response.json()["database"] == "lambda_read_only"
    assert response.json()["retrieved_from_source"] is False
    assert response.json()["items"] == [{"game_id": "asa-1", "season": 2026}]
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_asa_shots_endpoint_does_not_make_live_source_request():
    response = client.get("/api/v1/mls/sources/asa/games/asa-1/shots")
    assert response.status_code == 200
    assert response.json()["status"] == "not_synced"
    assert response.json()["items"] == []
