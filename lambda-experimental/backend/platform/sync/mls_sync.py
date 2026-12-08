"""Idempotent MLS source-to-Lambda database synchronizer.

Elefant connections are SELECT-only. All writes are confined to the isolated
Lambda database. ASA xG and match_stats xG remain separate sources.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

from psycopg2.extras import Json, execute_values

from backend.core.read_only_db import connect_read_only
from backend.leagues.mls import asa_source
from backend.leagues.mls.asa_reconciliation import ASA_TO_POSTGRES_TEAM, _match_games
from backend.leagues.mls.competition import (
    classify_asa_historical_fixtures,
    classify_competition_round,
)
from backend.platform.db.lambda_database import connect_lambda_writer

LEAGUE_ID = 253
BATCH_SIZE = 1000
WRITE_BATCH_SIZE = 500
ASA_SYNC_SEASONS = tuple(range(2018, 2027))


def _jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _first(row: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in row and row[name] is not None:
            return row[name]
    return None


def _as_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def _as_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _raw_values(source: str, entity: str, rows: list[dict[str, Any]],
                retrieved_at: datetime, id_field: str) -> list[tuple]:
    result = []
    for row in rows:
        source_id = row.get(id_field)
        if source_id is None:
            continue
        season = row.get("season")
        result.append((
            source, entity, str(source_id), int(season) if season is not None else 0,
            retrieved_at, Json(_jsonable(row)),
        ))
    return result


SOURCE_REQUIRED_COLUMNS = {
    "fixtures": {
        "fixture_id", "league_id", "season", "match_date",
        "home_team_id", "home_team_name", "away_team_id", "away_team_name",
        "venue_id", "venue_name", "venue_city", "status_short", "status_long",
    },
    "fixtures_history": {
        "fixture_id", "league_id", "season", "match_date", "status_short",
        "home_team_id", "home_team_name", "away_team_id", "away_team_name",
        "home_goals", "away_goals", "home_ht", "away_ht", "referee",
    },
    "standings": {"league_id", "season", "group_name", "team_id", "team_name", "rank"},
    "teams": {"team_id", "logo", "venue_id"},
    "match_stats": {"fixture_id", "team_id", "expected_goals"},
    "match_events": set(MATCH_EVENTS_COLUMNS) if "MATCH_EVENTS_COLUMNS" in globals() else {
        "fixture_id", "elapsed", "elapsed_extra", "team_id", "player_id",
        "player_name", "assist_id", "assist_name", "type", "detail", "comments",
    },
}
SOURCE_OPTIONAL_COLUMNS = {
    "fixtures": {"round"},
    "fixtures_history": {"round"},
    "match_stats": {
        "team_name", "created_at", "goals_prevented", "shots_on_goal",
        "shots_total", "blocked_shots", "shots_insidebox", "shots_outsidebox",
        "fouls", "corner_kicks", "offsides", "ball_possession", "yellow_cards",
        "red_cards", "goalkeeper_saves", "total_passes", "passes_accurate",
        "pass_percentage",
    },
}


def _source_columns(source_connection: Any, table: str, *,
                    required: set[str] | None = None,
                    check_if_present: set[str] | None = None,
                    require_all: bool = False) -> set[str]:
    """Read physical columns from pg_catalog and fail if required SELECT is missing.

    information_schema.columns hides columns the current role cannot read. That
    made a denied column look absent and silently replaced requested data with NULL.
    pg_attribute exposes the table shape; has_column_privilege checks the reader's
    actual column ACL independently.
    """
    required = set(required or ())
    check_if_present = set(check_if_present or ())
    with source_connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT attribute.attname,
                   has_column_privilege(
                       current_user, relation.oid, attribute.attnum, 'SELECT'
                   ) AS can_select
            FROM pg_catalog.pg_class AS relation
            JOIN pg_catalog.pg_namespace AS namespace
              ON namespace.oid = relation.relnamespace
            JOIN pg_catalog.pg_attribute AS attribute
              ON attribute.attrelid = relation.oid
            WHERE namespace.nspname = 'public'
              AND relation.relname = %s
              AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND attribute.attnum > 0
              AND NOT attribute.attisdropped
            ORDER BY attribute.attnum
            """,
            (table,),
        )
        rows = cursor.fetchall()
    if not rows:
        raise RuntimeError(f"Required source table public.{table} is missing or has no columns")
    columns = {row[0] for row in rows}
    missing = sorted(required - columns)
    if missing:
        raise RuntimeError(
            f"Required source columns missing from public.{table}: {', '.join(missing)}"
        )
    must_read = required | (check_if_present & columns)
    if require_all:
        must_read |= columns
    denied = sorted(
        name for name, can_select in rows
        if name in must_read and not can_select
    )
    if denied:
        raise PermissionError(
            f"cartelinho_reader lacks column SELECT on public.{table}: {', '.join(denied)}"
        )
    return columns


def _validate_source_read_contract(source_connection: Any) -> dict[str, list[str]]:
    """Fail fast on physical-column or ACL drift before any Lambda writes."""
    checked: dict[str, list[str]] = {}
    for table, required in SOURCE_REQUIRED_COLUMNS.items():
        columns = _source_columns(
            source_connection,
            table,
            required=required,
            check_if_present=SOURCE_OPTIONAL_COLUMNS.get(table, set()),
        )
        checked[table] = sorted(required | (SOURCE_OPTIONAL_COLUMNS.get(table, set()) & columns))
    checked["venues"] = sorted(
        _source_columns(source_connection, "venues", require_all=True)
    )
    return checked



def _assert_history_fixture_ids_match(source_connection: Any,
                                      target_connection: Any) -> dict[str, Any]:
    """Require exact fixture identity parity, not merely equal row counts."""
    with source_connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT fixture_id
            FROM public.fixtures_history
            WHERE league_id = %s AND status_short IN ('FT', 'AET', 'PEN')
            ORDER BY fixture_id
            """,
            (LEAGUE_ID,),
        )
        source_ids = [int(row[0]) for row in cursor.fetchall()]
    with target_connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT fixture_id
            FROM usa_mls.matches
            WHERE league_id = %s AND status_short IN ('FT', 'AET', 'PEN')
            ORDER BY fixture_id
            """,
            (LEAGUE_ID,),
        )
        target_ids = [int(row[0]) for row in cursor.fetchall()]

    source_counts, target_counts = Counter(source_ids), Counter(target_ids)
    source_only = sorted((source_counts - target_counts).elements())[:10]
    target_only = sorted((target_counts - source_counts).elements())[:10]
    source_duplicates = sorted(key for key, count in source_counts.items() if count > 1)[:10]
    target_duplicates = sorted(key for key, count in target_counts.items() if count > 1)[:10]
    report = {
        "source_match_count": len(source_ids),
        "lambda_match_count": len(target_ids),
        "source_unique_fixture_ids": len(source_counts),
        "lambda_unique_fixture_ids": len(target_counts),
        "source_only_fixture_ids_sample": source_only,
        "lambda_only_fixture_ids_sample": target_only,
        "source_duplicate_fixture_ids_sample": source_duplicates,
        "lambda_duplicate_fixture_ids_sample": target_duplicates,
        "identity_match": not (
            source_only or target_only or source_duplicates or target_duplicates
        ),
    }
    if not report["identity_match"]:
        raise RuntimeError(
            "MLS fixture identity mismatch: "
            f"source_rows={len(source_ids)}, lambda_rows={len(target_ids)}, "
            f"source_only_sample={source_only}, lambda_only_sample={target_only}, "
            f"source_duplicates_sample={source_duplicates}, "
            f"lambda_duplicates_sample={target_duplicates}"
        )
    return report

