"""Read-only MLS screen endpoints. No Lambda calculation is exposed here."""
from __future__ import annotations

from datetime import timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from backend.core.read_only_db import connect_read_only

router = APIRouter(prefix="/api/v1", tags=["League screens"])
LEAGUE = {"id": "mls", "name": "Major League Soccer (MLS)", "country": "USA"}
MLS_LEAGUE_ID = 253
MLS_TIMEZONE = ZoneInfo("America/New_York")


def _database_status() -> str:
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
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
    status = _database_status()
    return {
        "data": {
            "league": LEAGUE,
            "lambda_total": "—",
            "sections": [
                {"id": "west", "name": "MLS Vest"},
                {"id": "east", "name": "MLS Est"},
            ],
        },
        "database": status,
    }


@router.get("/mls/standings/{conference}")
def standings(conference: str) -> dict[str, Any]:
    groups = {
        "west": "Western Conference",
        "east": "Eastern Conference",
    }
    group_name = groups.get(conference)
    if group_name is None:
        return {"data": [], "error": "unknown_conference"}

    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                WITH league_rows AS (
                    SELECT team_id, team_name, rank, updated_at, season, group_name
                    FROM public.standings
                    WHERE league_id = %s
                ),
                latest_season AS (
                    SELECT MAX(season) AS season
                    FROM league_rows
                ),
                latest AS (
                    SELECT
                        team_id,
                        team_name,
                        rank,
                        ROW_NUMBER() OVER (
                            PARTITION BY team_id
                            ORDER BY updated_at DESC NULLS LAST, rank ASC
                        ) AS row_number
                    FROM league_rows
                    WHERE season = (SELECT season FROM latest_season)
                      AND group_name = %s
                )
                SELECT team_id, team_name, rank
                FROM latest
                WHERE row_number = 1
                ORDER BY rank ASC NULLS LAST, team_name ASC
                """,
                (MLS_LEAGUE_ID, group_name),
            )
            rows = cursor.fetchall()
        return {
            "data": [
                {"id": team_id, "name": team_name, "position": position}
                for team_id, team_name, position in rows
            ],
            "lambda": "—",
            "database": "connected_read_only",
        }
    except Exception:
        return {"data": [], "lambda": "—", "database": "unavailable"}
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()


@router.get("/mls/teams/{team_id}")
def team(team_id: str) -> dict[str, Any]:
    try:
        numeric_team_id = int(team_id)
        if numeric_team_id <= 0:
            raise ValueError
    except ValueError:
        return {
            "data": {
                "team_id": team_id,
                "name": "—",
                "lambda": "—",
                "last_five": [],
                "lambda_total": "—",
            },
            "database": "not_queried",
        }

    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    fixture_id,
                    match_date,
                    home_team_id,
                    home_team_name,
                    away_team_id,
                    away_team_name,
                    home_goals,
                    away_goals
                FROM public.fixtures_history
                WHERE league_id = %s
                  AND status_short IN ('FT', 'AET', 'PEN')
                  AND (home_team_id = %s OR away_team_id = %s)
                ORDER BY match_date DESC, fixture_id DESC
                LIMIT 5
                """,
                (MLS_LEAGUE_ID, numeric_team_id, numeric_team_id),
            )
            rows = cursor.fetchall()

        matches = []
        team_name = "—"
        for (
            fixture_id,
            match_date,
            home_id,
            home_name,
            away_id,
            away_name,
            home_goals,
            away_goals,
        ) in rows:
            is_home = home_id == numeric_team_id
            team_name = (home_name if is_home else away_name) or team_name
            local_match_date = (
                match_date.astimezone(MLS_TIMEZONE) if match_date else None
            )
            matches.append(
                {
                    "fixture_id": fixture_id,
                    "date": local_match_date.strftime("%d.%m.%Y") if local_match_date else "—",
                    "opponent": (away_name if is_home else home_name) or "—",
                    "venue": "Acasă" if is_home else "Deplasare",
                    "home_away": "home" if is_home else "away",
                    "score": (
                        f"{home_goals if home_goals is not None else '—'} : "
                        f"{away_goals if away_goals is not None else '—'}"
                    ),
                    "lambda": "—",
                }
            )

        return {
            "data": {
                "team_id": numeric_team_id,
                "name": team_name,
                "lambda": "—",
                "last_five": matches,
                "lambda_total": "—",
            },
            "database": "connected_read_only",
        }
    except Exception:
        return {
            "data": {
                "team_id": numeric_team_id,
                "name": "—",
                "lambda": "—",
                "last_five": [],
                "lambda_total": "—",
            },
            "database": "unavailable",
        }
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()
