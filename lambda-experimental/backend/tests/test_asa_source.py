from __future__ import annotations

import io
import json
from urllib.parse import urlparse, parse_qs

import pytest

from backend.leagues.mls import asa_source


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.payload[:limit]


def test_fetch_asa_preserves_raw_data_and_adds_attribution(monkeypatch):
    payload = [{"game_id": "asa-1", "home_xgoals": 1.2}]
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        return FakeResponse(json.dumps(payload).encode())

    monkeypatch.setattr(asa_source, "urlopen", fake_urlopen)
    result = asa_source.fetch_asa("games/xgoals", {"season_name": 2026})

    assert result["items"] == payload
    assert result["raw"] == payload
    assert result["license"] == "CC BY-SA 4.0"
    assert "American Soccer Analysis" in result["attribution"]
    assert parse_qs(urlparse(seen["url"]).query) == {"season_name": ["2026"]}
    assert seen["timeout"] == 20


def test_fetch_asa_rejects_non_allowlisted_endpoint():
    with pytest.raises(ValueError):
        asa_source.fetch_asa("../fixtures")


def test_fetch_asa_rejects_invalid_json(monkeypatch):
    monkeypatch.setattr(
        asa_source, "urlopen",
        lambda request, timeout: FakeResponse(b"not-json"),
    )
    with pytest.raises(asa_source.ASASourceError, match="invalid JSON"):
        asa_source.fetch_asa("games")


def test_fetch_asa_rejects_oversized_response(monkeypatch):
    monkeypatch.setattr(
        asa_source, "_MAX_RESPONSE_BYTES", 3,
    )
    monkeypatch.setattr(
        asa_source, "urlopen",
        lambda request, timeout: FakeResponse(b"1234"),
    )
    with pytest.raises(asa_source.ASASourceError, match="20 MiB"):
        asa_source.fetch_asa("games")


def test_source_status_reports_only_asa_internal_id_overlap(monkeypatch):
    monkeypatch.setattr(asa_source, "get_games", lambda season: {
        "items": [{"game_id": "a"}, {"game_id": "b"}], "item_count": 2,
    })
    monkeypatch.setattr(asa_source, "get_game_xgoals", lambda season: {
        "items": [{"game_id": "b"}], "item_count": 1,
    })
    report = asa_source.source_status(2026)
    assert report["game_ids_matched_inside_asa"] == 1
    assert "PostgreSQL fixture reconciliation" in report["coverage_note"]
