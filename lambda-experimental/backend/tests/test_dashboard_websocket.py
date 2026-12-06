import json

from fastapi.testclient import TestClient

import backend.platform.api.app as app_module


def test_dashboard_websocket_pushes_latest_run(tmp_path, monkeypatch):
    report_path = tmp_path / "latest.json"
    report_path.write_text(
        json.dumps(
            {
                "engine_id": "mls-usa",
                "generated_at": "2026-12-06T20:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(app_module, "_data_dir", lambda: tmp_path)

    with TestClient(app_module.app) as client:
        with client.websocket_connect("/ws") as websocket:
            message = websocket.receive_json()

    assert message["type"] == "LAMBDA_UPDATE"
    assert message["payload"]["engine_id"] == "mls-usa"
    assert message["payload"]["generated_at"] == "2026-12-06T20:00:00+00:00"