def _stream_rows(source_connection: Any, query: str, params: tuple,
                 cursor_name: str) -> Iterable[list[dict[str, Any]]]:
    # psycopg2 named cursors use DECLARE/FETCH; their description can be None.
    # Obtain the result metadata with a zero-row regular cursor, then stream the
    # actual rows through the server-side cursor to keep memory bounded.
    with source_connection.cursor() as metadata_cursor:
        metadata_cursor.execute(
            f"SELECT * FROM ({query}) AS lambda_stream_metadata LIMIT 0",
            params,
        )
        if metadata_cursor.description is None:
            raise RuntimeError(f"MLS source query returned no column metadata: {cursor_name}")
        columns = [item[0] for item in metadata_cursor.description]

    with source_connection.cursor(name=cursor_name) as cursor:
        cursor.itersize = BATCH_SIZE
        cursor.execute(query, params)
        while True:
            batch = cursor.fetchmany(BATCH_SIZE)
            if not batch:
                break
            yield [dict(zip(columns, row)) for row in batch]


def _write_batch(target_connection: Any, canonical_sql: str,
                 canonical_rows: list[tuple], raw_rows: list[tuple]) -> None:
    with target_connection.cursor() as cursor:
        if canonical_rows:
            execute_values(cursor, canonical_sql, canonical_rows, page_size=WRITE_BATCH_SIZE)
        if raw_rows:
            execute_values(
                cursor,
                """
                INSERT INTO common.raw_source_records
                    (source_name, entity_type, source_id, season, retrieved_at, payload)
                VALUES %s
                ON CONFLICT (source_name, entity_type, source_id, season)
                DO UPDATE SET retrieved_at = EXCLUDED.retrieved_at,
                              payload = EXCLUDED.payload
                """,
                raw_rows,
                page_size=WRITE_BATCH_SIZE,
            )
    target_connection.commit()


def _sync_source_table(source_connection: Any, target_connection: Any,
                       query: str, params: tuple, cursor_name: str,
                       entity: str, id_field: str, map_row: Callable[[dict[str, Any], datetime], tuple],
                       canonical_sql: str) -> int:
    retrieved_at = datetime.now(timezone.utc)
    total = 0
    for batch in _stream_rows(source_connection, query, params, cursor_name):
        canonical_rows = [map_row(row, retrieved_at) for row in batch]
        raw_rows = _raw_values("elefant", entity, batch, retrieved_at, id_field)
        _write_batch(target_connection, canonical_sql, canonical_rows, raw_rows)
        total += len(batch)
    return total


def _history_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (
        row["fixture_id"], row["league_id"], row.get("season"), row.get("match_date"),
        row.get("status_short") or "FT", row.get("home_team_id"), row.get("home_team_name"),
        row.get("away_team_id"), row.get("away_team_name"), row.get("home_goals"),
        row.get("away_goals"), row.get("home_ht"), row.get("away_ht"),
        row.get("referee"), row.get("venue_id"), row.get("venue_name"),
        row.get("venue_city"), row.get("round"),
        "unknown", "elefant", retrieved,
    )


def _schedule_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (
        row["fixture_id"], row["league_id"], row.get("season"), row.get("match_date"),
        row.get("home_team_id"), row.get("home_team_name"), row.get("away_team_id"),
        row.get("away_team_name"), row.get("venue_id"), row.get("venue_name"),
        row.get("venue_city"), row.get("status_short") or "NS",
        row.get("status_long"), row.get("round"),
        classify_competition_round(row.get("round")) if row.get("round") is not None and str(row.get("round")).strip() else "regular_season",
        "elefant", retrieved,
    )


def _standing_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (
        row["league_id"], row["season"], row["group_name"], row["team_id"],
        row["team_name"], row.get("rank"), retrieved,
    )


def _team_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (
        row["team_id"], row.get("team_name"), row.get("logo"), row.get("venue_id"),
        "elefant", retrieved,
    )


def _teams_query() -> str:
    """Collect every MLS team referenced by standings, history, or schedule."""
    return """
        SELECT DISTINCT ON (team_id)
               team_id, team_name, logo, venue_id
        FROM (
            SELECT s.team_id, s.team_name, t.logo, t.venue_id,
                   0 AS source_priority, s.season
            FROM public.standings AS s
            LEFT JOIN public.teams AS t ON t.team_id = s.team_id
            WHERE s.league_id = %s

            UNION ALL

            SELECT h.home_team_id, h.home_team_name, t.logo, t.venue_id,
                   1 AS source_priority, h.season
            FROM public.fixtures_history AS h
            LEFT JOIN public.teams AS t ON t.team_id = h.home_team_id
            WHERE h.league_id = %s

            UNION ALL

            SELECT h.away_team_id, h.away_team_name, t.logo, t.venue_id,
                   1 AS source_priority, h.season
            FROM public.fixtures_history AS h
            LEFT JOIN public.teams AS t ON t.team_id = h.away_team_id
            WHERE h.league_id = %s

            UNION ALL

            SELECT f.home_team_id, f.home_team_name, t.logo, t.venue_id,
                   2 AS source_priority, f.season
            FROM public.fixtures AS f
            LEFT JOIN public.teams AS t ON t.team_id = f.home_team_id
            WHERE f.league_id = %s

            UNION ALL

            SELECT f.away_team_id, f.away_team_name, t.logo, t.venue_id,
                   2 AS source_priority, f.season
            FROM public.fixtures AS f
            LEFT JOIN public.teams AS t ON t.team_id = f.away_team_id
            WHERE f.league_id = %s
        ) AS mls_teams
        WHERE team_id IS NOT NULL
        ORDER BY team_id, source_priority, season DESC NULLS LAST
    """


