"""Read-only ASA views backed exclusively by the isolated Lambda database."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.platform.db.lambda_database import connect_lambda_read_only
from backend.leagues.mls import asa_source, asa_reconciliation

router = APIRouter(prefix="/api/v1/mls/sources/asa", tags=["MLS data source: ASA"])


def _records(entity_type: str, season: int) -> list[dict[str, Any]]:
    connection = connect_lambda_read_only()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT payload
                FROM common.raw_source_records
                WHERE source_name = 'ASA' AND entity_type = %s AND season = %s
                ORDER BY source_id
                """,
                (entity_type, season),
            )
            records = []
            for row in cursor.fetchall():
                payload = row[0]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                if isinstance(payload, dict):
                    records.append(payload)
            return records
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def _response(entity_type: str, season: int) -> dict[str, Any]:
    items = _records(entity_type, season)
    return {
        "source": asa_source.SOURCE_NAME,
        "status": "available" if items else "not_synced",
        "season": season,
        "license": asa_source.SOURCE_LICENSE,
        "attribution": asa_source.SOURCE_ATTRIBUTION,
        "retrieved_from_source": False,
        "database": "lambda_read_only",
        "items": items,
        "item_count": len(items),
    }


@router.get("/status")
def get_asa_status(season: int = Query(default=2026, ge=2013, le=2100)):
    teams = _records("teams", 0)
    games = _records("games", season)
    xgoals = _records("game_xgoals", season)
    game_ids = {
        str(row.get("game_id") or row.get("id"))
        for row in games if row.get("game_id") is not None or row.get("id") is not None
    }
    xg_ids = {
        str(row.get("game_id") or row.get("id"))
        for row in xgoals if row.get("game_id") is not None or row.get("id") is not None
    }
    return {
        "source": asa_source.SOURCE_NAME,
        "status": "available" if teams and games and xgoals else "not_synced",
        "season": season,
        "license": asa_source.SOURCE_LICENSE,
        "attribution": asa_source.SOURCE_ATTRIBUTION,
        "database": "lambda_read_only",
        "teams_returned": len(teams),
        "games_returned": len(games),
        "game_xg_rows_returned": len(xgoals),
        "game_ids_matched_inside_asa": len(game_ids & xg_ids),
        "coverage_note": "ASA data is served only after synchronization into the isolated Lambda database.",
    }


@router.get("/games")
def get_asa_games(season: int = Query(default=2026, ge=2013, le=2100)):
    return _response("games", season)


@router.get("/games/xgoals")
def get_asa_game_xgoals(season: int = Query(default=2026, ge=2013, le=2100)):
    return _response("game_xgoals", season)


@router.get("/teams/xgoals")
def get_asa_team_xgoals(season: int = Query(default=2026, ge=2013, le=2100)):
    return _response("team_xgoals", season)


@router.get("/players/xgoals")
def get_asa_player_xgoals(season: int = Query(default=2026, ge=2013, le=2100)):
    return _response("player_xgoals", season)


@router.get("/games/{game_id}/shots")
def get_asa_game_shots(game_id: str):
    if not game_id or len(game_id) > 100:
        raise HTTPException(status_code=422, detail="A valid ASA game_id is required")
    # Shot-level payloads are intentionally not synchronized; never fetch from ASA in a web request.
    return {
        "source": asa_source.SOURCE_NAME,
        "status": "not_synced",
        "database": "lambda_read_only",
        "game_id": game_id,
        "items": [],
        "item_count": 0,
    }


@router.get("/reconciliation")
def get_asa_reconciliation(
    season: int = Query(default=2026, ge=2013, le=2100),
    tolerance_minutes: int = Query(default=15, ge=0, le=180),
):
    try:
        return asa_reconciliation.reconcile_postgres(season, tolerance_minutes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except asa_source.ASASourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
