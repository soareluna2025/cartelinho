"""Read-only MLS screens backed by standings, fixtures and fixtures_history."""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from backend.core.read_only_db import connect_read_only
from backend.leagues.mls.engine import (
    ACTIVE_CONFIG,
    calculate_fixture_lambda,
    calculate_team_lambda,
    run_chronological_engine,
)
from backend.leagues.mls.snapshots import persist_pre_match_snapshots, read_pre_match_snapshot

router = APIRouter(prefix="/api/v1", tags=["League screens"])
LEAGUE = {"id": "mls", "name": "Major League Soccer", "country": "USA"}
MLS_LEAGUE_ID = 253
CONFERENCES = {"west": "Western Conference", "east": "Eastern Conference"}


def _rows(cursor) -> list[dict[str, Any]]:
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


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


def _latest_season(cursor) -> int | None:
    cursor.execute(
        """
        SELECT MAX(season)
        FROM public.standings
        WHERE league_id = %s
          AND group_name IN ('Western Conference', 'Eastern Conference')
        """,
        (MLS_LEAGUE_ID,),
    )
    row = cursor.fetchone()
    return int(row[0]) if row and row[0] is not None else None


def _read_history(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT fixture_id::text AS fixture_id,
               match_date::text AS match_date,
               to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
               home_team_id::text AS home_team_id,
               home_team_name,
               away_team_id::text AS away_team_id,
               away_team_name,
               home_goals,
               away_goals
        FROM public.fixtures_history
        WHERE league_id = %s
          AND status_short = 'FT'
          AND home_team_id IS NOT NULL
          AND away_team_id IS NOT NULL
          AND home_goals IS NOT NULL
          AND away_goals IS NOT NULL
          AND match_date IS NOT NULL
        ORDER BY match_date ASC, fixture_id ASC
        """,
        (MLS_LEAGUE_ID,),
    )
    return _rows(cursor)


def _read_logo_map(cursor, season: int) -> dict[str, str | None]:
    """Read MLS team crests from the canonical teams table, keyed by team_id."""
    cursor.execute(
        """
        SELECT DISTINCT ON (t.team_id)
               t.team_id::text AS team_id, t.logo
        FROM public.teams AS t
        INNER JOIN public.standings AS s ON s.team_id = t.team_id
        WHERE s.league_id = %s AND s.season = %s
        ORDER BY t.team_id, (NULLIF(BTRIM(t.logo), '') IS NULL), t.logo
        """,
        (MLS_LEAGUE_ID, season),
    )
    return {str(row[0]): row[1] for row in cursor.fetchall()}


def _snapshot_dir() -> Path:
    default_root = Path(__file__).resolve().parents[3] / "data"
    root = Path(os.environ.get("LAMBDA_MLS_DATA_DIR", str(default_root))).expanduser()
    return root / "mls-usa" / "lambda"


def _format_lambda(value: float | None) -> str:
    return f"{value:.2f}".replace(".", ",") if isinstance(value, (int, float)) else "—"


def _team_oriented_lambdas(value: dict[str, Any] | None, is_home: bool) -> tuple[float | None, float | None, float | None]:
    if not value:
        return None, None, None
    home, away = value.get("lambda_home"), value.get("lambda_away")
    own, opponent = (home, away) if is_home else (away, home)
    total = home + away if isinstance(home, (int, float)) and isinstance(away, (int, float)) else None
    return own, opponent, total


def _team_oriented_score(home_goals: Any, away_goals: Any, is_home: bool) -> str:
    own, opponent = (home_goals, away_goals) if is_home else (away_goals, home_goals)
    return f"{own} : {opponent}"


def _parse_match_datetime(value: Any) -> datetime:
    """Parse PostgreSQL text timestamps, including offsets rendered as +00."""
    if isinstance(value, datetime):
        return value
    normalized = str(value).strip().replace("Z", "+00:00")
    if len(normalized) >= 3 and normalized[-3] in "+-" and normalized[-2:].isdigit():
        normalized += ":00"
    return datetime.fromisoformat(normalized)


def _read_future_fixtures(team_id: int) -> tuple[list[dict[str, Any]], str]:
    """Return next three fixtures and a precise access state."""

    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT f.fixture_id::text AS fixture_id,
                       f.match_date::text AS match_date,
                       to_char(f.match_date AT TIME ZONE 'Europe/Berlin',
                               'DD.MM.YYYY HH24:MI') AS local_date,
                       to_char(f.match_date AT TIME ZONE 'UTC',
                               'YYYY-MM-DD') AS match_day,
                       f.home_team_id::text AS home_team_id,
                       f.home_team_name,
                       hl.logo AS home_team_logo,
                       f.away_team_id::text AS away_team_id,
                       f.away_team_name,
                       al.logo AS away_team_logo
                FROM public.fixtures f
                LEFT JOIN public.teams hl ON hl.team_id = f.home_team_id
                LEFT JOIN public.teams al ON al.team_id = f.away_team_id
                WHERE f.league_id = %s
                  AND f.match_date > NOW()
                  AND (f.home_team_id = %s OR f.away_team_id = %s)
                ORDER BY f.match_date ASC, f.fixture_id ASC
                LIMIT 3
                """,
                (MLS_LEAGUE_ID, team_id, team_id),
            )
            return _rows(cursor), "available"
    except Exception as exc:
        sqlstate = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
        if sqlstate == "42501":
            return [], "permission_denied"
        return [], "unavailable"
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()


