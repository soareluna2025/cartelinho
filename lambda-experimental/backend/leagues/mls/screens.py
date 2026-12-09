"""Read-only MLS screens backed by standings, fixtures and fixtures_history."""
from __future__ import annotations

from datetime import date, datetime, timezone
import json
import re
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from backend.platform.db.lambda_database import connect_lambda_read_only as connect_read_only
from backend.leagues.mls.engine import (
    ACTIVE_CONFIG,
    calculate_fixture_lambda,
    calculate_team_lambda,
)

router = APIRouter(prefix="/api/v1", tags=["League screens"])
LEAGUE = {"id": "mls", "name": "Major League Soccer", "country": "USA"}
MLS_LEAGUE_ID = 253
CONFERENCES = {"west": "Western Conference", "east": "Eastern Conference"}


def _rows(cursor) -> list[dict[str, Any]]:
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _latest_season(cursor) -> int | None:
    cursor.execute(
        "SELECT MAX(season) FROM usa_mls.standings WHERE league_id = %s",
        (MLS_LEAGUE_ID,),
    )
    row = cursor.fetchone()
    return int(row[0]) if row and row[0] is not None else None


def _available_group_names(cursor, season: int | None) -> list[str]:
    if season is None:
        return []
    cursor.execute(
        """
        SELECT DISTINCT group_name
        FROM usa_mls.standings
        WHERE league_id = %s AND season = %s AND group_name IS NOT NULL
        ORDER BY group_name
        """,
        (MLS_LEAGUE_ID, season),
    )
    return [str(row[0]) for row in cursor.fetchall()]


def _calendar_data(cursor) -> dict[str, Any]:
    cursor.execute("SELECT CURRENT_DATE::text")
    today = date.fromisoformat(cursor.fetchone()[0])
    cursor.execute(
        """
        SELECT season_key, phase_name, start_date::text AS start_date,
               end_date::text AS end_date, rules, source_name, source_url,
               verified_at::text AS verified_at
        FROM usa_mls.season_calendar
        WHERE verified_at IS NOT NULL
        ORDER BY (start_date IS NULL), start_date ASC, season_key ASC
        """
    )
    phases = _rows(cursor)
    for phase in phases:
        rules = phase.get("rules")
        if isinstance(rules, str):
            try:
                rules = json.loads(rules)
            except json.JSONDecodeError:
                rules = {}
        phase["rules"] = rules if isinstance(rules, dict) else {}
    active = [
        phase for phase in phases
        if phase.get("start_date") and phase.get("end_date")
        and date.fromisoformat(phase["start_date"]) <= today <= date.fromisoformat(phase["end_date"])
    ]
    upcoming = [
        phase for phase in phases
        if phase.get("start_date") and date.fromisoformat(phase["start_date"]) > today
    ]
    undated = [phase for phase in phases if not phase.get("start_date")]
    if active:
        selected, selection_status = active[0], "active"
    elif upcoming:
        selected = min(upcoming, key=lambda phase: phase["start_date"])
        selection_status = "upcoming"
    elif undated:
        selected, selection_status = undated[0], "date_pending"
    else:
        selected, selection_status = None, "unconfigured"
    return {
        "today": today.isoformat(),
        "phases": phases,
        "selected_phase": selected,
        "selection_status": selection_status,
    }


def _sections_from_phase(phase: dict[str, Any] | None,
                         available_groups: list[str]) -> list[dict[str, Any]]:
    if not phase:
        sections = []
        for group_name in available_groups:
            if group_name == CONFERENCES["west"]:
                sections.append({"id": "west", "name": "MLS Vest", "group_name": group_name, "available": True})
            elif group_name == CONFERENCES["east"]:
                sections.append({"id": "east", "name": "MLS Est", "group_name": group_name, "available": True})
            else:
                slug = re.sub(r"[^a-z0-9]+", "-", group_name.lower()).strip("-")
                sections.append({"id": slug, "name": group_name, "group_name": group_name, "available": True})
        return sections

    rules = phase.get("rules") or {}
    mode = rules.get("standings_mode")
    if mode == "conference":
        configured = rules.get("conference_groups") or [
            {"id": "west", "name": "MLS Vest", "group_name": CONFERENCES["west"]},
            {"id": "east", "name": "MLS Est", "group_name": CONFERENCES["east"]},
        ]
        return [
            {
                "id": item["id"],
                "name": item["name"],
                "group_name": item["group_name"],
                "available": item["group_name"] in available_groups,
                "kind": "conference",
            }
            for item in configured
        ]
    if mode == "single_table":
        overall_group = rules.get("single_table_group_name")
        sections = [{
            "id": "overall",
            "name": "Clasament general",
            "group_name": overall_group,
            "available": bool(overall_group and overall_group in available_groups),
            "kind": "overall",
        }]
        for division in rules.get("divisions", []):
            group_name = division.get("group_name") or division.get("name")
            sections.append({
                "id": division["id"],
                "name": division["name"],
                "group_name": group_name,
                "available": group_name in available_groups,
                "kind": "division",
            })
        return sections
    return _sections_from_phase(None, available_groups)


def _resolve_group_name(cursor, group: str, season: int | None) -> str | None:
    if group in CONFERENCES:
        return CONFERENCES[group]
    calendar = _calendar_data(cursor)
    for phase in calendar["phases"]:
        rules = phase.get("rules") or {}
        if group == "overall" and rules.get("standings_mode") == "single_table":
            return rules.get("single_table_group_name")
        for division in rules.get("divisions", []):
            if division.get("id") == group:
                return division.get("group_name") or division.get("name")
    for group_name in _available_group_names(cursor, season):
        slug = re.sub(r"[^a-z0-9]+", "-", group_name.lower()).strip("-")
        if slug == group:
            return group_name
    return None