HISTORY_SQL = """
INSERT INTO usa_mls.matches
    (fixture_id, league_id, season, match_date, status_short, home_team_id,
     home_team_name, away_team_id, away_team_name, home_goals, away_goals,
     home_ht, away_ht, referee, venue_id, venue_name, venue_city,
     round, competition_phase, source_name, retrieved_at)
VALUES %s
ON CONFLICT (fixture_id) DO UPDATE SET
    league_id = EXCLUDED.league_id, season = EXCLUDED.season,
    match_date = EXCLUDED.match_date, status_short = EXCLUDED.status_short,
    home_team_id = EXCLUDED.home_team_id, home_team_name = EXCLUDED.home_team_name,
    away_team_id = EXCLUDED.away_team_id, away_team_name = EXCLUDED.away_team_name,
    home_goals = EXCLUDED.home_goals, away_goals = EXCLUDED.away_goals,
    home_ht = EXCLUDED.home_ht, away_ht = EXCLUDED.away_ht,
    referee = EXCLUDED.referee,
    venue_id = EXCLUDED.venue_id, venue_name = EXCLUDED.venue_name,
    venue_city = EXCLUDED.venue_city, round = EXCLUDED.round,
    source_name = EXCLUDED.source_name, retrieved_at = EXCLUDED.retrieved_at
"""

SCHEDULE_SQL = """
INSERT INTO usa_mls.schedule
    (fixture_id, league_id, season, match_date, home_team_id, home_team_name,
     away_team_id, away_team_name, venue_id, venue_name, venue_city, status_short, status_long,
     round, competition_phase, source_name, retrieved_at)
VALUES %s
ON CONFLICT (fixture_id) DO UPDATE SET
    league_id = EXCLUDED.league_id, season = EXCLUDED.season,
    match_date = EXCLUDED.match_date, home_team_id = EXCLUDED.home_team_id,
    home_team_name = EXCLUDED.home_team_name, away_team_id = EXCLUDED.away_team_id,
    away_team_name = EXCLUDED.away_team_name, venue_id = EXCLUDED.venue_id,
    venue_name = EXCLUDED.venue_name, venue_city = EXCLUDED.venue_city,
    status_short = EXCLUDED.status_short, status_long = EXCLUDED.status_long,
    round = EXCLUDED.round, competition_phase = EXCLUDED.competition_phase,
    source_name = EXCLUDED.source_name, retrieved_at = EXCLUDED.retrieved_at
"""

STANDINGS_SQL = """
INSERT INTO usa_mls.standings
    (league_id, season, group_name, team_id, team_name, rank, retrieved_at)
VALUES %s
ON CONFLICT (league_id, season, group_name, team_id) DO UPDATE SET
    team_name = EXCLUDED.team_name, rank = EXCLUDED.rank,
    retrieved_at = EXCLUDED.retrieved_at
"""

TEAMS_SQL = """
INSERT INTO usa_mls.teams (team_id, team_name, logo, venue_id, source_name, retrieved_at)
VALUES %s
ON CONFLICT (team_id) DO UPDATE SET
    team_name = EXCLUDED.team_name, logo = EXCLUDED.logo,
    venue_id = EXCLUDED.venue_id, source_name = EXCLUDED.source_name,
    retrieved_at = EXCLUDED.retrieved_at
"""

MATCH_STATS_XG_SQL = """
INSERT INTO usa_mls.match_stats_xg
    (fixture_id, season, home_team_id, away_team_id, home_xg, away_xg,
     reconciliation_status, source_name, retrieved_at, payload)
VALUES %s
ON CONFLICT (fixture_id) DO UPDATE SET
    season = EXCLUDED.season, home_team_id = EXCLUDED.home_team_id,
    away_team_id = EXCLUDED.away_team_id, home_xg = EXCLUDED.home_xg,
    away_xg = EXCLUDED.away_xg,
    reconciliation_status = EXCLUDED.reconciliation_status,
    source_name = EXCLUDED.source_name, retrieved_at = EXCLUDED.retrieved_at,
    payload = EXCLUDED.payload
"""


MATCH_EVENTS_COLUMNS = (
    "fixture_id", "elapsed", "elapsed_extra", "team_id", "player_id",
    "player_name", "assist_id", "assist_name", "type", "detail", "comments",
)

def _match_events_query() -> str:
    """Select MLS events only for completed fixtures, with a stable event key."""
    return """
        SELECT DISTINCT ON (fixture_id, source_event_key)
               fixture_id, source_event_key, season, elapsed, elapsed_extra,
               team_id, player_id, player_name, assist_id, assist_name,
               event_type, detail, comments
        FROM (
            SELECT e.fixture_id,
                   md5(jsonb_build_array(
                       e.fixture_id, e.elapsed, e.elapsed_extra, e.team_id,
                       e.player_id, e.player_name, e.assist_id, e.assist_name,
                       e.type, e.detail, e.comments
                   )::text) AS source_event_key,
                   h.season, e.elapsed, e.elapsed_extra, e.team_id, e.player_id,
                   e.player_name, e.assist_id, e.assist_name,
                   e.type AS event_type, e.detail, e.comments
            FROM public.match_events AS e
            JOIN public.fixtures_history AS h ON h.fixture_id = e.fixture_id
            WHERE h.league_id = %s AND h.status_short IN ('FT', 'AET', 'PEN')
        ) AS source_events
        ORDER BY fixture_id, source_event_key
    """


MATCH_EVENTS_SQL = """
INSERT INTO usa_mls.match_events
    (fixture_id, event_key, season, elapsed, elapsed_extra, team_id,
     player_id, player_name, assist_id, assist_name, event_type, detail,
     comments, source_name, retrieved_at, payload)
VALUES %s
ON CONFLICT (fixture_id, event_key) DO UPDATE SET
    season = EXCLUDED.season, elapsed = EXCLUDED.elapsed,
    elapsed_extra = EXCLUDED.elapsed_extra, team_id = EXCLUDED.team_id,
    player_id = EXCLUDED.player_id, player_name = EXCLUDED.player_name,
    assist_id = EXCLUDED.assist_id, assist_name = EXCLUDED.assist_name,
    event_type = EXCLUDED.event_type, detail = EXCLUDED.detail,
    comments = EXCLUDED.comments, source_name = EXCLUDED.source_name,
    retrieved_at = EXCLUDED.retrieved_at, payload = EXCLUDED.payload
"""


def _map_match_event_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    """Map one source event and preserve its complete source payload."""
    return (
        row["fixture_id"], row["source_event_key"], row.get("season"),
        row.get("elapsed"), row.get("elapsed_extra"), row.get("team_id"),
        row.get("player_id"), row.get("player_name"), row.get("assist_id"),
        row.get("assist_name"), row.get("event_type"), row.get("detail"),
        row.get("comments"), "elefant", retrieved, Json(_jsonable(row)),
    )