@router.get("/leagues")
def leagues() -> dict[str, Any]:
    return {"data": [LEAGUE]}


@router.get("/mls/overview")
def overview() -> dict[str, Any]:
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            season = _latest_season(cursor)
            if season is None:
                total = None
            else:
                cursor.execute(
                    """
                    SELECT AVG(home_goals) + AVG(away_goals)
                    FROM public.fixtures_history
                    WHERE league_id = %s AND status_short = 'FT'
                      AND match_date >= NOW() - INTERVAL '12 months'
                      AND match_date <= NOW()
                      AND home_goals IS NOT NULL AND away_goals IS NOT NULL
                    """,
                    (MLS_LEAGUE_ID,),
                )
                aggregate = cursor.fetchone()
                total = float(aggregate[0]) if aggregate and aggregate[0] is not None else None
        return {
            "data": {
                "league": LEAGUE,
                "season": season,
                "lambda_total": _format_lambda(total),
                "sections": [
                    {"id": "west", "name": "MLS Vest"},
                    {"id": "east", "name": "MLS Est"},
                ],
            },
            "database": "connected_read_only",
        }
    except Exception:
        return {
            "data": {"league": LEAGUE, "season": None, "lambda_total": "—",
                     "sections": [{"id": "west", "name": "MLS Vest"},
                                  {"id": "east", "name": "MLS Est"}]},
            "database": "unavailable",
        }
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()


