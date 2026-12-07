"""HTTP routes exposing the read-only ASA MLS source adapter."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.leagues.mls import asa_source, asa_reconciliation

router = APIRouter(prefix="/api/v1/mls/sources/asa", tags=["MLS data source: ASA"])


def _call(function, *args):
    try:
        return function(*args)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except asa_source.ASASourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/status")
def get_asa_status(season: int = Query(default=2026, ge=2013, le=2100)):
    return _call(asa_source.source_status, season)


@router.get("/games")
def get_asa_games(season: int = Query(default=2026, ge=2013, le=2100)):
    return _call(asa_source.get_games, season)


@router.get("/games/xgoals")
def get_asa_game_xgoals(season: int = Query(default=2026, ge=2013, le=2100)):
    return _call(asa_source.get_game_xgoals, season)


@router.get("/teams/xgoals")
def get_asa_team_xgoals(season: int = Query(default=2026, ge=2013, le=2100)):
    return _call(asa_source.get_team_xgoals, season)


@router.get("/players/xgoals")
def get_asa_player_xgoals(season: int = Query(default=2026, ge=2013, le=2100)):
    return _call(asa_source.get_player_xgoals, season)


@router.get("/games/{game_id}/shots")
def get_asa_game_shots(game_id: str):
    return _call(asa_source.get_game_shots, game_id)


@router.get("/reconciliation")
def get_asa_reconciliation(
    season: int = Query(default=2026, ge=2013, le=2100),
    tolerance_minutes: int = Query(default=15, ge=0, le=180),
):
    return _call(asa_reconciliation.reconcile_postgres, season, tolerance_minutes)