def _replace_match_event_fixture(
    target_connection: Any,
    fixture_id: int,
    rows: list[dict[str, Any]],
    retrieved_at: datetime,
) -> None:
    """Replace one fixture's complete event set in one Lambda transaction."""
    canonical_rows = [_map_match_event_row(row, retrieved_at) for row in rows]
    raw_rows = _raw_values("elefant", "match_events", rows, retrieved_at, "source_event_key")
    try:
        with target_connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM usa_mls.match_events WHERE fixture_id = %s",
                (fixture_id,),
            )
            cursor.execute(
                """
                DELETE FROM common.raw_source_records
                WHERE source_name = 'elefant'
                  AND entity_type = 'match_events'
                  AND payload->>'fixture_id' = %s
                """,
                (str(fixture_id),),
            )
            if canonical_rows:
                execute_values(cursor, MATCH_EVENTS_SQL, canonical_rows, page_size=WRITE_BATCH_SIZE)
            if raw_rows:
                execute_values(
                    cursor,
                    """
                    INSERT INTO common.raw_source_records
                        (source_name, entity_type, source_id, season, retrieved_at, payload)
                    VALUES %s
                    ON CONFLICT (source_name, entity_type, source_id, season)
                    DO UPDATE SET retrieved_at = EXCLUDED.retrieved_at,
                                  payload = EXCLUDED.payload
                    """,
                    raw_rows,
                    page_size=WRITE_BATCH_SIZE,
                )
        target_connection.commit()
    except Exception:
        target_connection.rollback()
        raise


def _sync_match_events(source_connection: Any, target_connection: Any) -> dict[str, Any]:
    columns = _source_columns(
        source_connection, "match_events", required=set(MATCH_EVENTS_COLUMNS)
    )

    retrieved_at = datetime.now(timezone.utc)
    total = 0
    pending_fixture: int | None = None
    pending_rows: list[dict[str, Any]] = []
    pending_event_keys: set[str] = set()

    def flush_fixture() -> None:
        nonlocal total, pending_rows, pending_event_keys
        if pending_fixture is None or not pending_rows:
            return
        _replace_match_event_fixture(
            target_connection, pending_fixture, pending_rows, retrieved_at
        )
        total += len(pending_rows)
        pending_rows = []
        pending_event_keys = set()

    for batch in _stream_rows(
        source_connection, _match_events_query(), (LEAGUE_ID,), "lambda_match_events"
    ):
        for row in batch:
            fixture_id = int(row["fixture_id"])
            if pending_fixture is not None and fixture_id != pending_fixture:
                flush_fixture()
            pending_fixture = fixture_id
            event_key = str(row["source_event_key"])
            if event_key not in pending_event_keys:
                pending_event_keys.add(event_key)
                pending_rows.append(row)
    flush_fixture()
    return {"status": "available", "source_rows": total}


VENUES_SQL = """
INSERT INTO usa_mls.venues
    (venue_id, name, city, country, latitude, longitude, altitude_m,
     source_name, retrieved_at, payload)
VALUES %s
ON CONFLICT (venue_id) DO UPDATE SET
    name = EXCLUDED.name, city = EXCLUDED.city, country = EXCLUDED.country,
    latitude = EXCLUDED.latitude, longitude = EXCLUDED.longitude,
    altitude_m = EXCLUDED.altitude_m, source_name = EXCLUDED.source_name,
    retrieved_at = EXCLUDED.retrieved_at, payload = EXCLUDED.payload
"""


def _map_match_stats_group(group: list[dict[str, Any]], retrieved_at: datetime):
    if not group:
        return None, [], "unmatched"
    fixture_id = _as_int(group[0].get("fixture_id"))
    if fixture_id is None:
        return None, [], "unmatched"
    home_id = _as_int(group[0].get("home_team_id"))
    away_id = _as_int(group[0].get("away_team_id"))
    home_xg = away_xg = None
    raw_group = []
    payload = []
    for item in group:
        team_id = _as_int(item.get("team_id"))
        source_id = f"{item.get('fixture_id')}:{item.get('team_id')}"
        raw_item = {
            "source_id": source_id,
            "season": item.get("season"),
            "fixture_id": item.get("fixture_id"),
            "team_id": item.get("team_id"),
            **item,
            "source_id": source_id,
        }
        raw_group.append(raw_item)
        payload.append(_jsonable(raw_item))
        if team_id == home_id:
            home_xg = item.get("expected_goals")
        elif team_id == away_id:
            away_xg = item.get("expected_goals")
    status = "matched" if home_xg is not None and away_xg is not None else (
        "partial" if home_xg is not None or away_xg is not None else "unmatched"
    )
    canonical = (
        fixture_id, group[0].get("season"), home_id, away_id,
        home_xg, away_xg, status, "match_stats", retrieved_at, Json(payload),
    )
    raw_values = _raw_values("elefant", "match_stats", raw_group, retrieved_at, "source_id")
    return canonical, raw_values, status


def _map_venue_row(row: dict[str, Any], id_column: str, retrieved_at: datetime):
    raw_id = row.get(id_column)
    raw_item = dict(row, source_id=raw_id, season=0)
    raw_values = _raw_values("elefant", "venues", [raw_item], retrieved_at, "source_id")
    venue_id = _as_int(raw_id)
    if venue_id is None:
        return None, raw_values
    latitude_key = next((key for key in ("latitude", "lat") if row.get(key) is not None), None)
    longitude_key = next((key for key in ("longitude", "lon", "lng") if row.get(key) is not None), None)
    altitude_key = next((key for key in ("altitude_m", "altitude", "elevation_m", "elevation") if row.get(key) is not None), None)
    canonical = (
        venue_id,
        _first(row, "venue_name", "name"),
        _first(row, "venue_city", "city"),
        _first(row, "country", "country_name"),
        _as_decimal(row.get(latitude_key)) if latitude_key else None,
        _as_decimal(row.get(longitude_key)) if longitude_key else None,
        _as_decimal(row.get(altitude_key)) if altitude_key else None,
        "elefant", retrieved_at, Json(_jsonable(row)),
    )
    return canonical, raw_values


def _match_stats_coverage(matched: int, partial: int, fixture_rows: int) -> dict[str, Any]:
    unmatched = max(fixture_rows - matched - partial, 0)
    return {
        "unmatched_fixture_rows": unmatched,
        "matched_coverage_pct": round(100 * matched / fixture_rows, 2) if fixture_rows else 0.0,
        "coverage_denominator": "fixture groups present in public.match_stats, not all MLS history matches",
    }


def _match_stats_query(columns: set[str]) -> str:
    """Build the historical stats query from the authoritative completed-match history."""
    optional_team_name = "ms.team_name" if "team_name" in columns else "NULL::text"
    optional_created = "ms.created_at" if "created_at" in columns else "NULL::timestamptz"
    optional_prevented = "ms.goals_prevented" if "goals_prevented" in columns else "NULL::numeric"
    stat_fields = (
        "shots_on_goal", "shots_total", "blocked_shots", "shots_insidebox",
        "shots_outsidebox", "fouls", "corner_kicks", "offsides",
        "ball_possession", "yellow_cards", "red_cards", "goalkeeper_saves",
        "total_passes", "passes_accurate", "pass_percentage",
    )
    optional_stats = ", ".join(
        f"ms.{field}" if field in columns else f"NULL AS {field}"
        for field in stat_fields
    )
    order_created = "ms.created_at NULLS FIRST" if "created_at" in columns else "ms.fixture_id"
    return f"""
        SELECT ms.fixture_id, ms.team_id, {optional_team_name} AS team_name,
               ms.expected_goals, {optional_created} AS created_at,
               {optional_prevented} AS goals_prevented, {optional_stats},
               h.season, h.home_team_id, h.away_team_id
        FROM public.match_stats ms
        JOIN public.fixtures_history h ON h.fixture_id = ms.fixture_id
        WHERE h.league_id = %s AND h.status_short IN ('FT', 'AET', 'PEN')
        ORDER BY ms.fixture_id, ms.team_id, {order_created}
    """


