"""Read-only reconciliation of ASA MLS games against central PostgreSQL fixtures."""
from __future__ import annotations

import json
import unicodedata
from datetime import datetime, timezone
from typing import Any

from backend.platform.db.lambda_database import connect_lambda_read_only as connect_read_only
from backend.leagues.mls import asa_source

# Explicit, reviewed ASA display-name -> canonical PostgreSQL display-name mapping.
ASA_TO_POSTGRES_TEAM = {
    "Atlanta United FC": "Atlanta United FC",
    "Austin FC": "Austin",
    "CF Montréal": "CF Montreal",
    "Charlotte FC": "Charlotte",
    "Chicago Fire FC": "Chicago Fire",
    "Colorado Rapids": "Colorado Rapids",
    "Columbus Crew": "Columbus Crew",
    "D.C. United": "DC United",
    "FC Cincinnati": "FC Cincinnati",
    "FC Dallas": "FC Dallas",
    "Houston Dynamo FC": "Houston Dynamo",
    "Inter Miami CF": "Inter Miami",
    "LA Galaxy": "Los Angeles Galaxy",
    "Los Angeles FC": "Los Angeles FC",
    "Minnesota United FC": "Minnesota United FC",
    "Nashville SC": "Nashville SC",
    "New England Revolution": "New England Revolution",
    "New York City FC": "New York City FC",
    "New York Red Bulls": "New York Red Bulls",
    "Orlando City SC": "Orlando City SC",
    "Philadelphia Union": "Philadelphia Union",
    "Portland Timbers FC": "Portland Timbers",
    "Real Salt Lake": "Real Salt Lake",
    "San Diego FC": "San Diego",
    "San Jose Earthquakes": "San Jose Earthquakes",
    "Seattle Sounders FC": "Seattle Sounders",
    "Sporting Kansas City": "Sporting Kansas City",
    "St. Louis City SC": "St. Louis City",
    "Toronto FC": "Toronto FC",
    "Vancouver Whitecaps FC": "Vancouver Whitecaps",
}


def _norm(value: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
        if char.isalnum()
    )


def _utc(value: Any) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace(" UTC", "+00:00").replace("Z", "+00:00"))
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _index(rows: list[tuple]) -> dict[tuple[str, str], list[tuple[datetime, tuple]]]:
    indexed: dict[tuple[str, str], list[tuple[datetime, tuple]]] = {}
    for row in rows:
        key = (_norm(row[2]), _norm(row[3]))
        indexed.setdefault(key, []).append((_utc(row[1]), row))
    return indexed