def _read_history(cursor) -> list[dict[str, Any]]:
    """Read all completed MLS goal results for the canonical Lambda input."""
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
               away_goals,
               status_short
        FROM usa_mls.matches
        WHERE league_id = %s
          AND status_short IN ('FT', 'AET', 'PEN')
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


def _read_completed_history(cursor) -> list[dict[str, Any]]:
    """Read all completed result types for display; never use AET/PEN in Lambda."""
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
               away_goals,
               status_short,
               competition_phase
        FROM usa_mls.matches
        WHERE league_id = %s
          AND status_short IN ('FT', 'AET', 'PEN')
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


def _read_historical_goals_12m(cursor) -> dict[str, Any]:
    cursor.execute(
        """
        SELECT COUNT(*)::int,
               AVG(home_goals),
               AVG(away_goals)
        FROM usa_mls.matches
        WHERE league_id = %s AND status_short IN ('FT', 'AET', 'PEN')
          AND match_date >= NOW() - INTERVAL '12 months'
          AND match_date <= NOW()
          AND home_goals IS NOT NULL AND away_goals IS NOT NULL
        """,
        (MLS_LEAGUE_ID,),
    )
    row = cursor.fetchone()
    count = int(row[0] or 0) if row else 0
    home = float(row[1]) if row and row[1] is not None else None
    away = float(row[2]) if row and row[2] is not None else None
    total = home + away if home is not None and away is not None else None
    return {
        "window": "previous_12_calendar_months",
        "matches": count,
        "home_goals_per_match": round(home, 4) if home is not None else None,
        "away_goals_per_match": round(away, 4) if away is not None else None,
        "total_goals_per_match": round(total, 4) if total is not None else None,
    }


def _read_recent_played_lambda_30d(cursor) -> dict[str, Any]:
    """Average frozen or strictly pre-match regular-season-based Lambda for recent results."""
    history = _read_history(cursor)
    cursor.execute(
        """
        SELECT m.fixture_id::text AS fixture_id,
               m.match_date::text AS match_date,
               to_char(m.match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
               m.home_team_id::text AS home_team_id,
               m.away_team_id::text AS away_team_id,
               m.home_goals, m.away_goals, m.competition_phase,
               s.lambda_home, s.lambda_away, s.lambda_total
        FROM usa_mls.matches AS m
        LEFT JOIN usa_mls.lambda_snapshots AS s
               ON s.fixture_id = m.fixture_id
              AND s.match_start = m.match_date
              AND s.calculated_at < s.match_start
              AND s.frozen_at IS NOT NULL
              AND s.formula_version = %s
        WHERE m.league_id = %s
          AND m.status_short IN ('FT', 'AET', 'PEN')
          AND m.match_date >= NOW() - INTERVAL '30 days'
          AND m.match_date <= NOW()
          AND m.home_team_id IS NOT NULL
          AND m.away_team_id IS NOT NULL
          AND m.home_goals IS NOT NULL
          AND m.away_goals IS NOT NULL
        ORDER BY m.match_date ASC, m.fixture_id ASC
        """,
        (ACTIVE_CONFIG.version, MLS_LEAGUE_ID),
    )
    matches = _rows(cursor)
    values = []
    snapshot_count = retroactive_count = 0
    for match in matches:
        value = None
        if all(match.get(key) is not None for key in ("lambda_home", "lambda_away", "lambda_total")):
            value = {
                "lambda_home": float(match["lambda_home"]),
                "lambda_away": float(match["lambda_away"]),
                "lambda_total": float(match["lambda_total"]),
            }
            snapshot_count += 1
        else:
            value = calculate_fixture_lambda(history, match)
            if value is not None:
                retroactive_count += 1
        if value is not None:
            values.append(value)
    count = len(values)
    home = sum(item["lambda_home"] for item in values) / count if count else None
    away = sum(item["lambda_away"] for item in values) / count if count else None
    total = sum(item["lambda_total"] for item in values) / count if count else None
    return {
        "status": "no_upcoming_fixtures_recent_fallback" if count else "no_upcoming_fixtures_no_recent_lambda",
        "window_days": 30,
        "future_fixtures": 0,
        "matches_with_snapshot": 0,
        "lambda_home": round(home, 4) if home is not None else None,
        "lambda_away": round(away, 4) if away is not None else None,
        "lambda_total": round(total, 4) if total is not None else None,
        "first_kickoff": None,
        "last_kickoff": None,
        "source": "recent_played_matches_last_30_days",
        "label": "ultimele 30 zile",
        "matches_played": len(matches),
        "matches_with_lambda": count,
        "snapshot_matches": snapshot_count,
        "retroactive_matches": retroactive_count,
        "formula_version": ACTIVE_CONFIG.version,
    }