def _sync_match_stats(source_connection: Any, target_connection: Any) -> dict[str, Any]:
    columns = _source_columns(source_connection, "match_stats")
    required = {"fixture_id", "team_id", "expected_goals"}
    missing = sorted(required - columns)
    if missing:
        return {"status": "unavailable", "reason": "missing_columns", "missing_columns": missing}
    query = _match_stats_query(columns)
    retrieved_at = datetime.now(timezone.utc)
    source_rows = fixture_rows = matched = partial = unmatched = 0
    canonical_batch: list[tuple] = []
    raw_batch: list[tuple] = []
    pending_id: Any = None
    pending: list[dict[str, Any]] = []

    def flush_group(group: list[dict[str, Any]]) -> None:
        nonlocal fixture_rows, matched, partial, unmatched, source_rows
        canonical, raw_values, status = _map_match_stats_group(group, retrieved_at)
        if canonical is None:
            return
        canonical_batch.append(canonical)
        raw_batch.extend(raw_values)
        fixture_rows += 1
        source_rows += len(group)
        if status == "matched":
            matched += 1
        elif status == "partial":
            partial += 1
        else:
            unmatched += 1
        if len(canonical_batch) >= WRITE_BATCH_SIZE:
            _write_batch(target_connection, MATCH_STATS_XG_SQL, canonical_batch, raw_batch)
            canonical_batch.clear()
            raw_batch.clear()

    for batch in _stream_rows(source_connection, query, (LEAGUE_ID,), "lambda_match_stats"):
        for row in batch:
            fixture_id = row.get("fixture_id")
            if pending and fixture_id != pending_id:
                flush_group(pending)
                pending = []
            pending_id = fixture_id
            pending.append(row)
    if pending:
        flush_group(pending)
    if canonical_batch or raw_batch:
        _write_batch(target_connection, MATCH_STATS_XG_SQL, canonical_batch, raw_batch)

    return {
        "status": "available" if matched and matched == fixture_rows else (
            "partial" if fixture_rows else "unavailable"
        ),
        "source_rows": source_rows,
        "fixture_rows": fixture_rows,
        "matched_fixture_rows": matched,
        "partial_fixture_rows": partial,
        **_match_stats_coverage(matched, partial, fixture_rows),
        "source_columns": sorted(columns),
        "xg_mapping": "match_stats.expected_goals by fixture_id + team_id against fixtures home/away team_id",
    }