@router.get("/mls/standings/{conference}")
def standings(conference: str) -> dict[str, Any]:
    group_name = CONFERENCES.get(conference)
    if group_name is None:
        return {"data": [], "error": "unknown_conference"}
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            season = _latest_season(cursor)
            if season is None:
                return {"data": [], "season": None, "database": "connected_read_only"}
            cursor.execute(
                """
                WITH latest AS (
                    SELECT team_id, team_name, rank,
                           ROW_NUMBER() OVER (
                               PARTITION BY team_id
                               ORDER BY rank ASC
                           ) AS row_number
                    FROM public.standings
                    WHERE league_id = %s AND season = %s AND group_name = %s
                )
                SELECT team_id, team_name, rank
                FROM latest
                WHERE row_number = 1
                ORDER BY rank ASC NULLS LAST, team_name ASC
                """,
                (MLS_LEAGUE_ID, season, group_name),
            )
            teams = _rows(cursor)
            logos = _read_logo_map(cursor, season)
            history = _read_history(cursor)
        data = []
        for row in teams:
            value = calculate_team_lambda(history, row["team_id"])
            data.append({
                "id": int(row["team_id"]),
                "name": row["team_name"],
                "position": row["rank"],
                "team_logo": logos.get(str(row["team_id"])),
                "lambda": _format_lambda(value),
            })
        return {"data": data, "season": season, "lambda": "—",
                "database": "connected_read_only"}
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
        return {"data": {"team_id": team_id, "name": "—", "team_logo": None,
                         "lambda": "—", "next_three": [],
                         "schedule_message": "Programul nu este disponibil încă",
                         "last_five": [], "lambda_total": "—"},
                "database": "not_queried"}

    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            season = _latest_season(cursor)
            history = _read_history(cursor)
            logos = _read_logo_map(cursor, season) if season is not None else {}
            cursor.execute(
                """
                SELECT team_name
                FROM public.standings
                WHERE league_id = %s AND season = %s AND team_id = %s
                ORDER BY rank ASC
                LIMIT 1
                """,
                (MLS_LEAGUE_ID, season, numeric_team_id),
            )
            name_row = cursor.fetchone()
        team_name = name_row[0] if name_row else "—"
        historical = run_chronological_engine(history, ACTIVE_CONFIG)
        historical_by_id = {str(item["fixture_id"]): item
                            for item in historical.get("lambda_rows", [])}
        team_history = [r for r in history
                        if str(r["home_team_id"]) == str(numeric_team_id)
                        or str(r["away_team_id"]) == str(numeric_team_id)]
        team_history.sort(key=lambda r: (str(r["match_date"]), str(r["fixture_id"])), reverse=True)
        last_five = []
        for row in team_history[:5]:
            is_home = str(row["home_team_id"]) == str(numeric_team_id)
            opponent_id = str(row["away_team_id"] if is_home else row["home_team_id"])
            item = historical_by_id.get(str(row["fixture_id"]))
            own_lambda = (item.get("lambda_home_team" if is_home else "lambda_away_team")
                          if item else None)
            opp_lambda = (item.get("lambda_away_team" if is_home else "lambda_home_team")
                          if item else None)
            match_home = item.get("lambda_home") if item else None
            match_away = item.get("lambda_away") if item else None
            own_match_lambda, opponent_match_lambda, match_total = _team_oriented_lambdas(item, is_home)
            last_five.append({
                "fixture_id": str(row["fixture_id"]),
                "date": _parse_match_datetime(row["match_date"])
                    .astimezone(__import__("zoneinfo").ZoneInfo("America/New_York")).strftime("%d.%m.%Y"),
                "opponent": row["away_team_name"] if is_home else row["home_team_name"],
                "opponent_id": int(opponent_id),
                "opponent_logo": logos.get(opponent_id),
                "venue": "Acasă" if is_home else "Deplasare",
                "score": _team_oriented_score(row["home_goals"], row["away_goals"], is_home),
                "lambda_team": _format_lambda(own_match_lambda),
                "lambda_opponent": _format_lambda(opponent_match_lambda),
                "lambda_total": _format_lambda(match_total),
            })
        team_lambda = calculate_team_lambda(history, numeric_team_id)
    except Exception:
        return {"data": {"team_id": numeric_team_id, "name": "—", "team_logo": None,
                         "lambda": "—", "next_three": [],
                         "schedule_message": "Programul nu este disponibil încă",
                         "last_five": [], "lambda_total": "—"},
                "database": "unavailable"}
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()

    future, fixtures_access = _read_future_fixtures(numeric_team_id)
    snapshot_status = "available"
    try:
        persist_pre_match_snapshots(history, future, _snapshot_dir())
    except OSError:
        snapshot_status = "unavailable"
    next_three = []
    for fixture in future:
        snapshot = read_pre_match_snapshot(_snapshot_dir(), fixture["fixture_id"])
        value = (snapshot or {}).get("lambda") if snapshot else None
        if value and isinstance(value, dict) and value.get("status"):
            value = value if snapshot.get("status") == "calculated" else None
        if value is None:
            value = None
        is_home = str(fixture["home_team_id"]) == str(numeric_team_id)
        own, opponent, match_total = _team_oriented_lambdas(value, is_home)
        next_three.append({
            "fixture_id": fixture["fixture_id"],
            "date": fixture["local_date"],
            "opponent": fixture["away_team_name"] if is_home else fixture["home_team_name"],
            "opponent_id": int(fixture["away_team_id"] if is_home else fixture["home_team_id"]),
            "opponent_logo": fixture["away_team_logo"] if is_home else fixture["home_team_logo"],
            "venue": "Acasă" if is_home else "Deplasare",
            "lambda_team": _format_lambda(own),
            "lambda_opponent": _format_lambda(opponent),
            "lambda_home": _format_lambda(value.get("lambda_home") if value else None),
            "lambda_away": _format_lambda(value.get("lambda_away") if value else None),
            "lambda_total": _format_lambda(match_total),
        })
    return {
        "data": {
            "team_id": numeric_team_id, "name": team_name,
            "team_logo": logos.get(str(numeric_team_id)),
            "lambda": _format_lambda(team_lambda),
            "lambda_total": "—",
            "next_three": next_three,
            "schedule_message": (
                "Programul nu este disponibil încă"
                if not next_three else None
            ),
            "last_five": last_five,
        },
        "fixtures_access": fixtures_access,
        "snapshot_status": snapshot_status,
        "database": "connected_read_only",
    }