def _read_forecast_lambda_30d(cursor) -> dict[str, Any]:
    """Average future fixture Lambdas, filling missing snapshots with the chronological engine."""
    cursor.execute(
        """
        SELECT f.fixture_id::text AS fixture_id,
               f.match_date::text AS match_date,
               f.home_team_id::text AS home_team_id,
               f.away_team_id::text AS away_team_id,
               s.lambda_home, s.lambda_away, s.lambda_total
        FROM usa_mls.schedule AS f
        LEFT JOIN LATERAL (
            SELECT snapshot.lambda_home, snapshot.lambda_away, snapshot.lambda_total
            FROM usa_mls.lambda_snapshots AS snapshot
            WHERE snapshot.fixture_id = f.fixture_id
              AND snapshot.match_start = f.match_date
              AND snapshot.calculated_at < snapshot.match_start
              AND snapshot.frozen_at IS NULL
              AND snapshot.formula_version = %s
            ORDER BY snapshot.calculated_at DESC
            LIMIT 1
        ) AS s ON TRUE
        WHERE f.league_id = %s
          AND f.match_date > NOW()
          AND f.match_date <= NOW() + INTERVAL '30 days'
          AND UPPER(BTRIM(COALESCE(f.status_short, 'NS'))) NOT IN
              ('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')
        ORDER BY f.match_date ASC, f.fixture_id ASC
        """,
        (ACTIVE_CONFIG.version, MLS_LEAGUE_ID),
    )
    fixtures = _rows(cursor)
    future_count = len(fixtures)
    if future_count == 0:
        return _read_recent_played_lambda_30d(cursor)

    missing_snapshots = [
        fixture for fixture in fixtures
        if not all(fixture.get(key) is not None
                   for key in ("lambda_home", "lambda_away", "lambda_total"))
    ]
    history = _read_history(cursor) if missing_snapshots else []
    values = []
    snapshot_count = calculated_count = 0
    for fixture in fixtures:
        if all(fixture.get(key) is not None
               for key in ("lambda_home", "lambda_away", "lambda_total")):
            value = {
                "lambda_home": float(fixture["lambda_home"]),
                "lambda_away": float(fixture["lambda_away"]),
                "lambda_total": float(fixture["lambda_total"]),
            }
            snapshot_count += 1
        else:
            value = calculate_fixture_lambda(history, fixture)
            if value is not None:
                calculated_count += 1
        if value is not None:
            values.append(value)

    count = len(values)
    home = sum(item["lambda_home"] for item in values) / count if count else None
    away = sum(item["lambda_away"] for item in values) / count if count else None
    total = sum(item["lambda_total"] for item in values) / count if count else None
    status = "available" if count == future_count else ("partial" if count else "no_pre_match_lambda")
    if snapshot_count == future_count:
        source = "future_schedule_pre_kickoff_lambda_snapshots"
    elif snapshot_count and calculated_count:
        source = "future_schedule_snapshots_plus_engine_fallback"
    elif calculated_count:
        source = "future_schedule_engine_calculation"
    else:
        source = "future_schedule_pre_kickoff_lambda_snapshots"
    return {
        "status": status,
        "window_days": 30,
        "future_fixtures": future_count,
        "matches_with_snapshot": snapshot_count,
        "matches_with_lambda": count,
        "matches_calculated_from_history": calculated_count,
        "lambda_home": round(home, 4) if home is not None else None,
        "lambda_away": round(away, 4) if away is not None else None,
        "lambda_total": round(total, 4) if total is not None else None,
        "first_kickoff": fixtures[0].get("match_date"),
        "last_kickoff": fixtures[-1].get("match_date"),
        "source": source,
        "formula_version": ACTIVE_CONFIG.version,
    }

def _read_logo_map(cursor, season: int) -> dict[str, str | None]:
    """Read MLS team crests from the canonical teams table, keyed by team_id."""
    cursor.execute(
        """
        SELECT DISTINCT ON (t.team_id)
               t.team_id::text AS team_id, t.logo
        FROM usa_mls.teams AS t
        INNER JOIN usa_mls.standings AS s ON s.team_id = t.team_id
        WHERE s.league_id = %s AND s.season = %s
        ORDER BY t.team_id, (NULLIF(BTRIM(t.logo), '') IS NULL), t.logo
        """,
        (MLS_LEAGUE_ID, season),
    )
    return {str(row[0]): row[1] for row in cursor.fetchall()}

def _read_all_logo_map(cursor) -> dict[str, str | None]:
    """Read crests for every synced MLS team, including historical clubs."""
    cursor.execute(
        """
        SELECT team_id::text AS team_id, logo
        FROM usa_mls.teams
        WHERE NULLIF(BTRIM(logo), '') IS NOT NULL
        ORDER BY team_id
        """
    )
    return {str(row[0]): row[1] for row in cursor.fetchall()}


def _snapshot_dir() -> Path:
    default_root = Path(__file__).resolve().parents[3] / "data"
    root = Path(os.environ.get("LAMBDA_MLS_DATA_DIR", str(default_root))).expanduser()
    return root / "mls-usa" / "lambda"


def _format_lambda(value: float | None) -> str:
    return f"{value:.2f}".replace(".", ",") if isinstance(value, (int, float)) else "—"


def _match_status_label(status: Any) -> str:
    code = str(status or "").strip().upper()
    labels = {
        "NS": "PROGRAMAT", "TBD": "DATĂ DE STABILIT",
        "PST": "AMÂNAT", "CANC": "ANULAT", "ABD": "ABANDONAT",
        "SUSP": "SUSPENDAT", "INT": "ÎNTRERUPT",
        "1H": "ÎN DESFĂȘURARE", "HT": "PAUZĂ", "2H": "ÎN DESFĂȘURARE",
        "ET": "PRELUNGIRI", "BT": "PAUZĂ PRELUNGIRI", "P": "PENALTY",
        "LIVE": "LIVE", "FT": "TERMINAT", "AET": "DUPĂ PRELUNGIRI",
        "PEN": "DUPĂ PENALTY",
    }
    return labels.get(code, code or "STATUS NECUNOSCUT")


def _team_oriented_lambdas(value: dict[str, Any] | None, is_home: bool) -> tuple[float | None, float | None, float | None]:
    if not value:
        return None, None, None
    home, away = value.get("lambda_home"), value.get("lambda_away")
    own, opponent = (home, away) if is_home else (away, home)
    total = home + away if isinstance(home, (int, float)) and isinstance(away, (int, float)) else None
    return own, opponent, total


