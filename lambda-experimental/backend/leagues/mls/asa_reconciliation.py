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



def _valid_xg(value: Any) -> float | None:
    """Return finite, non-negative xG values; preserve zero as a valid value."""
    if value is None or isinstance(value, bool):
        return None
    try:
        import math
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) and parsed >= 0 else None


def _elefant_xg_records(rows: list[dict[str, Any]]) -> tuple[list[tuple], int]:
    """Map Elefant team-level match_stats xG to home/away by canonical team IDs."""
    from collections import defaultdict

    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    unmapped = 0
    for row in rows:
        try:
            fixture_id = int(row.get("fixture_id"))
        except (TypeError, ValueError, OverflowError):
            unmapped += 1
            continue
        grouped[fixture_id].append(row)

    result = []
    for fixture_id, group in grouped.items():
        home_id = group[0].get("home_team_id")
        away_id = group[0].get("away_team_id")
        if home_id is None or away_id is None or str(home_id) == str(away_id):
            result.append((fixture_id, None, None))
            unmapped += 1
            continue
        invalid_team_rows = [
            row for row in group
            if str(row.get("team_id")) not in {str(home_id), str(away_id)}
        ]
        home_rows = [row for row in group if str(row.get("team_id")) == str(home_id)]
        away_rows = [row for row in group if str(row.get("team_id")) == str(away_id)]
        if invalid_team_rows or len(home_rows) > 1 or len(away_rows) > 1:
            result.append((fixture_id, None, None))
            unmapped += len(invalid_team_rows) or 1
            continue
        home_xg = home_rows[0].get("expected_goals") if home_rows else None
        away_xg = away_rows[0].get("expected_goals") if away_rows else None
        result.append((fixture_id, home_xg, away_xg))
    return result, unmapped


def _xg_source_coverage(
    fixture_ids: set[int],
    rows: list[tuple],
) -> tuple[dict[str, Any], dict[int, tuple[float | None, float | None]]]:
    """Measure complete, partial and missing xG against the same final-fixture denominator."""
    from collections import defaultdict

    grouped: dict[int, list[tuple[Any, Any]]] = defaultdict(list)
    out_of_scope = 0
    for fixture_id, home_xg, away_xg in rows:
        if fixture_id is None:
            out_of_scope += 1
            continue
        try:
            normalized_id = int(fixture_id)
        except (TypeError, ValueError, OverflowError):
            out_of_scope += 1
            continue
        if normalized_id not in fixture_ids:
            out_of_scope += 1
            continue
        grouped[normalized_id].append((home_xg, away_xg))

    values: dict[int, tuple[float | None, float | None]] = {}
    complete = partial = invalid_values = duplicate_fixtures = 0
    for fixture_id, records in grouped.items():
        if len(records) != 1:
            duplicate_fixtures += 1
            values[fixture_id] = (None, None)
            continue
        raw_home, raw_away = records[0]
        home = _valid_xg(raw_home)
        away = _valid_xg(raw_away)
        invalid_values += int(raw_home is not None and home is None)
        invalid_values += int(raw_away is not None and away is None)
        values[fixture_id] = (home, away)
        if home is not None and away is not None:
            complete += 1
        elif home is not None or away is not None:
            partial += 1

    denominator = len(fixture_ids)
    missing = max(denominator - complete - partial, 0)
    return ({
        "source_fixture_rows": len(grouped),
        "complete_fixture_count": complete,
        "partial_fixture_count": partial,
        "missing_fixture_count": missing,
        "invalid_xg_value_count": invalid_values,
        "duplicate_fixture_id_count": duplicate_fixtures,
        "out_of_scope_record_count": out_of_scope,
        "coverage_denominator": "all completed MLS fixtures in usa_mls.matches for this season",
        "complete_coverage_pct": round(100 * complete / denominator, 2) if denominator else 0.0,
        "complete_or_partial_coverage_pct": round(100 * (complete + partial) / denominator, 2) if denominator else 0.0,
    }, values)