def _match_games(
    games: list[dict[str, Any]],
    team_names: dict[str, str],
    rows: list[tuple],
    tolerance_minutes: int,
) -> dict[str, Any]:
    indexed = _index(rows)
    matched, unmatched, ambiguous = [], [], []
    for game in games:
        home_asa = team_names.get(str(game.get("home_team_id")), "")
        away_asa = team_names.get(str(game.get("away_team_id")), "")
        home_pg = ASA_TO_POSTGRES_TEAM.get(home_asa)
        away_pg = ASA_TO_POSTGRES_TEAM.get(away_asa)
        if not home_pg or not away_pg:
            unmatched.append({"asa_game_id": game.get("game_id"), "home": home_asa, "away": away_asa, "reason": "team_mapping_missing"})
            continue
        try:
            kickoff = _utc(game["date_time_utc"])
        except (KeyError, TypeError, ValueError):
            unmatched.append({"asa_game_id": game.get("game_id"), "home": home_asa, "away": away_asa, "reason": "invalid_asa_datetime"})
            continue
        all_candidates = [
            (int(abs((row_dt - kickoff).total_seconds())), row)
            for row_dt, row in indexed.get((_norm(home_pg), _norm(away_pg)), [])
            if abs((row_dt - kickoff).total_seconds()) <= 180 * 60
        ]
        # Collapse duplicate history snapshots of one fixture, preferring the
        # closest snapshot and then a final/populated record.
        by_fixture: dict[int, tuple[int, tuple]] = {}
        for delta, row in all_candidates:
            fixture_id = int(row[0])
            current = by_fixture.get(fixture_id)
            row_rank = (
                str(row[4] or "").upper() in {"FT", "AET", "PEN"},
                row[5] is not None and row[6] is not None,
                str(row[4] or "").upper() not in {"", "NS", "TBD"},
            )
            current_rank = (
                str(current[1][4] or "").upper() in {"FT", "AET", "PEN"},
                current[1][5] is not None and current[1][6] is not None,
                str(current[1][4] or "").upper() not in {"", "NS", "TBD"},
            ) if current else (False, False, False)
            if current is None or delta < current[0] or (delta == current[0] and row_rank > current_rank):
                by_fixture[fixture_id] = (delta, row)

        strict = sorted(
            (item for item in by_fixture.values() if item[0] <= tolerance_minutes * 60),
            key=lambda item: item[0],
        )
        match_method = "kickoff_tolerance"
        if strict:
            ordered = strict
        else:
            # Wider-time fallback is deliberately score-gated: only a unique
            # final PostgreSQL record with the exact ASA final score can match.
            asa_score_for_match = [game.get("home_score"), game.get("away_score")]
            asa_is_final = str(game.get("status", "")).lower() in {
                "fulltime", "ft", "finished", "complete", "completed"
            }
            exact_score = [
                item for item in by_fixture.values()
                if asa_is_final
                and all(value is not None for value in asa_score_for_match)
                and str(item[1][4] or "").upper() in {"FT", "AET", "PEN"}
                and item[1][5] is not None and item[1][6] is not None
                and [item[1][5], item[1][6]] == asa_score_for_match
            ]
            if len(exact_score) == 1:
                ordered = exact_score
                match_method = "unique_final_score_match_with_extended_time"
            elif len(exact_score) > 1:
                ambiguous.append({
                    "asa_game_id": game.get("game_id"),
                    "home": home_asa,
                    "away": away_asa,
                    "candidate_fixture_ids": [int(item[1][0]) for item in exact_score],
                    "reason": "multiple_extended_time_exact_score_matches",
                })
                continue
            else:
                # A non-final PostgreSQL schedule row may be associated only
                # within 60 minutes, and remains explicitly classified as lag.
                lag_candidates = [
                    item for item in by_fixture.values()
                    if asa_is_final and item[0] <= 60 * 60
                    and str(item[1][4] or "").upper() in {"", "NS", "TBD", "PST"}
                    and item[1][5] is None and item[1][6] is None
                ]
                if len(lag_candidates) == 1:
                    ordered = lag_candidates
                    match_method = "unique_nearby_nonfinal_schedule_row"
                elif len(lag_candidates) > 1:
                    ambiguous.append({
                        "asa_game_id": game.get("game_id"),
                        "home": home_asa,
                        "away": away_asa,
                        "candidate_fixture_ids": [int(item[1][0]) for item in lag_candidates],
                        "reason": "multiple_nearby_nonfinal_schedule_matches",
                    })
                    continue
                else:
                    unmatched.append({
                        "asa_game_id": game.get("game_id"),
                        "home": home_asa,
                        "away": away_asa,
                        "kickoff_utc": kickoff.isoformat(),
                        "reason": "no_safe_team_time_score_match",
                    })
                    continue

        if len(ordered) > 1 and ordered[0][0] == ordered[1][0]:
            ambiguous.append({"asa_game_id": game.get("game_id"), "home": home_asa, "away": away_asa, "candidate_fixture_ids": [int(item[1][0]) for item in ordered if item[0] == ordered[0][0]]})
            continue
        delta, row = ordered[0]
        asa_score = [game.get("home_score"), game.get("away_score")]
        pg_score = [row[5], row[6]]
        asa_final = str(game.get("status", "")).lower() in {"fulltime", "ft", "finished", "complete", "completed"}
        pg_final = str(row[4] or "").upper() in {"FT", "AET", "PEN"}
        if asa_final and pg_final and all(value is not None for value in pg_score + asa_score):
            result_check = "score_match" if asa_score == pg_score else "final_score_mismatch"
        elif asa_final and not pg_final:
            result_check = "postgres_record_not_final_yet"
        elif pg_final and not asa_final:
            result_check = "asa_status_not_final"
        else:
            result_check = "not_final_or_score_unavailable"
        matched.append({
            "asa_game_id": game.get("game_id"),
            "fixture_id": int(row[0]),
            "teams": f"{home_asa} vs {away_asa}",
            "kickoff_utc": kickoff.isoformat(),
            "time_delta_seconds": int(delta),
            "match_method": match_method,
            "asa_status": game.get("status"),
            "postgres_history_status": row[4],
            "asa_score": asa_score,
            "postgres_history_score": pg_score,
            "result_check": result_check,
        })
    return {
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "ambiguous_count": len(ambiguous),
        "score_match_count": sum(item["result_check"] == "score_match" for item in matched),
        "final_score_mismatch_count": sum(item["result_check"] == "final_score_mismatch" for item in matched),
        "postgres_record_not_final_yet_count": sum(item["result_check"] == "postgres_record_not_final_yet" for item in matched),
        "matched": matched,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
    }