def _venue_source_id_column(source_connection: Any, columns: set[str]) -> str | None:
    with source_connection.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT referenced.attname
            FROM pg_constraint constraint_row
            JOIN unnest(constraint_row.conkey) WITH ORDINALITY AS source_key(attnum, ord)
              ON TRUE
            JOIN unnest(constraint_row.confkey) WITH ORDINALITY AS target_key(attnum, ord)
              ON target_key.ord = source_key.ord
            JOIN pg_attribute source_column
              ON source_column.attrelid = constraint_row.conrelid
             AND source_column.attnum = source_key.attnum
            JOIN pg_attribute referenced
              ON referenced.attrelid = constraint_row.confrelid
             AND referenced.attnum = target_key.attnum
            WHERE constraint_row.contype = 'f'
              AND constraint_row.confrelid = 'public.venues'::regclass
              AND constraint_row.conrelid IN (
                  'public.fixtures'::regclass, 'public.teams'::regclass
              )
              AND source_column.attname = 'venue_id'
        """)
        references = {row[0] for row in cursor.fetchall()}
    if len(references) == 1:
        return next(iter(references))
    if len(references) > 1:
        return None
    if "venue_id" in columns and "id" not in columns:
        return "venue_id"
    if "id" in columns and "venue_id" not in columns:
        return "id"
    return None


def _sync_venues(source_connection: Any, target_connection: Any) -> dict[str, Any]:
    columns = _source_columns(source_connection, "venues")
    id_column = _venue_source_id_column(source_connection, columns)
    if id_column is None:
        return {"status": "unavailable", "reason": "venue_id_reference_not_unambiguous",
                "source_columns": sorted(columns)}
    retrieved_at = datetime.now(timezone.utc)
    source_rows = venue_rows = coordinate_rows = altitude_rows = 0
    canonical_batch: list[tuple] = []
    raw_batch: list[tuple] = []
    mapping = {
        "id": id_column,
        "name": next((key for key in ("venue_name", "name") if key in columns), None),
        "city": next((key for key in ("venue_city", "city") if key in columns), None),
        "country": next((key for key in ("country", "country_name") if key in columns), None),
        "latitude": next((key for key in ("latitude", "lat") if key in columns), None),
        "longitude": next((key for key in ("longitude", "lon", "lng") if key in columns), None),
        "altitude_m": next((key for key in ("altitude_m", "altitude", "elevation_m", "elevation") if key in columns), None),
    }
    query = f"SELECT * FROM public.venues ORDER BY {id_column}"
    for batch in _stream_rows(source_connection, query, (), "lambda_venues"):
        for row in batch:
            canonical, raw_values = _map_venue_row(row, id_column, retrieved_at)
            raw_batch.extend(raw_values)
            source_rows += 1
            if canonical is not None:
                canonical_batch.append(canonical)
                venue_rows += 1
                if canonical[4] is not None and canonical[5] is not None:
                    coordinate_rows += 1
                if canonical[6] is not None:
                    altitude_rows += 1
            if len(canonical_batch) >= WRITE_BATCH_SIZE or len(raw_batch) >= WRITE_BATCH_SIZE:
                _write_batch(target_connection, VENUES_SQL, canonical_batch, raw_batch)
                canonical_batch.clear()
                raw_batch.clear()
    if canonical_batch or raw_batch:
        _write_batch(target_connection, VENUES_SQL, canonical_batch, raw_batch)
    return {
        "status": "available" if venue_rows else "unavailable",
        "source_rows": source_rows,
        "venue_rows": venue_rows,
        "coordinate_rows": coordinate_rows,
        "altitude_rows": altitude_rows,
        "source_columns": sorted(columns),
        "column_mapping": mapping,
    }




def _asa_xg_rows(
    xgoals: list[dict[str, Any]],
    reconciliation: dict[str, Any],
    season: int,
    retrieved_at: datetime,
) -> list[tuple]:
    """Attach ASA xG only to a unique final fixture with an exact score match."""
    matched = {
        str(item["asa_game_id"]): item
        for item in reconciliation.get("matched", [])
        if item.get("result_check") == "score_match"
    }
    rejected = {
        str(item["asa_game_id"])
        for item in reconciliation.get("matched", [])
        if item.get("result_check") == "final_score_mismatch"
    }
    ambiguous = {
        str(item["asa_game_id"])
        for item in reconciliation.get("ambiguous", [])
        if item.get("asa_game_id") is not None
    }
    rows = []
    for item in xgoals:
        game_id = item.get("game_id") or item.get("id")
        if game_id is None:
            continue
        key = str(game_id)
        match = matched.get(key)
        status = "matched" if match else (
            "ambiguous" if key in ambiguous else "rejected" if key in rejected else "unmatched"
        )
        rows.append((
            key,
            int(match["fixture_id"]) if match else None,
            season,
            item.get("home_team_xgoals"),
            item.get("away_team_xgoals"),
            "ASA",
            retrieved_at,
            status,
            Json(_jsonable(item)),
        ))
    return rows

def _sync_asa(target_connection: Any) -> dict[str, Any]:
    """Sync ASA games and game xG for 2018–2026, then atomically classify history."""
    retrieved_at = datetime.now(timezone.utc)
    games_written = xg_written = teams_written = 0
    reconciled_matches = rejected_matches = ambiguous_matches = 0
    errors: list[dict[str, Any]] = []
    reconciliation_by_season: list[dict[str, int]] = []
    classification_by_season: list[dict[str, Any]] = []
    classification_updates: list[tuple[int, str]] = []
    try:
        teams = [
            dict(item, team_id=item.get("team_id") or item.get("id"), season=0)
            for item in asa_source.get_teams()["items"]
        ]
        if not teams:
            raise RuntimeError("ASA teams endpoint returned no team records")
        raw_teams = _raw_values("ASA", "teams", teams, retrieved_at, "team_id")
        if not raw_teams:
            raise RuntimeError("ASA teams payload contains no usable team IDs")
        with target_connection.cursor() as cursor:
            execute_values(
                cursor,
                """
                INSERT INTO common.raw_source_records
                    (source_name, entity_type, source_id, season, retrieved_at, payload)
                VALUES %s
                ON CONFLICT (source_name, entity_type, source_id, season)
                DO UPDATE SET retrieved_at = EXCLUDED.retrieved_at,
                              payload = EXCLUDED.payload
                """,
                raw_teams,
                page_size=WRITE_BATCH_SIZE,
            )
        target_connection.commit()
        teams_written = len(raw_teams)
    except Exception as exc:
        target_connection.rollback()
        errors.append({"season": 0, "error_type": type(exc).__name__, "message": str(exc)[:300]})
        teams = []

    team_names = {
        str(item.get("team_id")): str(item.get("team_name"))
        for item in teams
        if item.get("team_id") is not None and item.get("team_name")
    }

    for season in ASA_SYNC_SEASONS:
        try:
            games = [
                dict(item, season=season, game_id=item.get("game_id") or item.get("id"))
                for item in asa_source.get_games(season)["items"]
            ]
            xgoals = [
                dict(item, season=season, game_id=item.get("game_id") or item.get("id"))
                for item in asa_source.get_game_xgoals(season)["items"]
            ]
            if not games:
                raise RuntimeError(f"ASA games endpoint returned no records for {season}")
            if not xgoals:
                raise RuntimeError(f"ASA game_xgoals endpoint returned no records for {season}")
            raw_games = _raw_values("ASA", "games", games, retrieved_at, "game_id")
            raw_xg = _raw_values("ASA", "game_xgoals", xgoals, retrieved_at, "game_id")

            with target_connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT fixture_id, match_date, home_team_name, away_team_name,
                           status_short, home_goals, away_goals
                    FROM usa_mls.matches
                    WHERE league_id = %s AND season = %s
                      AND status_short IN ('FT', 'AET', 'PEN')
                    ORDER BY match_date, fixture_id
                    """,
                    (LEAGUE_ID, season),
                )
                match_rows = cursor.fetchall()

            reconciliation = _match_games(games, team_names, match_rows, 15)
            classification, season_updates = classify_asa_historical_fixtures(
                games, team_names, match_rows, reconciliation["matched"],
                ASA_TO_POSTGRES_TEAM,
            )
            classification["season"] = season
            classification_by_season.append(classification)
            if classification["control_ok"]:
                classification_updates.extend(season_updates)

            xg_rows = _asa_xg_rows(xgoals, reconciliation, season, retrieved_at)
            season_reconciliation = {
                "season": season,
                "matched": sum(row[7] == "matched" for row in xg_rows),
                "rejected": sum(row[7] == "rejected" for row in xg_rows),
                "ambiguous": sum(row[7] == "ambiguous" for row in xg_rows),
                "unmatched": sum(row[7] == "unmatched" for row in xg_rows),
            }
            reconciliation_by_season.append(season_reconciliation)
            reconciled_matches += season_reconciliation["matched"]
            rejected_matches += season_reconciliation["rejected"]
            ambiguous_matches += season_reconciliation["ambiguous"]

            with target_connection.cursor() as cursor:
                if raw_games or raw_xg:
                    execute_values(
                        cursor,
                        """
                        INSERT INTO common.raw_source_records
                            (source_name, entity_type, source_id, season, retrieved_at, payload)
                        VALUES %s
                        ON CONFLICT (source_name, entity_type, source_id, season)
                        DO UPDATE SET retrieved_at = EXCLUDED.retrieved_at,
                                      payload = EXCLUDED.payload
                        """,
                        raw_games + raw_xg,
                        page_size=WRITE_BATCH_SIZE,
                    )
                if xg_rows:
                    execute_values(
                        cursor,
                        """
                        INSERT INTO usa_mls.match_xg
                            (asa_game_id, fixture_id, season, home_xg, away_xg,
                             source_name, retrieved_at, reconciliation_status, payload)
                        VALUES %s
                        ON CONFLICT (asa_game_id) DO UPDATE SET
                            fixture_id = EXCLUDED.fixture_id,
                            season = EXCLUDED.season,
                            home_xg = EXCLUDED.home_xg,
                            away_xg = EXCLUDED.away_xg,
                            source_name = EXCLUDED.source_name,
                            reconciliation_status = EXCLUDED.reconciliation_status,
                            retrieved_at = EXCLUDED.retrieved_at,
                            payload = EXCLUDED.payload
                        """,
                        xg_rows,
                        page_size=WRITE_BATCH_SIZE,
                    )
            target_connection.commit()
            games_written += len(raw_games)
            xg_written += len(raw_xg)
        except Exception as exc:
            target_connection.rollback()
            errors.append({"season": season, "error_type": type(exc).__name__, "message": str(exc)[:300]})

    failed_controls = [item for item in classification_by_season if not item["control_ok"]]
    if errors or failed_controls or len(classification_by_season) != len(ASA_SYNC_SEASONS):
        target_connection.rollback()
        reasons = []
        if errors:
            reasons.append("ASA sync errors: " + ", ".join(
                f"{item['season']}:{item['error_type']}" for item in errors
            ))
        if failed_controls:
            reasons.append("regular-season count outside 2%: " + ", ".join(
                f"{item['season']} classified={item['regular']} ASA={item['asa_regular']} delta={item['regular_count_delta_pct']}%"
                for item in failed_controls
            ))
        if len(classification_by_season) != len(ASA_SYNC_SEASONS):
            reasons.append("one or more ASA seasons were not classified")
        raise RuntimeError(
            "ASA historical classification failed; existing competition_phase values were preserved. "
            + "; ".join(reasons)
        )

    if not classification_updates:
        raise RuntimeError("ASA classification produced no fixture updates; existing values were preserved")
    try:
        with target_connection.cursor() as cursor:
            execute_values(
                cursor,
                """
                UPDATE usa_mls.matches AS target
                SET competition_phase = classified_rows.phase
                FROM (VALUES %s) AS classified_rows(fixture_id, phase)
                WHERE target.fixture_id = classified_rows.fixture_id
                """,
                classification_updates,
                page_size=WRITE_BATCH_SIZE,
            )
        target_connection.commit()
    except Exception:
        target_connection.rollback()
        raise

    return {
        "status": "available",
        "teams_raw_rows": teams_written,
        "games_raw_rows": games_written,
        "game_xg_rows": xg_written,
        "asa_seasons_synced": list(ASA_SYNC_SEASONS),
        "reconciliation": {
            "matched": reconciled_matches,
            "rejected": rejected_matches,
            "ambiguous": ambiguous_matches,
            "by_season": reconciliation_by_season,
        },
        "classification": {
            "status": "validated",
            "source": "ASA.games.knockout_game",
            "fallback": "unmatched fixture is regular only before or at the last ASA regular-season kickoff and when both teams appear in ASA regular-season games",
            "control_tolerance_pct": 2.0,
            "by_season": classification_by_season,
        },
        "errors": errors,
        "license": asa_source.SOURCE_LICENSE,
        "attribution": asa_source.SOURCE_ATTRIBUTION,
    }