def _compare_xg_sources(
    fixture_ids: set[int],
    elefant_rows: list[tuple],
    asa_rows: list[tuple],
    elefant_unmapped_rows: int = 0,
) -> dict[str, Any]:
    """Compare xG coverage only after safe ASA-to-fixture score reconciliation."""
    elefant, elefant_values = _xg_source_coverage(fixture_ids, elefant_rows)
    asa, asa_values = _xg_source_coverage(fixture_ids, asa_rows)
    both = set(elefant_values) & set(asa_values)
    both_complete = [
        fixture_id for fixture_id in both
        if all(value is not None for value in elefant_values[fixture_id] + asa_values[fixture_id])
    ]
    differences = [
        abs(elefant_values[fixture_id][side] - asa_values[fixture_id][side])
        for fixture_id in both_complete for side in (0, 1)
    ]
    only_asa_ids = sorted(
        fixture_id for fixture_id in fixture_ids
        if fixture_id in asa_values
        and all(value is not None for value in asa_values[fixture_id])
        and not (fixture_id in elefant_values and all(value is not None for value in elefant_values[fixture_id]))
    )
    only_elefant_ids = sorted(
        fixture_id for fixture_id in fixture_ids
        if fixture_id in elefant_values
        and all(value is not None for value in elefant_values[fixture_id])
        and not (fixture_id in asa_values and all(value is not None for value in asa_values[fixture_id]))
    )
    only_asa = len(only_asa_ids)
    only_elefant = len(only_elefant_ids)
    both_missing = max(len(fixture_ids) - len(both_complete) - only_asa - only_elefant, 0)
    return {
        "season": None,
        "completed_fixture_count": len(fixture_ids),
        "elefant_match_stats_xg": {**elefant, "unmapped_team_rows": elefant_unmapped_rows},
        "asa_game_xg": asa,
        "cross_source_overlap": {
            "both_sources_complete_count": len(both_complete),
            "only_asa_complete_count": only_asa,
            "only_asa_fixture_ids": only_asa_ids,
            "only_elefant_complete_count": only_elefant,
            "only_elefant_fixture_ids": only_elefant_ids,
            "neither_source_complete_count": both_missing,
            "compared_xg_values_count": len(differences),
            "mean_absolute_difference": round(sum(differences) / len(differences), 4) if differences else None,
            "max_absolute_difference": round(max(differences), 4) if differences else None,
            "note": "xG values from different providers can use different models; differences are descriptive, not automatic evidence of an error.",
        },
        "priority_assessment": {
            "status": "not_determined",
            "reason": "Coverage is now measured on the same completed-fixture denominator. Source priority still requires review of freshness, match reconciliation, invalid/duplicate records and provider methodology.",
        },
    }