def reconcile_postgres(season: int, tolerance_minutes: int = 15) -> dict[str, Any]:
    """Compare ASA games with fixtures and fixtures_history using UTC and explicit team aliases."""
    if not 0 <= tolerance_minutes <= 180:
        raise ValueError("tolerance_minutes must be between 0 and 180")
    connection = connect_read_only()
    try:
        with connection.cursor() as cursor:
            def read_payloads(entity_type: str, source_season: int):
                cursor.execute(
                    """
                    SELECT payload
                    FROM common.raw_source_records
                    WHERE source_name = 'ASA' AND entity_type = %s AND season = %s
                    ORDER BY source_id
                    """,
                    (entity_type, source_season),
                )
                values = []
                for item in cursor.fetchall():
                    payload = item[0]
                    if isinstance(payload, str):
                        payload = json.loads(payload)
                    if isinstance(payload, dict):
                        values.append(payload)
                return values

            teams = read_payloads("teams", 0)
            games = read_payloads("games", season)
            xgoals = read_payloads("game_xgoals", season)
            team_names = {
                str(row.get("team_id")): str(row.get("team_name"))
                for row in teams if row.get("team_id") is not None
            }
            xg_by_game = {
                str(row.get("game_id")): row for row in xgoals
                if row.get("game_id") is not None
            }
            active_team_ids = {
                str(game.get(key))
                for game in games
                for key in ("home_team_id", "away_team_id")
                if game.get(key) is not None
            }
            active_team_names = {team_names.get(team_id, "") for team_id in active_team_ids}
            unknown_asa_teams = sorted(
                name for name in active_team_names
                if name and name not in ASA_TO_POSTGRES_TEAM
            )
            if not teams or not games:
                return {
                    "source": asa_source.SOURCE_NAME,
                    "season": season,
                    "status": "not_synced",
                    "reason": "ASA team/game records are not available in the Lambda database",
                    "asa_games_count": len(games),
                    "asa_game_xg_rows_count": len(xgoals),
                }
            cursor.execute(
                "SELECT fixture_id, match_date, home_team_name, away_team_name, "
                "status_short, home_goals, away_goals FROM usa_mls.matches "
                "WHERE league_id = %s AND season = %s",
                (253, season),
            )
            history_rows = cursor.fetchall()
            cursor.execute(
                "SELECT fixture_id, match_date, home_team_name, away_team_name, "
                "status_short, home_goals, away_goals FROM usa_mls.schedule "
                "WHERE league_id = %s AND season = %s",
                (253, season),
            )
            fixture_rows = cursor.fetchall()
        history_report = _match_games(games, team_names, history_rows, tolerance_minutes)
        fixtures_report = _match_games(games, team_names, fixture_rows, tolerance_minutes)
    except Exception as exc:
        connection.rollback()
        raise asa_source.ASASourceError(f"PostgreSQL reconciliation failed: {type(exc).__name__}") from exc
    finally:
        connection.rollback()
        connection.close()

    for item in history_report["matched"]:
        xg = xg_by_game.get(str(item["asa_game_id"]), {})
        item["asa_xg"] = [xg.get("home_team_xgoals"), xg.get("away_team_xgoals")]
        item["has_complete_xg"] = all(value is not None for value in item["asa_xg"])

    history_report["xg_complete_count"] = sum(item.get("has_complete_xg", False) for item in history_report["matched"])
    history_report["xg_missing_count"] = history_report["matched_count"] - history_report["xg_complete_count"]
    return {
        "source": asa_source.SOURCE_NAME,
        "season": season,
        "status": "available",
        "database": "lambda_read_only",
        "license": asa_source.SOURCE_LICENSE,
        "attribution": asa_source.SOURCE_ATTRIBUTION,
        "timezone_policy": "All ASA and PostgreSQL kickoff timestamps are normalized to UTC before comparison.",
        "team_mapping": {
            "asa_team_count": len(active_team_names),
            "mapped_team_count": sum(name in ASA_TO_POSTGRES_TEAM for name in active_team_names),
            "unknown_asa_teams": unknown_asa_teams,
            "mapping": ASA_TO_POSTGRES_TEAM,
        },
        "matching_policy": {
            "team_names": "Explicit ASA-to-PostgreSQL mapping; no fuzzy matching",
            "kickoff_tolerance_minutes": tolerance_minutes,
            "extended_time_fallback_minutes": 180,
            "extended_time_rule": "Only a unique final PostgreSQL record with the exact ASA score can match outside the primary tolerance; a unique non-final schedule row may match within 60 minutes and is reported as synchronization lag.",
            "historical_validation_table": "usa_mls.matches",
            "current_schedule_table": "usa_mls.schedule",
            "status_lag_policy": "ASA final with PostgreSQL non-final is reported as postgres_record_not_final_yet, not as a score mismatch.",
        },
        "asa_games_count": len(games),
        "asa_game_xg_rows_count": len(xgoals),
        "fixtures_history": history_report,
        "fixtures": {
            "matched_count": fixtures_report["matched_count"],
            "unmatched_count": fixtures_report["unmatched_count"],
            "ambiguous_count": fixtures_report["ambiguous_count"],
            "status_lag_count": sum(
                item["result_check"] == "postgres_record_not_final_yet"
                for item in fixtures_report["matched"]
            ),
        },
    }