def _read_frozen_match_snapshots(cursor, fixture_ids: list[int]) -> dict[str, dict[str, Any]]:
    """Read only authentic pre-kickoff snapshots frozen at match start."""
    if not fixture_ids:
        return {}
    cursor.execute(
        """
        SELECT s.fixture_id, s.lambda_home, s.lambda_away, s.lambda_total,
               s.formula_version, s.calculated_at, s.frozen_at, s.legacy_import
        FROM usa_mls.lambda_snapshots AS s
        INNER JOIN usa_mls.matches AS m
            ON m.fixture_id = s.fixture_id
           AND m.match_date = s.match_start
        WHERE s.fixture_id = ANY(%s::bigint[])
          AND s.calculated_at < s.match_start
          AND s.frozen_at IS NOT NULL
        """,
        (fixture_ids,),
    )
    return {
        str(row[0]): {
            "lambda_home": float(row[1]), "lambda_away": float(row[2]),
            "lambda_total": float(row[3]), "formula_version": row[4],
            "calculated_at": row[5], "frozen_at": row[6],
            "legacy_import": bool(row[7]),
        }
        for row in cursor.fetchall()
    }


def _read_future_match_snapshots(cursor, fixture_ids: list[int]) -> dict[str, dict[str, Any]]:
    """Read only active-formula, unfrozen snapshots calculated before kickoff."""
    if not fixture_ids:
        return {}
    cursor.execute(
        """
        SELECT s.fixture_id, s.lambda_home, s.lambda_away, s.lambda_total,
               s.formula_version, s.calculated_at, s.frozen_at, s.legacy_import
        FROM usa_mls.schedule AS f
        INNER JOIN usa_mls.lambda_snapshots AS s
            ON s.fixture_id = f.fixture_id
           AND s.match_start = f.match_date
           AND s.calculated_at < s.match_start
           AND s.frozen_at IS NULL
           AND s.formula_version = %s
        WHERE f.fixture_id = ANY(%s::bigint[])
        """,
        (ACTIVE_CONFIG.version, fixture_ids),
    )
    return {
        str(row[0]): {
            "lambda_home": float(row[1]), "lambda_away": float(row[2]),
            "lambda_total": float(row[3]), "formula_version": row[4],
            "calculated_at": row[5], "frozen_at": row[6],
            "legacy_import": bool(row[7]),
        }
        for row in cursor.fetchall()
    }


def _home_away_score(home_goals: Any, away_goals: Any) -> str:
    """Format the result in canonical home:away order, matching the card layout."""
    return f"{home_goals} : {away_goals}"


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
                       al.logo AS away_team_logo,
                       f.status_short,
                       f.status_long
                FROM usa_mls.schedule f
                LEFT JOIN usa_mls.teams hl ON hl.team_id = f.home_team_id
                LEFT JOIN usa_mls.teams al ON al.team_id = f.away_team_id
                WHERE f.league_id = %s
                  AND f.match_date > NOW()
                  AND UPPER(BTRIM(COALESCE(f.status_short, 'NS'))) NOT IN
                      ('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')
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


@router.get("/mls/calendar")
def calendar() -> dict[str, Any]:
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            data = _calendar_data(cursor)
        return {"data": data, "database": "connected_read_only"}
    except Exception:
        return {"data": {"today": None, "phases": [], "selected_phase": None,
                         "selection_status": "unavailable"},
                "database": "unavailable"}
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()


@router.get("/mls/overview")
def overview() -> dict[str, Any]:
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            # Core league data must remain available even if optional metadata is absent.
            season = _latest_season(cursor)
            available_groups = _available_group_names(cursor, season)
            try:
                calendar_data = _calendar_data(cursor)
            except Exception:
                calendar_data = {
                    "selected_phase": None,
                    "selection_status": "unavailable",
                }

            try:
                historical_goals = _read_historical_goals_12m(cursor)
            except Exception:
                historical_goals = {
                    "window": "previous_12_calendar_months",
                    "matches": 0,
                    "home_goals_per_match": None,
                    "away_goals_per_match": None,
                    "total_goals_per_match": None,
                }
            try:
                forecast_lambda = _read_forecast_lambda_30d(cursor)
            except Exception:
                forecast_lambda = {
                    "status": "unavailable",
                    "window_days": 30,
                    "future_fixtures": 0,
                    "matches_with_snapshot": 0,
                    "lambda_home": None,
                    "lambda_away": None,
                    "lambda_total": None,
                    "first_kickoff": None,
                    "last_kickoff": None,
                    "source": "future_schedule_pre_kickoff_lambda_snapshots",
                    "formula_version": ACTIVE_CONFIG.version,
                }
            total = historical_goals["total_goals_per_match"]

            phase = calendar_data.get("selected_phase")
            sections = [{"id": "all", "name": "MLS", "available": bool(season), "kind": "overall"}]

            # Job telemetry is supplementary; its failure must never hide league sections.
            job_state: dict[str, dict[str, Any]] = {}
            try:
                cursor.execute(
                    """
                    SELECT job_name, last_success_at, last_finished_at, status, result
                    FROM common.job_status
                    WHERE job_name IN ('mls_sync', 'mls_calibration')
                    """
                )
                job_rows = cursor.fetchall()
                job_state = {
                    row[0]: {
                        "last_success_at": row[1],
                        "last_finished_at": row[2],
                        "status": row[3],
                        "result": row[4] or {},
                    }
                    for row in job_rows
                }
            except Exception:
                job_state = {}

            sync_state = job_state.get("mls_sync", {})
            calibration_state = job_state.get("mls_calibration", {})
            calibration_result = calibration_state.get("result") or {}
            calibration_candidates = calibration_result.get("eligible_candidates") or []

        return {
            "data": {
                "league": LEAGUE,
                "season": season,
                # Backward-compatible alias: this is historical goals/match, not forecast Lambda.
                "lambda_total": _format_lambda(total),
                "historical_goals_12m": historical_goals,
                "forecast_lambda_30d": forecast_lambda,
                "last_sync_success_at": sync_state.get("last_success_at"),
                "last_sync_status": sync_state.get("status", "never_run"),
                "last_calibration_at": calibration_state.get("last_finished_at"),
                "last_calibration_status": calibration_state.get("status", "never_run"),
                "calibration_has_candidate": bool(calibration_candidates),
                "calibration_candidates": calibration_candidates,
                "format": {
                    "season_key": phase.get("season_key") if phase else None,
                    "phase_name": phase.get("phase_name") if phase else None,
                    "format_key": (phase.get("rules") or {}).get("format_key") if phase else None,
                    "standings_mode": (phase.get("rules") or {}).get("standings_mode") if phase else None,
                    "selection_status": calendar_data.get("selection_status", "unavailable"),
                },
                "sections": sections,
            },
            "database": "connected_read_only",
        }
    except Exception:
        return {
            "data": {
                "league": LEAGUE,
                "season": None,
                "lambda_total": "—",
                "historical_goals_12m": {
                    "window": "previous_12_calendar_months",
                    "matches": 0,
                    "home_goals_per_match": None,
                    "away_goals_per_match": None,
                    "total_goals_per_match": None,
                },
                "forecast_lambda_30d": {
                    "status": "unavailable",
                    "window_days": 30,
                    "future_fixtures": 0,
                    "matches_with_snapshot": 0,
                    "lambda_home": None,
                    "lambda_away": None,
                    "lambda_total": None,
                    "source": "future_schedule_pre_kickoff_lambda_snapshots",
                    "formula_version": ACTIVE_CONFIG.version,
                },
                "format": {"standings_mode": None, "selection_status": "unavailable"},
                "sections": [],
            },
            "database": "unavailable",
        }
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()


