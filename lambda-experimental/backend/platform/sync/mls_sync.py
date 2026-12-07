"""Idempotent MLS source-to-Lambda database synchronizer.

Source access is SELECT-only. All writes are confined to the isolated Lambda DB.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Iterable

from psycopg2.extras import Json, execute_values

from backend.core.read_only_db import connect_read_only
from backend.leagues.mls import asa_source
from backend.platform.db.lambda_database import connect_lambda_writer

LEAGUE_ID = 253
BATCH_SIZE = 1000
ASA_EVALUATION_SEASONS = (2024, 2025, 2026)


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


def _stream_rows(source_connection: Any, query: str, params: tuple,
                 cursor_name: str) -> Iterable[list[dict[str, Any]]]:
    with source_connection.cursor(name=cursor_name) as cursor:
        cursor.itersize = BATCH_SIZE
        cursor.execute(query, params)
        columns = [item[0] for item in cursor.description]
        while True:
            batch = cursor.fetchmany(BATCH_SIZE)
            if not batch:
                break
            yield [dict(zip(columns, row)) for row in batch]


def _write_batch(target_connection: Any, canonical_sql: str,
                 canonical_rows: list[tuple], raw_rows: list[tuple]) -> None:
    with target_connection.cursor() as cursor:
        if canonical_rows:
            execute_values(cursor, canonical_sql, canonical_rows, page_size=500)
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
                page_size=500,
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
        row.get("away_goals"), "elefant", retrieved,
    )


def _schedule_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (
        row["fixture_id"], row["league_id"], row.get("season"), row.get("match_date"),
        row.get("home_team_id"), row.get("home_team_name"), row.get("away_team_id"),
        row.get("away_team_name"), "elefant", retrieved,
    )


def _standing_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (
        row["league_id"], row["season"], row["group_name"], row["team_id"],
        row["team_name"], row.get("rank"), retrieved,
    )


def _team_row(row: dict[str, Any], retrieved: datetime) -> tuple:
    return (row["team_id"], row.get("team_name"), row.get("logo"), "elefant", retrieved)


HISTORY_SQL = """
INSERT INTO usa_mls.matches
    (fixture_id, league_id, season, match_date, status_short, home_team_id,
     home_team_name, away_team_id, away_team_name, home_goals, away_goals,
     source_name, retrieved_at)
VALUES %s
ON CONFLICT (fixture_id) DO UPDATE SET
    league_id = EXCLUDED.league_id, season = EXCLUDED.season,
    match_date = EXCLUDED.match_date, status_short = EXCLUDED.status_short,
    home_team_id = EXCLUDED.home_team_id, home_team_name = EXCLUDED.home_team_name,
    away_team_id = EXCLUDED.away_team_id, away_team_name = EXCLUDED.away_team_name,
    home_goals = EXCLUDED.home_goals, away_goals = EXCLUDED.away_goals,
    source_name = EXCLUDED.source_name, retrieved_at = EXCLUDED.retrieved_at
"""

SCHEDULE_SQL = """
INSERT INTO usa_mls.schedule
    (fixture_id, league_id, season, match_date, home_team_id, home_team_name,
     away_team_id, away_team_name, source_name, retrieved_at)
VALUES %s
ON CONFLICT (fixture_id) DO UPDATE SET
    league_id = EXCLUDED.league_id, season = EXCLUDED.season,
    match_date = EXCLUDED.match_date, home_team_id = EXCLUDED.home_team_id,
    home_team_name = EXCLUDED.home_team_name, away_team_id = EXCLUDED.away_team_id,
    away_team_name = EXCLUDED.away_team_name, source_name = EXCLUDED.source_name,
    retrieved_at = EXCLUDED.retrieved_at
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
INSERT INTO usa_mls.teams (team_id, team_name, logo, source_name, retrieved_at)
VALUES %s
ON CONFLICT (team_id) DO UPDATE SET
    team_name = EXCLUDED.team_name, logo = EXCLUDED.logo,
    source_name = EXCLUDED.source_name, retrieved_at = EXCLUDED.retrieved_at
