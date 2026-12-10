"""Read-only client for the public American Soccer Analysis MLS API.

ASA responses are kept separate from PostgreSQL records and from Lambda values.
No database writes, external credentials, or import-time network calls occur.
"""
from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://app.americansocceranalysis.com/api/v1/mls"
SOURCE_NAME = "American Soccer Analysis"
SOURCE_LICENSE = "CC BY-SA 4.0"
SOURCE_ATTRIBUTION = (
    "Data: American Soccer Analysis (ASA), "
    "https://www.americansocceranalysis.com/ — CC BY-SA 4.0"
)
_ALLOWED_ENDPOINTS = {
    "games",
    "games/xgoals",
    "games/shots",
    "teams",
    "teams/xgoals",
    "players",
    "players/xgoals",
    "players/goals-added",
    "managers",
    "goalkeepers/xgoals",
}
_MAX_RESPONSE_BYTES = 20 * 1024 * 1024
_TIMEOUT_SECONDS = 20


class ASASourceError(RuntimeError):
    """ASA could not return a valid response."""


def _rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("data", "results", "items", "games", "xgoals", "teams", "summary", "players", "managers"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        # Some ASA endpoints return one object per response.
        return [payload] if payload else []
    return []


def fetch_asa(endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch one allow-listed ASA endpoint and retain its original payload."""
    clean_endpoint = endpoint.strip("/")
    if clean_endpoint not in _ALLOWED_ENDPOINTS:
        raise ValueError("ASA endpoint is not allow-listed")
    query = {
        str(key): str(value).lower() if isinstance(value, bool) else str(value)
        for key, value in (params or {}).items()
        if value is not None and str(value) != ""
    }
    url = f"{BASE_URL}/{clean_endpoint}"
    if query:
        url = f"{url}?{urlencode(query)}"
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Lambda-Experimental/1.0 (ASA data integration)",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            status = getattr(response, "status", 200)
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        raise ASASourceError(f"ASA returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ASASourceError(f"ASA request failed: {type(exc).__name__}") from exc

    if status != 200:
        raise ASASourceError(f"ASA returned HTTP {status}")
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise ASASourceError("ASA response exceeded the 20 MiB safety limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ASASourceError("ASA returned invalid JSON") from exc

    return {
        "source": SOURCE_NAME,
        "source_url": url,
        "license": SOURCE_LICENSE,
        "attribution": SOURCE_ATTRIBUTION,
        "retrieved_from_source": True,
        "items": _rows(payload),
        "item_count": len(_rows(payload)),
        "raw": payload,
    }


def get_teams() -> dict[str, Any]:
    return fetch_asa("teams")


def get_games(season: int) -> dict[str, Any]:
    return fetch_asa("games", {"season_name": season})


def get_game_xgoals(season: int) -> dict[str, Any]:
    return fetch_asa("games/xgoals", {"season_name": season})


def get_team_xgoals(season: int) -> dict[str, Any]:
    return fetch_asa("teams/xgoals", {"season_name": season})


def get_player_xgoals(season: int) -> dict[str, Any]:
    return fetch_asa("players/xgoals", {"season_name": season})


def get_game_shots(game_id: str) -> dict[str, Any]:
    if not game_id or len(game_id) > 100:
        raise ValueError("A valid ASA game_id is required")
    return fetch_asa("games/shots", {"game_id": game_id})


def source_status(season: int) -> dict[str, Any]:
    """Check game and game-xG coverage without touching PostgreSQL."""
    games = get_games(season)
    xgoals = get_game_xgoals(season)
    game_ids = {
        str(row.get("game_id") or row.get("id"))
        for row in games["items"]
        if row.get("game_id") is not None or row.get("id") is not None
    }
    xg_game_ids = {
        str(row.get("game_id") or row.get("id"))
        for row in xgoals["items"]
        if row.get("game_id") is not None or row.get("id") is not None
    }
    matched_ids = game_ids & xg_game_ids
    return {
        "source": SOURCE_NAME,
        "status": "available",
        "season": season,
        "license": SOURCE_LICENSE,
        "attribution": SOURCE_ATTRIBUTION,
        "games_returned": games["item_count"],
        "game_xg_rows_returned": xgoals["item_count"],
        "game_ids_identified": len(game_ids),
        "xg_game_ids_identified": len(xg_game_ids),
        "game_ids_matched_inside_asa": len(matched_ids),
        "coverage_note": (
            "ASA-internal game ID overlap only; PostgreSQL fixture reconciliation "
            "has not yet been performed."
        ),
    }



def get_players() -> dict[str, Any]:
    """Return ASA player identity, biography and position records."""
    return fetch_asa("players")


def get_player_team_season(season: int) -> dict[str, Any]:
    """Return player participation grouped by team and season, not a full roster."""
    return fetch_asa(
        "players/goals-added",
        {"season_name": season, "split_by_teams": True, "split_by_seasons": True},
    )


def get_managers() -> dict[str, Any]:
    """Return ASA manager identity records."""
    return fetch_asa("managers")