@router.get("/mls/sources/match-stats/status")
def match_stats_source_status() -> dict[str, Any]:
    """Expose match_stats xG reconciliation coverage without conflating it with ASA."""
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*)::int,
                       COUNT(*) FILTER (WHERE reconciliation_status = 'matched')::int,
                       COUNT(*) FILTER (WHERE reconciliation_status = 'partial')::int,
                       COUNT(*) FILTER (WHERE reconciliation_status = 'unmatched')::int
                FROM usa_mls.match_stats_xg
                """
            )
            total, matched, partial, unmatched = map(int, cursor.fetchone())
        return {
            "source": "match_stats",
            "status": "available" if total and matched == total else ("partial" if total else "not_synced"),
            "database": "lambda_read_only",
            "fixture_groups": total,
            "matched_fixture_groups": matched,
            "partial_fixture_groups": partial,
            "unmatched_fixture_groups": unmatched,
            "missing_xg_fixture_groups": unmatched,
            "matched_coverage_pct": round(100 * matched / total, 2) if total else 0.0,
            "coverage_denominator": "fixture groups present in usa_mls.match_stats_xg; not all MLS history matches",
            "coverage_note": (
                "unmatched means both expected_goals values are missing; "
                "the fixture/team ID mapping can still be valid"
            ),
        }
    except Exception:
        return {
            "source": "match_stats",
            "status": "unavailable",
            "database": "unavailable",
            "fixture_groups": 0,
            "matched_fixture_groups": 0,
            "partial_fixture_groups": 0,
            "unmatched_fixture_groups": 0,
            "missing_xg_fixture_groups": 0,
            "matched_coverage_pct": 0.0,
            "coverage_denominator": "fixture groups present in usa_mls.match_stats_xg; not all MLS history matches",
            "coverage_note": (
                "unmatched means both expected_goals values are missing; "
                "the fixture/team ID mapping can still be valid"
            ),
        }
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()


@router.get("/mls/standings/{group}")
def standings(group: str) -> dict[str, Any]:
    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            season = _latest_season(cursor)
            if season is None:
                return {"data": [], "season": None, "database": "connected_read_only"}
            group_name = None if group == "all" else _resolve_group_name(cursor, group, season)
            if group != "all" and group_name is None:
                error = "single_table_group_not_configured" if group == "overall" else "unknown_standings_group"
                return {"data": [], "season": season, "error": error,
                        "database": "connected_read_only"}
            if group == "all":
                cursor.execute(
                    """
                    SELECT DISTINCT ON (team_id) team_id, team_name, NULL::integer AS rank
                    FROM usa_mls.standings
                    WHERE league_id = %s AND season = %s
                    ORDER BY team_id, rank ASC NULLS LAST, team_name ASC
                    """,
                    (MLS_LEAGUE_ID, season),
                )
            else:
                cursor.execute(
                    """
                    WITH latest AS (
                        SELECT team_id, team_name, rank,
                               ROW_NUMBER() OVER (
                                   PARTITION BY team_id
                                   ORDER BY rank ASC
                               ) AS row_number
                        FROM usa_mls.standings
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
                "_lambda_sort": value,
            })
        if group == "all":
            data.sort(key=lambda item: (
                item["_lambda_sort"] is None,
                -(item["_lambda_sort"] or 0.0),
                str(item["name"]).casefold(),
            ))
            rank = 0
            for item in data:
                value = item.pop("_lambda_sort")
                if value is None:
                    item["position"] = "—"
                else:
                    rank += 1
                    item["position"] = rank
        else:
            for item in data:
                item.pop("_lambda_sort", None)
        return {"data": data, "season": season, "group_name": group_name or "MLS",
                "lambda": "—", "database": "connected_read_only"}
    except Exception:
        return {"data": [], "lambda": "—", "database": "unavailable"}
    finally:
        if connection is not None and not connection.closed:
            connection.rollback()
            connection.close()