def reconcile_postgres(season: int, tolerance_minutes: int = 15) -> dict[str, Any]:
    """Compare ASA games with fixtures and fixtures_history using UTC and explicit team aliases."""
    if not 0 <= tolerance_minutes <= 180:
        raise ValueError("tolerance_minutes must be between 0 and 180")
    connection = connect_read_only()
    try:
        with connection.cursor() as cursor:
            def read_payloads(source_name: str, entity_type: str, source_season: int):
                cursor.execute(
                    """
                    SELECT payload, retrieved_at
                    FROM common.raw_source_records
                    WHERE source_name = %s AND entity_type = %s AND season = %s
                    ORDER BY source_id
                    """,
                    (source_name, entity_type, source_season),
                )
                values = []
                for item in cursor.fetchall():
                    payload = item[0]
                    if isinstance(payload, str):
                        payload = json.loads(payload)
                    if isinstance(payload, dict):
                        record = dict(payload)
                        if len(item) > 1 and item[1] is not None:
                            record["_source_retrieved_at"] = item[1].isoformat() if hasattr(item[1], "isoformat") else str(item[1])
                        values.append(record)
                return values

            teams = read_payloads("ASA", "teams", 0)
            games = read_payloads("ASA", "games", season)
            xgoals = read_payloads("ASA", "game_xgoals", season)
            elefant_match_stats = read_payloads("elefant", "match_stats", season)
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
            asa_data_available = bool(teams and games)
            asa_data_partial = bool(teams or games or xgoals)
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
            cursor.execute(
                "SELECT fixture_id FROM usa_mls.matches "
                "WHERE league_id = %s AND season = %s "
                "AND status_short IN ('FT', 'AET', 'PEN') "
                "AND home_goals IS NOT NULL AND away_goals IS NOT NULL",
                (253, season),
            )
            completed_fixture_ids = {int(row[0]) for row in cursor.fetchall()}
        history_report = _match_games(games, team_names, history_rows, tolerance_minutes)
        fixtures_report = _match_games(games, team_names, fixture_rows, tolerance_minutes)
        elefant_xg_rows, elefant_unmapped_rows = _elefant_xg_records(elefant_match_stats)
        asa_xg_rows = []
        for matched_game in history_report["matched"]:
            if matched_game["result_check"] != "score_match":
                continue
            xg = xg_by_game.get(str(matched_game["asa_game_id"]), {})
            asa_xg_rows.append((
                matched_game["fixture_id"],
                xg.get("home_team_xgoals"),
                xg.get("away_team_xgoals"),
            ))
        xg_source_comparison = _compare_xg_sources(
            completed_fixture_ids, elefant_xg_rows, asa_xg_rows, elefant_unmapped_rows
        )
        xg_source_comparison["season"] = season

        def latest_retrieval(records: list[dict[str, Any]]) -> str | None:
            timestamps = [
                str(record["_source_retrieved_at"])
                for record in records if record.get("_source_retrieved_at") is not None
            ]
            return max(timestamps) if timestamps else None

        xg_source_comparison["source_freshness"] = {
            "elefant_match_stats_latest_retrieved_at": latest_retrieval(elefant_match_stats),
            "elefant_match_stats_records_missing_retrieved_at": sum(
                record.get("_source_retrieved_at") is None for record in elefant_match_stats
            ),
            "asa_game_xg_latest_retrieved_at": latest_retrieval(xgoals),
            "asa_game_xg_records_missing_retrieved_at": sum(
                record.get("_source_retrieved_at") is None for record in xgoals
            ),
        }
        xg_source_comparison["asa_reconciliation_quality"] = {
            "score_matched_games": history_report["score_match_count"],
            "final_score_mismatches": history_report["final_score_mismatch_count"],
            "ambiguous_games": history_report["ambiguous_count"],
            "unmatched_games": history_report["unmatched_count"],
            "games_with_postgres_status_lag": history_report["postgres_record_not_final_yet_count"],
        }
    except Exception as exc:
        connection.rollback()
        raise asa_source.ASASourceError(f"PostgreSQL reconciliation failed: {type(exc).__name__}") from exc
    finally:
        connection.rollback()
        connection.close()

    for item in history_report["matched"]:
        xg = xg_by_game.get(str(item["asa_game_id"]), {})
        item["asa_xg"] = [xg.get("home_team_xgoals"), xg.get("away_team_xgoals")]
        item["has_complete_xg"] = (
            item["result_check"] == "score_match"
            and all(_valid_xg(value) is not None for value in item["asa_xg"])
        )

    history_report["xg_complete_count"] = sum(
        item.get("has_complete_xg", False) for item in history_report["matched"]
    )
    history_report["xg_missing_count"] = (
        history_report["score_match_count"] - history_report["xg_complete_count"]
    )
    history_report["xg_ineligible_reconciliation_count"] = (
        history_report["matched_count"] - history_report["score_match_count"]
    )
    return {
        "source": asa_source.SOURCE_NAME,
        "season": season,
        "status": "available" if asa_data_available else ("partial" if asa_data_partial else "not_synced"),
        "reason": None if asa_data_available else (
            "ASA team/game records are incomplete; Elefant coverage is still reported independently"
        ),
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
        "xg_source_comparison": xg_source_comparison,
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
