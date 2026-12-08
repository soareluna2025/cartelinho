"""Read-only server preflight for actual MLS data and SELECT column privileges."""
from __future__ import annotations

import json
from typing import Any

from backend.core.read_only_db import connect_read_only
from backend.leagues.mls.engine import ACTIVE_CONFIG, run_chronological_engine
from backend.leagues.mls.learning_api import _configured_league_id

FIXTURES_COLUMNS = (
    "fixture_id", "league_id", "season", "match_date",
    "home_team_id", "home_team_name", "away_team_id", "away_team_name",
    "venue_id", "venue_name", "venue_city",
)
HISTORY_COLUMNS = (
    "fixture_id", "league_id", "season", "match_date", "status_short",
    "home_team_id", "away_team_id", "home_goals", "away_goals",
)
STANDINGS_COLUMNS = (
    "league_id", "season", "group_name", "team_id", "team_name", "rank",
)
TEAMS_COLUMNS = ("team_id", "logo", "venue_id")
MATCH_STATS_COLUMNS = (
    "fixture_id", "team_id", "team_name", "expected_goals", "created_at", "goals_prevented",
)
MATCH_EVENTS_COLUMNS = (
    "fixture_id", "elapsed", "elapsed_extra", "team_id", "player_id", "player_name",
    "assist_id", "assist_name", "type", "detail", "comments",
)


def _column_access(cursor, table: str, required: tuple[str, ...]) -> list[dict[str, Any]]:
    if table not in {"fixtures", "fixtures_history", "standings", "teams", "match_stats", "match_events"}:
        raise ValueError("Unsupported MLS table")
    relation = f"public.{table}"
    cursor.execute(
        f"""
        SELECT req.column_name,
               (a.attnum IS NOT NULL) AS column_exists,
               CASE WHEN a.attnum IS NULL THEN FALSE
                    ELSE has_column_privilege(
                        current_user, '{relation}'::regclass, a.attnum, 'SELECT'
                    )
               END AS can_select
        FROM unnest(%s::text[]) AS req(column_name)
        LEFT JOIN pg_attribute a
          ON a.attrelid = '{relation}'::regclass
         AND a.attname = req.column_name
         AND a.attnum > 0
         AND NOT a.attisdropped
        ORDER BY array_position(%s::text[], req.column_name)
        """,
        (list(required), list(required)),
    )
    return [
        {"column": name, "exists": bool(exists), "select": bool(can_select)}
        for name, exists, can_select in cursor.fetchall()
    ]


def _grant_statement(table: str, missing: list[str]) -> str | None:
    if table not in {"fixtures", "teams", "match_stats", "venues"}:
        raise ValueError("Unsupported grant target")
    if not missing:
        return None
    columns = ", ".join(missing)
    return (
        f"GRANT SELECT ({columns}) ON TABLE public.{table} "
        "TO cartelinho_reader;"
    )