@router.get("/mls/matches/{fixture_id}")
def match_detail(fixture_id: str) -> dict[str, Any]:
    """Return only verified match details from the isolated read-only database."""
    try:
        numeric_fixture_id = int(fixture_id)
        if numeric_fixture_id <= 0:
            raise ValueError
    except ValueError:
        return {"data": None, "error": "invalid_fixture_id", "database": "not_queried"}

    connection = None
    try:
        connection = connect_read_only()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                WITH match_record AS (
                    SELECT fixture_id, match_date, status_short,
                           home_team_id, home_team_name, away_team_id, away_team_name,
                           home_goals, away_goals, home_ht, away_ht, referee,
                           venue_id, venue_name, venue_city,
                           NULL::text AS status_long
                    FROM usa_mls.matches
                    WHERE league_id = %s AND fixture_id = %s
                    UNION ALL
                    SELECT s.fixture_id, s.match_date, COALESCE(s.status_short, 'NS')::text,
                           s.home_team_id, s.home_team_name, s.away_team_id, s.away_team_name,
                           NULL::integer, NULL::integer, NULL::integer, NULL::integer,
                           NULL::text, s.venue_id, s.venue_name, s.venue_city, s.status_long
                    FROM usa_mls.schedule AS s
                    WHERE s.league_id = %s AND s.fixture_id = %s
                      AND NOT EXISTS (
                          SELECT 1 FROM usa_mls.matches AS existing
                          WHERE existing.league_id = s.league_id
                            AND existing.fixture_id = s.fixture_id
                      )
                )
                SELECT m.fixture_id, m.match_date, m.status_short,
                       m.home_team_id, m.home_team_name, home.logo,
                       m.away_team_id, m.away_team_name, away.logo,
                       m.home_goals, m.away_goals,
                       m.home_ht, m.away_ht, m.referee,
                       COALESCE(NULLIF(BTRIM(m.venue_name), ''), v.name) AS venue_name,
                       COALESCE(NULLIF(BTRIM(m.venue_city), ''), v.city) AS venue_city,
                       m.status_long
                FROM match_record AS m
                LEFT JOIN usa_mls.teams AS home ON home.team_id = m.home_team_id
                LEFT JOIN usa_mls.teams AS away ON away.team_id = m.away_team_id
                LEFT JOIN usa_mls.venues AS v
                  ON v.venue_id = COALESCE(m.venue_id, home.venue_id)
                """,
                (MLS_LEAGUE_ID, numeric_fixture_id, MLS_LEAGUE_ID, numeric_fixture_id),
            )
            row = cursor.fetchone()
            if row is None:
                return {"data": None, "error": "match_not_found",
                        "database": "connected_read_only"}

            recent_form_rows = []
            head_to_head_rows = []
            if str(row[2] or "").upper() not in {"FT", "AET", "PEN"} and row[3] is not None and row[6] is not None:
                cursor.execute(
                    """
                    WITH ranked AS (
                        SELECT team_ref.team_id, m.fixture_id, m.match_date,
                               m.home_team_id, m.home_team_name,
                               m.away_team_id, m.away_team_name,
                               m.home_goals, m.away_goals,
                               ROW_NUMBER() OVER (
                                   PARTITION BY team_ref.team_id
                                   ORDER BY m.match_date DESC, m.fixture_id DESC
                               ) AS team_rank
                        FROM usa_mls.matches AS m
                        CROSS JOIN LATERAL
                            (VALUES (m.home_team_id), (m.away_team_id)) AS team_ref(team_id)
                        WHERE m.league_id = %s
                          AND m.status_short IN ('FT', 'AET', 'PEN')
                          AND team_ref.team_id = ANY(%s::bigint[])
                    )
                    SELECT team_id, fixture_id, match_date, home_team_id,
                           home_team_name, away_team_id, away_team_name,
                           home_goals, away_goals
                    FROM ranked
                    WHERE team_rank <= 5
                    ORDER BY team_id, match_date DESC, fixture_id DESC
                    """,
                    (MLS_LEAGUE_ID, [int(row[3]), int(row[6])]),
                )
                recent_form_rows = cursor.fetchall()
                cursor.execute(
                    """
                    SELECT match_date, home_team_name, away_team_name,
                           home_goals, away_goals
                    FROM usa_mls.matches
                    WHERE league_id = %s
                      AND status_short IN ('FT', 'AET', 'PEN')
                      AND (
                          (home_team_id = %s AND away_team_id = %s)
                          OR (home_team_id = %s AND away_team_id = %s)
                      )
                    ORDER BY match_date DESC, fixture_id DESC
                    LIMIT 5
                    """,
                    (MLS_LEAGUE_ID, int(row[3]), int(row[6]), int(row[6]), int(row[3])),
                )
                head_to_head_rows = cursor.fetchall()

            cursor.execute(
                """
                SELECT home_xg, away_xg
                FROM usa_mls.match_stats_xg
                WHERE fixture_id = %s AND reconciliation_status = 'matched'
                """,
                (numeric_fixture_id,),
            )
            match_stats_xg = cursor.fetchone()

            cursor.execute(
                """
                SELECT home_xg, away_xg
                FROM usa_mls.match_xg
                WHERE fixture_id = %s AND reconciliation_status = 'matched'
                ORDER BY retrieved_at DESC, asa_game_id
                LIMIT 1
                """,
                (numeric_fixture_id,),
            )
            asa_xg = cursor.fetchone()

            cursor.execute(
                """
                SELECT source_id, payload
                FROM common.raw_source_records
                WHERE source_name = 'elefant'
                  AND entity_type = 'match_stats'
                  AND source_id LIKE %s
                ORDER BY source_id
                """,
                (f"{numeric_fixture_id}:%",),
            )
            raw_stats_rows = cursor.fetchall()

            cursor.execute(
                """
                SELECT elapsed, elapsed_extra, team_id, player_id, player_name,
                       assist_id, assist_name, event_type, detail, comments
                FROM usa_mls.match_events
                WHERE fixture_id = %s
                ORDER BY elapsed ASC NULLS LAST, elapsed_extra ASC NULLS FIRST, event_key
                """,
                (numeric_fixture_id,),
            )
            event_rows = cursor.fetchall()

            cursor.execute(
                """
                SELECT lambda_home, lambda_away, lambda_total, formula_version,
                       calculated_at, frozen_at
                FROM usa_mls.lambda_snapshots
                WHERE fixture_id = %s AND match_start = %s
                """,
                (numeric_fixture_id, row[1]),
            )
            snapshot = cursor.fetchone()
            lambda_source = "snapshot" if snapshot is not None else "indisponibil"
            lambda_reason = None
            if snapshot is None and row[1] is not None and row[3] is not None and row[6] is not None:
                try:
                    history = _read_history(cursor)
                    kickoff = _parse_match_datetime(row[1]).astimezone(timezone.utc)
                    calculated = calculate_fixture_lambda(history, {
                        "fixture_id": str(numeric_fixture_id),
                        "match_date": row[1],
                        "match_day": kickoff.date().isoformat(),
                        "home_team_id": str(row[3]),
                        "away_team_id": str(row[6]),
                    })
                except Exception:
                    calculated = None
                if calculated is not None:
                    snapshot = (
                        calculated["lambda_home"], calculated["lambda_away"],
                        calculated["lambda_total"], calculated["formula_version"],
                        None, None,
                    )
                    lambda_source = (
                        "retroactiv" if str(row[2] or "").upper() in {"FT", "AET", "PEN"}
                        else "calculat"
                    )
                else:
                    lambda_reason = "Istoric insuficient înainte de meci"

        home = {"id": int(row[3]), "name": row[4], "logo": row[5]} if row[3] is not None else None
        away = {"id": int(row[6]), "name": row[7], "logo": row[8]} if row[6] is not None else None
        data: dict[str, Any] = {
            "fixture_id": int(row[0]),
            "status": row[2],
            "status_label": _match_status_label(row[2]),
            "home": home,
            "away": away,
        }
        if row[11] is not None and row[12] is not None:
            data["half_time"] = {"home": int(row[11]), "away": int(row[12])}
        if row[13] is not None and str(row[13]).strip():
            data["referee"] = str(row[13]).strip()
        if row[16] is not None and str(row[16]).strip():
            data["status_detail"] = str(row[16]).strip()
        if row[1] is not None:
            local_kickoff = _parse_match_datetime(row[1]).astimezone(
                ZoneInfo("Europe/Berlin")
            )
            data["date"] = local_kickoff.strftime("%d.%m.%Y %H:%M")
            data["kickoff_time"] = local_kickoff.strftime("%H:%M")
            data["date_label"] = local_kickoff.strftime("%d.%m.%Y")
        if row[9] is not None and row[10] is not None:
            data["score"] = {"home": int(row[9]), "away": int(row[10])}
        if row[14] or row[15]:
            data["stadium"] = {"name": row[14], "city": row[15]}
        if recent_form_rows or head_to_head_rows:
            form = {"home_team": [], "away_team": [], "head_to_head": []}
            for item in recent_form_rows:
                team_id, _, match_date, home_id, home_name, away_id, away_name, home_goals, away_goals = item
                if home_goals is None or away_goals is None:
                    continue
                is_home = int(team_id) == int(home_id)
                own_goals, opponent_goals = (
                    (int(home_goals), int(away_goals)) if is_home
                    else (int(away_goals), int(home_goals))
                )
                result = "W" if own_goals > opponent_goals else (
                    "L" if own_goals < opponent_goals else "D"
                )
                form["home_team" if int(team_id) == int(row[3]) else "away_team"].append({
                    "date": _parse_match_datetime(match_date).astimezone(
                        ZoneInfo("Europe/Berlin")
                    ).strftime("%d.%m.%Y"),
                    "opponent": away_name if is_home else home_name,
                    "score": f"{own_goals} : {opponent_goals}",
                    "result": result,
                })
            for item in head_to_head_rows:
                match_date, home_name, away_name, home_goals, away_goals = item
                if home_goals is None or away_goals is None:
                    continue
                form["head_to_head"].append({
                    "date": _parse_match_datetime(match_date).astimezone(
                        ZoneInfo("Europe/Berlin")
                    ).strftime("%d.%m.%Y"),
                    "home": home_name,
                    "away": away_name,
                    "score": f"{int(home_goals)} : {int(away_goals)}",
                })
            if any(form.values()):
                data["form"] = form
        stat_fields = (
            "shots_on_goal", "shots_total", "blocked_shots", "shots_insidebox",
            "shots_outsidebox", "fouls", "corner_kicks", "offsides",
            "ball_possession", "yellow_cards", "red_cards", "goalkeeper_saves",
            "total_passes", "passes_accurate", "pass_percentage", "goals_prevented",
        )
        team_stats = {"home": {}, "away": {}}
        team_ids = {str(row[3]): "home", str(row[6]): "away"}
        for _, payload in raw_stats_rows:
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except (TypeError, ValueError):
                    continue
            if not isinstance(payload, dict):
                continue
            side = team_ids.get(str(payload.get("team_id")))
            if side is None:
                continue
            values = {
                field: payload[field]
                for field in stat_fields
                if field in payload and payload[field] is not None
            }
            if values:
                team_stats[side].update(values)
        if any(team_stats.values()):
            data["statistics"] = team_stats

        events = []
        for item in event_rows:
            (elapsed, elapsed_extra, team_id, player_id, player_name,
             assist_id, assist_name, event_type, detail, comments) = item
            side = (
                "home" if team_id is not None and row[3] is not None and int(team_id) == int(row[3])
                else "away" if team_id is not None and row[6] is not None and int(team_id) == int(row[6])
                else None
            )
            if side is None:
                continue
            type_text = str(event_type or "").strip().lower()
            detail_text = str(detail or "").strip()
            combined = (detail_text + " " + str(comments or "")).lower()
            if "penalty shootout" in combined or "penalty shoot-out" in combined or "shootout" in combined:
                kind = "shootout"
            elif "own goal" in combined or "autogol" in combined:
                kind = "own_goal"
            elif "missed penalty" in combined or "penalty missed" in combined:
                kind = "penalty_missed"
            elif "penalty" in combined:
                kind = "penalty"
            elif type_text == "goal":
                kind = "goal"
            elif type_text == "card" and "red" in combined:
                kind = "red_card"
            elif type_text == "card":
                kind = "yellow_card"
            elif type_text in {"subst", "substitution"} or "substitution" in combined:
                kind = "substitution"
            else:
                kind = "other"
            minute = None
            if elapsed is not None:
                minute = str(int(elapsed))
                if elapsed_extra is not None:
                    minute += "+" + str(int(elapsed_extra))
                minute += "'"
            events.append({
                "side": side,
                "minute": minute,
                "kind": kind,
                "event_type": event_type,
                "detail": detail_text or None,
                "player": player_name,
                "assist": assist_name,
                "comments": comments,
            })
        if events:
            data["events"] = events

        if match_stats_xg is not None:
            data["xg"] = {"match_stats": {
                "home": float(match_stats_xg[0]) if match_stats_xg[0] is not None else None,
                "away": float(match_stats_xg[1]) if match_stats_xg[1] is not None else None,
            }}
        if asa_xg is not None:
            data.setdefault("xg", {})["asa"] = {
                "home": float(asa_xg[0]) if asa_xg[0] is not None else None,
                "away": float(asa_xg[1]) if asa_xg[1] is not None else None,
            }
        if snapshot is not None:
            data["lambda"] = {
                "home": float(snapshot[0]),
                "away": float(snapshot[1]),
                "total": float(snapshot[2]),
                "formula_version": snapshot[3],
                "calculated_at": snapshot[4].isoformat() if snapshot[4] else None,
                "frozen_at": snapshot[5].isoformat() if snapshot[5] else None,
            }
            data["lambda_source"] = lambda_source
        elif lambda_reason:
            data["lambda_reason"] = lambda_reason
        if str(row[2] or "").upper() == "AET":
            data["result_type"] = "after_extra_time"
        elif str(row[2] or "").upper() == "PEN":
            data["result_type"] = "after_penalties"
        return {"data": data, "database": "connected_read_only"}
    except Exception:
        return {"data": None, "error": "match_detail_unavailable",
                "database": "unavailable"}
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
            completed_history = _read_completed_history(cursor)
            logos = _read_all_logo_map(cursor)
            cursor.execute(
                """
                SELECT team_name
                FROM usa_mls.teams
                WHERE team_id = %s
                """,
                (numeric_team_id,),
            )
            name_row = cursor.fetchone()
            team_history = [r for r in completed_history
                            if str(r["home_team_id"]) == str(numeric_team_id)
                            or str(r["away_team_id"]) == str(numeric_team_id)]
            team_history.sort(key=lambda r: (str(r["match_date"]), str(r["fixture_id"])), reverse=True)
            historical_ids = [int(row["fixture_id"]) for row in team_history[:5]]
            frozen_by_id = _read_frozen_match_snapshots(cursor, historical_ids)
        team_name = name_row[0] if name_row else "—"
        last_five = []
        for row in team_history[:5]:
            is_home = str(row["home_team_id"]) == str(numeric_team_id)
            opponent_id = str(row["away_team_id"] if is_home else row["home_team_id"])
            item = frozen_by_id.get(str(row["fixture_id"]))
            lambda_source = "snapshot" if item is not None else "retroactiv"
            if item is None:
                item = calculate_fixture_lambda(history, row)
                if item is None:
                    lambda_source = "indisponibil"
            own_match_lambda, opponent_match_lambda, match_total = _team_oriented_lambdas(item, is_home)
            last_five.append({
                "fixture_id": str(row["fixture_id"]),
                "date": _parse_match_datetime(row["match_date"])
                    .astimezone(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y"),
                "opponent": row["away_team_name"] if is_home else row["home_team_name"],
                "opponent_id": int(opponent_id),
                "opponent_logo": logos.get(opponent_id),
                "venue": "Acasă" if is_home else "Deplasare",
                "score": _home_away_score(row["home_goals"], row["away_goals"]),
                "lambda_team": _format_lambda(own_match_lambda),
                "lambda_opponent": _format_lambda(opponent_match_lambda),
                "lambda_total": _format_lambda(match_total),
                "lambda_source": lambda_source,
                "lambda_reason": "Istoric insuficient înainte de meci" if item is None else None,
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
    future_snapshots: dict[str, dict[str, Any]] = {}
    if future:
        snapshot_connection = None
        try:
            snapshot_connection = connect_read_only()
            with snapshot_connection.cursor() as cursor:
                future_snapshots = _read_future_match_snapshots(
                    cursor, [int(item["fixture_id"]) for item in future]
                )
        except Exception:
            snapshot_status = "unavailable"
        finally:
            if snapshot_connection is not None and not snapshot_connection.closed:
                snapshot_connection.rollback()
                snapshot_connection.close()
    next_three = []
    for fixture in future:
        value = future_snapshots.get(str(fixture["fixture_id"]))
        lambda_source = "snapshot" if value is not None else "calculat"
        if value is None:
            value = calculate_fixture_lambda(history, fixture)
            if value is None:
                lambda_source = "indisponibil"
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
            "lambda_source": lambda_source,
            "lambda_reason": "Istoric insuficient înainte de meci" if value is None else None,
            "status_short": fixture.get("status_short") or "NS",
            "status_long": fixture.get("status_long"),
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