def _season_coverage_report(target_connection: Any) -> dict[str, Any]:
    """Report regular-season coverage; unavailable sources stay explicitly unavailable."""
    with target_connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT m.season,
                   COUNT(DISTINCT m.fixture_id)::int AS all_mls_matches,
                   COUNT(DISTINCT m.fixture_id) FILTER
                       (WHERE m.competition_phase = 'regular_season')::int AS regular_season_matches,
                   COUNT(DISTINCT m.fixture_id) FILTER
                       (WHERE m.competition_phase = 'playoff')::int AS playoff_matches,
                   COUNT(DISTINCT m.fixture_id) FILTER
                       (WHERE m.competition_phase = 'cup')::int AS cup_matches,
                   COUNT(DISTINCT m.fixture_id) FILTER
                       (WHERE m.competition_phase = 'unknown')::int AS excluded_matches,
                   COUNT(DISTINCT m.fixture_id) FILTER
                       (WHERE m.competition_phase = 'regular_season'
                         AND aloha.reconciliation_status = 'matched'
                         AND aloha.home_xg IS NOT NULL AND aloha.away_xg IS NOT NULL)::int
                       AS aloha_xg_matches,
                   COUNT(DISTINCT m.fixture_id) FILTER
                       (WHERE m.competition_phase = 'regular_season'
                         AND asa.fixture_id IS NOT NULL)::int AS asa_xg_matches
            FROM usa_mls.matches AS m
            LEFT JOIN usa_mls.match_stats_xg AS aloha
                   ON aloha.fixture_id = m.fixture_id
            LEFT JOIN LATERAL (
                SELECT matched.fixture_id
                FROM usa_mls.match_xg AS matched
                WHERE matched.fixture_id = m.fixture_id
                  AND matched.reconciliation_status = 'matched'
                  AND matched.home_xg IS NOT NULL
                  AND matched.away_xg IS NOT NULL
                ORDER BY matched.retrieved_at DESC, matched.asa_game_id
                LIMIT 1
            ) AS asa ON TRUE
            WHERE m.league_id = %s
            GROUP BY m.season
            ORDER BY m.season
            """,
            (LEAGUE_ID,),
        )
        rows = cursor.fetchall()
    seasons = []
    excluded_total = 0
    regular_total = 0
    for row in rows:
        season, all_matches, regular, playoff, cup, unknown, aloha, asa = row
        regular = int(regular or 0)
        unknown = int(unknown or 0)
        excluded_total += unknown
        regular_total += regular
        seasons.append({
            "season": int(season) if season is not None else None,
            "all_mls_matches": int(all_matches or 0),
            "matches": regular,
            "competition_classification": {
                "regular_season": regular,
                "playoff": int(playoff or 0),
                "cup": int(cup or 0),
                "unknown": unknown,
            },
            "xg_aloha": {
                "matches": int(aloha or 0),
                "coverage_pct": round(100.0 * int(aloha or 0) / regular, 2) if regular else None,
            },
            "xg_asa": {
                "matches": int(asa or 0),
                "coverage_pct": round(100.0 * int(asa or 0) / regular, 2) if regular else None,
            },
            "absences": {
                "status": "not_collected", "matches": None, "coverage_pct": None,
            },
            "odds": {
                "status": "not_collected", "matches": None, "coverage_pct": None,
            },
        })
    return {
        "status": "available" if regular_total else "unavailable",
        "source_field": "ASA.games.knockout_game",
        "classification_method": "matched_ASA_knockout_game_with_constrained_unmatched_fixture_fallback",
        "regular_season_matches": regular_total,
        "excluded_matches": excluded_total,
        "by_season": seasons,
        "absences_status": "not_collected",
        "odds_status": "not_collected",
    }


def _record_sync_status(target_connection: Any, status: str,
                        result: dict[str, Any], error: str | None = None) -> None:
    with target_connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO common.job_status
                (job_name, last_started_at, last_success_at, last_finished_at,
                 status, result, error_message, updated_at)
            VALUES ('mls_sync', clock_timestamp(),
                    CASE WHEN %s = 'success' THEN clock_timestamp() ELSE NULL END,
                    clock_timestamp(), %s, %s::jsonb, %s, clock_timestamp())
            ON CONFLICT (job_name) DO UPDATE SET
                last_started_at = clock_timestamp(),
                last_success_at = CASE WHEN EXCLUDED.status = 'success'
                                       THEN clock_timestamp()
                                       ELSE common.job_status.last_success_at END,
                last_finished_at = clock_timestamp(),
                status = EXCLUDED.status,
                result = EXCLUDED.result,
                error_message = EXCLUDED.error_message,
                updated_at = clock_timestamp()
            """,
            (status, status, json.dumps(result, ensure_ascii=False, default=str), error),
        )