def main() -> int:
    league_id = _configured_league_id()
    connection = connect_read_only()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SHOW transaction_read_only")
            read_only = cursor.fetchone()[0] == "on"
            fixtures = _column_access(cursor, "fixtures", FIXTURES_COLUMNS)
            history_access = _column_access(cursor, "fixtures_history", HISTORY_COLUMNS)
            standings = _column_access(cursor, "standings", STANDINGS_COLUMNS)
            teams = _column_access(cursor, "teams", TEAMS_COLUMNS)
            match_stats = _column_access(cursor, "match_stats", MATCH_STATS_COLUMNS)
            match_events = _column_access(cursor, "match_events", MATCH_EVENTS_COLUMNS)
            cursor.execute("SELECT to_regclass('public.venues')")
            venues_exists = cursor.fetchone()[0] is not None
            venues = []
            if venues_exists:
                cursor.execute("""
                    SELECT a.attname,
                           has_column_privilege(current_user, a.attrelid, a.attnum, 'SELECT')
                    FROM pg_attribute a
                    WHERE a.attrelid = 'public.venues'::regclass
                      AND a.attnum > 0 AND NOT a.attisdropped
                    ORDER BY a.attnum
                """)
                venues = [
                    {"column": name, "exists": True, "select": bool(can_select)}
                    for name, can_select in cursor.fetchall()
                ]
            standings_ready = all(item["exists"] and item["select"] for item in standings)
            latest_season = None
            if standings_ready:
                cursor.execute(
                    """
                    SELECT MAX(season)
                    FROM public.standings
                    WHERE league_id = %s
                      AND group_name IN ('Western Conference', 'Eastern Conference')
                    """,
                    (league_id,),
                )
                season_row = cursor.fetchone()
                latest_season = season_row[0] if season_row else None
            history_ready_for_total = all(item["exists"] and item["select"] for item in history_access)
            history_rows: list[dict[str, Any]] = []
            if history_ready_for_total:
                cursor.execute(
                    """
                    SELECT fixture_id::text AS fixture_id,
                           match_date::text AS match_date,
                           to_char(match_date AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS match_day,
                           home_team_id::text AS home_team_id,
                           away_team_id::text AS away_team_id,
                           home_goals, away_goals
                    FROM public.fixtures_history
                    WHERE league_id = %s AND status_short = 'FT'
                      AND match_date IS NOT NULL
                      AND home_team_id IS NOT NULL AND away_team_id IS NOT NULL
                      AND home_goals IS NOT NULL AND away_goals IS NOT NULL
                    ORDER BY match_date ASC, fixture_id ASC
                    """,
                    (league_id,),
                )
                history_names = [item[0] for item in cursor.description]
                history_rows = [
                    dict(zip(history_names, row)) for row in cursor.fetchall()
                ]
            lambda_total_mls = None
            if history_ready_for_total and latest_season is not None:
                cursor.execute(
                    """
                    SELECT AVG(home_goals) + AVG(away_goals)
                    FROM public.fixtures_history
                    WHERE league_id = %s AND season = %s AND status_short = 'FT'
                      AND home_goals IS NOT NULL AND away_goals IS NOT NULL
                    """,
                    (league_id, latest_season),
                )
                total_row = cursor.fetchone()
                lambda_total_mls = float(total_row[0]) if total_row and total_row[0] is not None else None
            fixtures_ready = all(item["exists"] and item["select"] for item in fixtures)
            future_fixture_count = None
            if fixtures_ready and latest_season is not None:
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM public.fixtures
                    WHERE league_id = %s AND season = %s AND match_date > NOW()
                    """,
                    (league_id, latest_season),
                )
                future_fixture_count = int(cursor.fetchone()[0])
            logos_ready = all(item["exists"] and item["select"] for item in teams)
            match_stats_ready = all(item["exists"] and item["select"] for item in match_stats)
            venues_ready = bool(venues) and all(item["select"] for item in venues)
            match_stats_rows = None
            if match_stats_ready and fixtures_ready:
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM public.match_stats ms
                    JOIN public.fixtures f ON f.fixture_id = ms.fixture_id
                    WHERE f.league_id = %s AND ms.expected_goals IS NOT NULL
                """, (league_id,))
                match_stats_rows = int(cursor.fetchone()[0])
            venue_rows = None
            if venues_ready:
                cursor.execute("SELECT COUNT(*) FROM public.venues")
                venue_rows = int(cursor.fetchone()[0])
            logo_team_count = None
            teams_with_logo = None
            if logos_ready and standings_ready and latest_season is not None:
                cursor.execute(
                    """
                    SELECT COUNT(DISTINCT s.team_id),
                           COUNT(DISTINCT s.team_id) FILTER (
                               WHERE NULLIF(BTRIM(t.logo), '') IS NOT NULL
                           )
                    FROM public.standings s
                    LEFT JOIN public.teams t ON t.team_id = s.team_id
                    WHERE s.league_id = %s AND s.season = %s
                      AND s.group_name IN ('Western Conference', 'Eastern Conference')
                    """,
                    (league_id, latest_season),
                )
                logo_team_count, teams_with_logo = cursor.fetchone()
                logo_team_count = int(logo_team_count or 0)
                teams_with_logo = int(teams_with_logo or 0)
        connection.rollback()
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()

    history_report: dict[str, Any]
    if all(item["exists"] and item["select"] for item in history_access):
        try:
            engine = run_chronological_engine(history_rows, ACTIVE_CONFIG)
            history_report = {
                "status": engine["status"],
                "matches_loaded": engine["matches_loaded"],
                "matches_calculated": engine["matches_calculated"],
                "formula_version": engine["formula_version"],
                "metrics": engine["metrics"],
            }
        except Exception as exc:
            history_report = {"status": "unavailable", "error_type": type(exc).__name__}
    else:
        history_report = {
            "status": "permission_or_schema_blocked",
            "missing_or_denied_columns": [
                item["column"] for item in history_access
                if not item["exists"] or not item["select"]
            ],
        }

    fixtures_missing_privilege = [
        item["column"] for item in fixtures if item["exists"] and not item["select"]
    ]
    fixtures_missing_schema = [item["column"] for item in fixtures if not item["exists"]]
    teams_missing_privilege = [
        item["column"] for item in teams if item["exists"] and not item["select"]
    ]
    teams_missing_schema = [item["column"] for item in teams if not item["exists"]]
    match_stats_missing_privilege = [
        item["column"] for item in match_stats if item["exists"] and not item["select"]
    ]
    match_stats_missing_schema = [item["column"] for item in match_stats if not item["exists"]]
    match_events_missing_privilege = [
        item["column"] for item in match_events if item["exists"] and not item["select"]
    ]
    match_events_missing_schema = [
        item["column"] for item in match_events if not item["exists"]
    ]
    match_events_ready = all(item["exists"] and item["select"] for item in match_events)
    venues_missing_privilege = [item["column"] for item in venues if not item["select"]]
    report = {
        "database": "elefant",
        "role": "cartelinho_reader",
        "transaction_read_only": read_only,
        "league_id": league_id,
        "latest_standings_season": latest_season,
        "lambda_total_mls": lambda_total_mls,
        "history": history_report,
        "fixtures": {
            "required_columns": fixtures,
            "select_ready": all(item["exists"] and item["select"] for item in fixtures),
            "future_fixture_count": future_fixture_count,
            "missing_or_denied_columns": fixtures_missing_privilege + fixtures_missing_schema,
            "schema_missing_columns": fixtures_missing_schema,
            "minimum_grant_if_columns_exist": _grant_statement("fixtures", fixtures_missing_privilege),
        },
        "standings": {
            "select_ready": standings_ready,
            "required_columns": standings,
        },
        "match_events": {
            "select_ready": match_events_ready,
            "required_columns": match_events,
            "missing_or_denied_columns": match_events_missing_privilege + match_events_missing_schema,
            "schema_missing_columns": match_events_missing_schema,
        },
        "match_stats_xg": {
            "select_ready": match_stats_ready,
            "required_columns": match_stats,
            "rows_with_expected_goals": match_stats_rows,
            "missing_or_denied_columns": match_stats_missing_privilege + match_stats_missing_schema,
            "minimum_grant_if_columns_exist": _grant_statement("match_stats", match_stats_missing_privilege),
        },
        "venues": {
            "table_exists": venues_exists,
            "select_ready": venues_ready,
            "required_columns": venues,
            "source_rows": venue_rows,
            "missing_or_denied_columns": venues_missing_privilege,
            "minimum_grant_if_columns_exist": _grant_statement("venues", venues_missing_privilege),
        },
        "team_logos": {
            "source": "public.teams.logo",
            "join_key": "team_id",
            "select_ready": logos_ready,
            "required_columns": teams,
            "teams_in_current_mls_standings": logo_team_count,
            "teams_with_logo": teams_with_logo,
            "missing_or_denied_columns": teams_missing_privilege + teams_missing_schema,
            "minimum_grant_if_columns_exist": _grant_statement("teams", teams_missing_privilege),
        },
        "writes_performed": False,
        "grant_executed": False,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    history_ready = history_report["status"] not in {"unavailable", "permission_or_schema_blocked"}
    return 0 if read_only and standings_ready and logos_ready and history_ready and match_stats_ready and venues_ready and match_events_ready else 2


if __name__ == "__main__":
    raise SystemExit(main())
