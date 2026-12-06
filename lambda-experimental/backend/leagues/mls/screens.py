"""Read-only MLS screen endpoints. No Lambda calculation is exposed here."""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter
from backend.core.read_only_db import connect_read_only

router = APIRouter(prefix="/api/v1", tags=["League screens"])
LEAGUE = {"id": "mls", "name": "Major League Soccer (MLS)", "country": "USA"}

def _database_status() -> str:
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return "connected_read_only"
    except Exception:
        return "unavailable"
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()

@router.get("/leagues")
def leagues() -> dict[str, Any]:
    return {"data": [LEAGUE]}

@router.get("/mls/overview")
def overview() -> dict[str, Any]:
    return {"data": {"league": LEAGUE, "lambda_total": "—", "sections": [
        {"id": "west", "name": "MLS Vest"}, {"id": "east", "name": "MLS Est"},
        {"id": "cup", "name": "MLS Cup"}]}, "database": _database_status()}

@router.get("/mls/standings/{conference}")
def standings(conference: str) -> dict[str, Any]:
    if conference not in ("west", "east"):
        return {"data": [], "error": "unknown_conference"}
    # NOT VERIFIED: supplied Termius schema output conflicts with the main-branch README (32 standings columns incl. rank). Do not assert conference/rank availability until the live schema is rechecked.
    return {"data": [], "lambda": "—", "database": _database_status()}

@router.get("/mls/cup")
def cup() -> dict[str, Any]:
    # Bracket/series data is not present in the verified permitted schema.
    return {"data": {"west": [], "final": None, "east": []}, "lambda": "—"}

@router.get("/mls/teams/{team_id}")
def team(team_id: str) -> dict[str, Any]:
    try:
        numeric_team_id = int(team_id)
        if numeric_team_id <= 0:
            raise ValueError
    except ValueError:
        return {"data": {"team_id": team_id, "name": "—", "lambda": "—",
                         "last_five": [], "lambda_total": "—"}}
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT fixture_id, match_date, home_team_id, home_team_name,
                       away_team_id, away_team_name, home_goals, away_goals
                FROM public.fixtures_history
                WHERE league_id = 253
                  AND status_short IN ('FT', 'AET', 'PEN')
                  AND (home_team_id = %s OR away_team_id = %s)
                ORDER BY match_date DESC, fixture_id DESC
                LIMIT 5
            """, (numeric_team_id, numeric_team_id))
            rows = cursor.fetchall()
        matches = []
        team_name = "—"
        for fixture_id, match_date, home_id, home_name, away_id, away_name, home_goals, away_goals in rows:
            is_home = home_id == numeric_team_id
            team_name = (home_name if is_home else away_name) or "—"
            matches.append({
                "fixture_id": fixture_id,
                "date": match_date.isoformat() if match_date else "—",
                "opponent": (away_name if is_home else home_name) or "—",
                "venue": "Acasă" if is_home else "Deplasare",
                "home_away": "home" if is_home else "away",
                "score": f"{home_goals if home_goals is not None else '—'} : {away_goals if away_goals is not None else '—'}",
                "lambda": "—",
            })
        return {"data": {"team_id": numeric_team_id, "name": team_name,
                         "lambda": "—", "last_five": matches, "lambda_total": "—"}}
    except Exception:
        return {"data": {"team_id": numeric_team_id, "name": "—", "lambda": "—",
                         "last_five": [], "lambda_total": "—"},
                "database": "unavailable"}
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()