def sync_mls() -> dict[str, Any]:
    source_connection = connect_read_only()
    target_connection = connect_lambda_writer()
    sync_id = None
    rows_written = 0
    try:
        with source_connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise RuntimeError("Elefant source connection is not read-only")
        source_access = _validate_source_read_contract(source_connection)
        history_round_columns = source_access["fixtures_history"]
        fixture_round_columns = source_access["fixtures"]
        if "round" in history_round_columns and "round" in fixture_round_columns:
            history_round_expression = "COALESCE(h.round, f.round)"
        elif "round" in history_round_columns:
            history_round_expression = "h.round"
        elif "round" in fixture_round_columns:
            history_round_expression = "f.round"
        else:
            history_round_expression = "NULL::text"
        schedule_round_expression = "f.round" if "round" in fixture_round_columns else "NULL::text"
        with target_connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO common.sync_journal (source_name, status, details)
                VALUES ('elefant+ASA', 'running', %s::jsonb)
                RETURNING sync_id
                """,
                (json.dumps({"league_id": LEAGUE_ID}),),
            )
            sync_id = int(cursor.fetchone()[0])
        target_connection.commit()

        rows_written += _sync_source_table(
            source_connection, target_connection,
            f"""
            SELECT h.fixture_id, h.league_id, h.season, h.match_date, h.status_short,
                   h.home_team_id, h.home_team_name, h.away_team_id, h.away_team_name,
                   h.home_goals, h.away_goals, h.home_ht, h.away_ht, h.referee,
                   f.venue_id, f.venue_name, f.venue_city, {history_round_expression} AS round
            FROM public.fixtures_history h
            LEFT JOIN public.fixtures f
              ON f.fixture_id = h.fixture_id AND f.league_id = h.league_id
            WHERE h.league_id = %s AND h.status_short IN ('FT', 'AET', 'PEN')
            ORDER BY h.fixture_id
            """,
            (LEAGUE_ID,), "lambda_history", "fixtures_history", "fixture_id",
            _history_row, HISTORY_SQL,
        )
        rows_written += _sync_source_table(
            source_connection, target_connection,
            f"""
            SELECT f.fixture_id, f.league_id, f.season, f.match_date, f.home_team_id,
                   f.home_team_name, f.away_team_id, f.away_team_name,
                   f.venue_id, f.venue_name, f.venue_city, f.status_short, f.status_long,
                   {schedule_round_expression} AS round
            FROM public.fixtures AS f
            WHERE f.league_id = %s
            ORDER BY f.fixture_id
            """,
            (LEAGUE_ID,), "lambda_schedule", "fixtures", "fixture_id",
            _schedule_row, SCHEDULE_SQL,
        )
        rows_written += _sync_source_table(
            source_connection, target_connection,
            """
            SELECT DISTINCT ON (season, group_name, team_id)
                   league_id, season, group_name, team_id, team_name, rank
            FROM public.standings
            WHERE league_id = %s
            ORDER BY season, group_name, team_id, rank ASC
            """,
            (LEAGUE_ID,), "lambda_standings", "standings", "team_id",
            _standing_row, STANDINGS_SQL,
        )
        rows_written += _sync_source_table(
            source_connection, target_connection,
            _teams_query(),
            (LEAGUE_ID,) * 5, "lambda_teams", "teams", "team_id",
            _team_row, TEAMS_SQL,
        )

        match_stats_report = _sync_match_stats(source_connection, target_connection)
        venues_report = _sync_venues(source_connection, target_connection)
        match_events_report = _sync_match_events(source_connection, target_connection)
        rows_written += match_stats_report.get("source_rows", 0)
        rows_written += venues_report.get("source_rows", 0)
        rows_written += match_events_report.get("source_rows", 0)

        history_integrity = _assert_history_fixture_ids_match(
            source_connection, target_connection
        )
        source_match_count = history_integrity["source_match_count"]
        target_match_count = history_integrity["lambda_match_count"]

        asa_report = _sync_asa(target_connection)
        competition_coverage = _season_coverage_report(target_connection)
        classification_by_season = {
            int(item["season"]): item
            for item in asa_report["classification"]["by_season"]
        }
        for season_report in competition_coverage["by_season"]:
            classification = classification_by_season.get(int(season_report["season"]))
            if classification:
                season_report["classification"] = classification
                season_report["regular"] = classification["regular"]
                season_report["playoff"] = classification["playoff"]
                season_report["excluded"] = classification["excluded"]
                season_report["unmatched"] = classification["unmatched"]
        rows_written += (
            asa_report.get("teams_raw_rows", 0)
            + asa_report.get("games_raw_rows", 0)
            + asa_report.get("game_xg_rows", 0)
        )
        source_reports = (match_stats_report, venues_report, match_events_report, asa_report)
        status = "completed" if (
            all(item["status"] == "available" for item in source_reports)
            and competition_coverage["status"] == "available"
        ) else "partial"
        with target_connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE common.sync_journal
                SET status = %s, finished_at = clock_timestamp(),
                    rows_read = %s, rows_written = %s,
                    details = %s::jsonb
                WHERE sync_id = %s
                """,
                (
                    status, rows_written, rows_written,
                    json.dumps({
                        "league_id": LEAGUE_ID,
                        "source_match_count": source_match_count,
                        "lambda_match_count": target_match_count,
                        "history_integrity": history_integrity,
                        "source_read_contract": source_access,
                        "match_stats": match_stats_report,
                        "venues": venues_report,
                        "match_events": match_events_report,
                        "asa": asa_report,
                        "competition_coverage": competition_coverage,
                    }),
                    sync_id,
                ),
            )
        sync_report = {
            "sync_id": sync_id,
            "status": status,
            "source_matches": source_match_count,
            "lambda_matches": target_match_count,
            "history_integrity": history_integrity,
            "source_read_contract": source_access,
            "rows_written": rows_written,
            "match_stats": match_stats_report,
            "venues": venues_report,
            "match_events": match_events_report,
            "asa": asa_report,
            "competition_coverage": competition_coverage,
            "source_database_access": "SELECT_ONLY",
            "target_database_access": "lambda_sync",
        }
        _record_sync_status(target_connection, "success", sync_report)
        target_connection.commit()
        return sync_report
    except Exception as exc:
        target_connection.rollback()
        if sync_id is not None:
            try:
                with target_connection.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE common.sync_journal
                        SET status = 'failed', finished_at = clock_timestamp(),
                            rows_written = %s, error_type = %s, error_message = %s
                        WHERE sync_id = %s
                        """,
                        (rows_written, type(exc).__name__, str(exc)[:1000], sync_id),
                    )
                target_connection.commit()
                _record_sync_status(
                    target_connection, "failed", {"sync_id": sync_id, "rows_written": rows_written},
                    f"{type(exc).__name__}: {exc}"[:1000],
                )
                target_connection.commit()
            except Exception:
                target_connection.rollback()
        raise
    finally:
        if not source_connection.closed:
            source_connection.rollback()
            source_connection.close()
        if not target_connection.closed:
            target_connection.close()


def main() -> int:
    report = sync_mls()
    print(json.dumps(report, ensure_ascii=False))
    # A partial source-coverage report is a successful sync execution.
    # Data quality remains visible in the JSON report and sync_journal;
    # operational failures still raise and produce a non-zero service exit.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