"""


def _sync_asa(target_connection: Any) -> dict[str, Any]:
    retrieved_at = datetime.now(timezone.utc)
    games_written = 0
    xg_written = 0
    errors: list[dict[str, Any]] = []
    for season in ASA_EVALUATION_SEASONS:
        try:
            games = [
                dict(item, season=season, game_id=item.get("game_id") or item.get("id"))
                for item in asa_source.get_games(season)["items"]
            ]
            xgoals = [
                dict(item, season=season, game_id=item.get("game_id") or item.get("id"))
                for item in asa_source.get_game_xgoals(season)["items"]
            ]
            raw_games = _raw_values("ASA", "games", games, retrieved_at, "game_id")
            raw_xg = _raw_values("ASA", "game_xgoals", xgoals, retrieved_at, "game_id")
            xg_rows = []
            for item in xgoals:
                game_id = item.get("game_id")
                if game_id is None:
                    continue
                xg_rows.append((
                    str(game_id), None, season, item.get("home_team_xgoals"),
                    item.get("away_team_xgoals"), "ASA", retrieved_at,
                    "unmatched", Json(_jsonable(item)),
                ))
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
                        page_size=500,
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
                            season = EXCLUDED.season,
                            home_xg = EXCLUDED.home_xg,
                            away_xg = EXCLUDED.away_xg,
                            source_name = EXCLUDED.source_name,
                            retrieved_at = EXCLUDED.retrieved_at,
                            payload = EXCLUDED.payload
                        """,
                        xg_rows,
                        page_size=500,
                    )
            target_connection.commit()
            games_written += len(raw_games)
            xg_written += len(xg_rows)
        except Exception as exc:
            target_connection.rollback()
            errors.append({"season": season, "error_type": type(exc).__name__})
    return {
        "status": "available" if not errors else ("partial" if games_written or xg_written else "unavailable"),
        "games_raw_rows": games_written,
        "game_xg_rows": xg_written,
        "errors": errors,
        "license": asa_source.SOURCE_LICENSE,
        "attribution": asa_source.SOURCE_ATTRIBUTION,
    }


def sync_mls() -> dict[str, Any]:
    source_connection = connect_read_only()
    target_connection = connect_lambda_writer()
    sync_id = None
    rows_written = 0
    retrieved_at = datetime.now(timezone.utc)
    try:
        with source_connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            if cursor.fetchone()[0] != "on":
                raise RuntimeError("Elefant source connection is not read-only")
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
            """
            SELECT fixture_id, league_id, season, match_date, status_short,
                   home_team_id, home_team_name, away_team_id, away_team_name,
                   home_goals, away_goals
            FROM public.fixtures_history
            WHERE league_id = %s AND status_short = 'FT'
            ORDER BY fixture_id
            """,
            (LEAGUE_ID,), "lambda_history", "fixtures_history", "fixture_id",
            _history_row, HISTORY_SQL,
        )
        rows_written += _sync_source_table(
            source_connection, target_connection,
            """
            SELECT fixture_id, league_id, season, match_date, home_team_id,
                   home_team_name, away_team_id, away_team_name
            FROM public.fixtures
            WHERE league_id = %s
            ORDER BY fixture_id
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
              AND group_name IN ('Western Conference', 'Eastern Conference')
            ORDER BY season, group_name, team_id, rank ASC
            """,
            (LEAGUE_ID,), "lambda_standings", "standings", "team_id",
            _standing_row, STANDINGS_SQL,
        )
        rows_written += _sync_source_table(
            source_connection, target_connection,
            """
            SELECT DISTINCT ON (s.team_id)
                   s.team_id, s.team_name, t.logo
            FROM public.standings s
            LEFT JOIN public.teams t ON t.team_id = s.team_id
            WHERE s.league_id = %s
            ORDER BY s.team_id, s.season DESC, s.rank ASC
            """,
            (LEAGUE_ID,), "lambda_teams", "teams", "team_id",
            _team_row, TEAMS_SQL,
        )

        with source_connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*) FROM public.fixtures_history
                WHERE league_id = %s AND status_short = 'FT'
                """,
                (LEAGUE_ID,),
            )
            source_match_count = int(cursor.fetchone()[0])
        with target_connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*) FROM usa_mls.matches
                WHERE league_id = %s AND status_short = 'FT'
                """,
                (LEAGUE_ID,),
            )
            target_match_count = int(cursor.fetchone()[0])
        if target_match_count != source_match_count:
            raise RuntimeError(
                f"MLS match count mismatch: source={source_match_count}, lambda={target_match_count}"
            )

        asa_report = _sync_asa(target_connection)
        status = "completed" if asa_report["status"] == "available" else "partial"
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
                        "asa": asa_report,
                    }),
                    sync_id,
                ),
            )
        target_connection.commit()
        return {
            "sync_id": sync_id,
            "status": status,
            "source_matches": source_match_count,
            "lambda_matches": target_match_count,
            "rows_written": rows_written,
            "asa": asa_report,
            "source_database_access": "SELECT_ONLY",
            "target_database_access": "lambda_sync",
        }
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
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
