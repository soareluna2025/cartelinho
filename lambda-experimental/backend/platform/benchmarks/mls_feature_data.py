"""Read-only feature availability audit for the MLS formula experiments."""
from __future__ import annotations

import json
from math import asin, cos, radians, sin, sqrt
from typing import Any, Iterable

from backend.platform.db.lambda_database import connect_lambda_writer

LEAGUE_ID = 253


FEATURE_QUERY = """
WITH team_matches AS (
    SELECT home_team_id AS team_id, match_date::date AS match_day
    FROM usa_mls.matches
    WHERE league_id = %s AND status_short = 'FT'
      AND competition_phase = 'regular_season'
      AND season <= %s AND match_date IS NOT NULL
    UNION ALL
    SELECT away_team_id AS team_id, match_date::date AS match_day
    FROM usa_mls.matches
    WHERE league_id = %s AND status_short = 'FT'
      AND competition_phase = 'regular_season'
      AND season <= %s AND match_date IS NOT NULL
),
team_days AS (
    SELECT team_id, match_day
    FROM team_matches
    WHERE team_id IS NOT NULL
    GROUP BY team_id, match_day
),
team_rest AS (
    SELECT team_id, match_day,
           (match_day - LAG(match_day) OVER (
               PARTITION BY team_id ORDER BY match_day
           ))::integer AS rest_days
    FROM team_days
)
SELECT
    m.fixture_id, m.season, m.match_date::date AS match_day,
    m.home_team_id, m.away_team_id, m.home_goals, m.away_goals,
    stats.home_xg AS match_stats_home_xg,
    stats.away_xg AS match_stats_away_xg,
    asa.home_xg AS asa_home_xg,
    asa.away_xg AS asa_away_xg,
    match_venue.latitude AS match_latitude,
    match_venue.longitude AS match_longitude,
    match_venue.altitude_m AS match_altitude_m,
    away_venue.latitude AS away_home_latitude,
    away_venue.longitude AS away_home_longitude,
    away_venue.altitude_m AS away_home_altitude_m,
    home_rest.rest_days AS home_rest_days,
    away_rest.rest_days AS away_rest_days,
    CASE WHEN home_prev_events.event_rows > 0 THEN home_prev_events.red_cards END
        AS home_previous_red_cards,
    CASE WHEN away_prev_events.event_rows > 0 THEN away_prev_events.red_cards END
        AS away_previous_red_cards,
    CASE WHEN home_prev_events.event_rows > 0 THEN home_prev_events.penalties END
        AS home_previous_penalties,
    CASE WHEN away_prev_events.event_rows > 0 THEN away_prev_events.penalties END
        AS away_previous_penalties
FROM usa_mls.matches m
LEFT JOIN usa_mls.match_stats_xg stats
       ON stats.fixture_id = m.fixture_id
      AND stats.reconciliation_status = 'matched'
LEFT JOIN LATERAL (
    SELECT matched.home_xg, matched.away_xg
    FROM usa_mls.match_xg matched
    WHERE matched.fixture_id = m.fixture_id
      AND matched.reconciliation_status = 'matched'
    ORDER BY matched.retrieved_at DESC, matched.asa_game_id
    LIMIT 1
) asa ON TRUE
LEFT JOIN usa_mls.venues match_venue
       ON match_venue.venue_id = m.venue_id
LEFT JOIN usa_mls.teams away_team
       ON away_team.team_id = m.away_team_id
LEFT JOIN usa_mls.venues away_venue
       ON away_venue.venue_id = away_team.venue_id
LEFT JOIN team_rest home_rest
       ON home_rest.team_id = m.home_team_id
      AND home_rest.match_day = m.match_date::date
LEFT JOIN team_rest away_rest
       ON away_rest.team_id = m.away_team_id
      AND away_rest.match_day = m.match_date::date
LEFT JOIN LATERAL (
    SELECT previous.fixture_id
    FROM usa_mls.matches previous
    WHERE previous.league_id = m.league_id
      AND previous.status_short = 'FT'
      AND previous.competition_phase = 'regular_season'
      AND (previous.home_team_id = m.home_team_id OR previous.away_team_id = m.home_team_id)
      AND previous.match_date::date < m.match_date::date
    ORDER BY previous.match_date DESC, previous.fixture_id DESC
    LIMIT 1
) home_previous ON TRUE
LEFT JOIN LATERAL (
    SELECT previous.fixture_id
    FROM usa_mls.matches previous
    WHERE previous.league_id = m.league_id
      AND previous.status_short = 'FT'
      AND previous.competition_phase = 'regular_season'
      AND (previous.home_team_id = m.away_team_id OR previous.away_team_id = m.away_team_id)
      AND previous.match_date::date < m.match_date::date
    ORDER BY previous.match_date DESC, previous.fixture_id DESC
    LIMIT 1
) away_previous ON TRUE
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS event_rows,
           COUNT(*) FILTER (WHERE team_id = m.home_team_id AND event_type = 'Card'
               AND (detail ILIKE '%%red%%' OR detail ILIKE '%%second yellow%%')) AS red_cards,
           COUNT(*) FILTER (WHERE team_id = m.home_team_id
               AND detail IN ('Penalty', 'Missed Penalty')) AS penalties
    FROM usa_mls.match_events
    WHERE fixture_id = home_previous.fixture_id
) home_prev_events ON TRUE
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS event_rows,
           COUNT(*) FILTER (WHERE event_type = 'Card'
               AND detail ILIKE '%%red%%') AS red_cards,
           COUNT(*) FILTER (WHERE detail IN ('Penalty', 'Missed Penalty')) AS penalties
    FROM usa_mls.match_events
    WHERE fixture_id = away_previous.fixture_id AND team_id = m.away_team_id
) away_prev_events ON TRUE
WHERE m.league_id = %s AND m.status_short = 'FT'
  AND m.competition_phase = 'regular_season'
  AND m.season <= %s AND m.match_date IS NOT NULL
ORDER BY m.match_date, m.fixture_id
"""


def haversine_km(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> float | None:
    try:
        values = [float(lat1), float(lon1), float(lat2), float(lon2)]
    except (TypeError, ValueError):
        return None
    if any(not (-90 <= values[index] <= 90) for index in (0, 2)):
        return None
    if any(not (-180 <= values[index] <= 180) for index in (1, 3)):
        return None
    a_lat, a_lon, b_lat, b_lon = map(radians, values)
    d_lat, d_lon = b_lat - a_lat, b_lon - a_lon
    a = sin(d_lat / 2) ** 2 + cos(a_lat) * cos(b_lat) * sin(d_lon / 2) ** 2
    return 6371.0088 * 2 * asin(sqrt(min(1.0, max(0.0, a))))


def add_derived_features(source_row: dict[str, Any]) -> dict[str, Any]:
    row = dict(source_row)
    row["away_travel_km"] = haversine_km(
        row.get("away_home_latitude"), row.get("away_home_longitude"),
        row.get("match_latitude"), row.get("match_longitude"),
    )
    home_altitude = row.get("match_altitude_m")
    away_altitude = row.get("away_home_altitude_m")
    row["altitude_difference_m"] = (
        float(home_altitude) - float(away_altitude)
        if home_altitude is not None and away_altitude is not None else None
    )
    home_rest, away_rest = row.get("home_rest_days"), row.get("away_rest_days")
    row["rest_difference_days"] = (
        int(home_rest) - int(away_rest)
        if home_rest is not None and away_rest is not None else None
    )
    home_red, away_red = row.get("home_previous_red_cards"), row.get("away_previous_red_cards")
    row["previous_match_red_card_advantage"] = (
        int(away_red) - int(home_red)
        if home_red is not None and away_red is not None else None
    )
    home_penalties, away_penalties = row.get("home_previous_penalties"), row.get("away_previous_penalties")
    row["previous_match_penalty_advantage"] = (
        int(away_penalties) - int(home_penalties)
        if home_penalties is not None and away_penalties is not None else None
    )
    home_absences, away_absences = row.get("home_absence_impact"), row.get("away_absence_impact")
    row["known_absence_advantage"] = (
        float(home_absences) - float(away_absences)
        if home_absences is not None and away_absences is not None else None
    )
    row["match_stats_xg_total"] = (
        float(row["match_stats_home_xg"]) + float(row["match_stats_away_xg"])
        if row.get("match_stats_home_xg") is not None
        and row.get("match_stats_away_xg") is not None else None
    )
    row["asa_xg_total"] = (
        float(row["asa_home_xg"]) + float(row["asa_away_xg"])
        if row.get("asa_home_xg") is not None
        and row.get("asa_away_xg") is not None else None
    )
    return row


def feature_availability_report(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    totals = {
        "matches": 0,
        "match_stats_xg_complete": 0,
        "asa_xg_complete": 0,
        "altitude_complete": 0,
        "travel_distance_complete": 0,
        "rest_days_complete": 0,
        "previous_match_red_cards_complete": 0,
        "previous_match_penalties_complete": 0,
        "known_absence_complete": 0,
    }
    for source_row in rows:
        row = add_derived_features(source_row)
        totals["matches"] += 1
        if row["match_stats_xg_total"] is not None:
            totals["match_stats_xg_complete"] += 1
        if row["asa_xg_total"] is not None:
            totals["asa_xg_complete"] += 1
        if row["altitude_difference_m"] is not None:
            totals["altitude_complete"] += 1
        if row["away_travel_km"] is not None:
            totals["travel_distance_complete"] += 1
        if row["rest_difference_days"] is not None:
            totals["rest_days_complete"] += 1
        if row["previous_match_red_card_advantage"] is not None:
            totals["previous_match_red_cards_complete"] += 1
        if row["previous_match_penalty_advantage"] is not None:
            totals["previous_match_penalties_complete"] += 1
        if row["known_absence_advantage"] is not None:
            totals["known_absence_complete"] += 1
    coverage = {
        key: round(value / totals["matches"] * 100, 2) if totals["matches"] else 0.0
        for key, value in totals.items() if key != "matches"
    }
    return {
        "status": "audited" if totals["matches"] else "no_data",
        **totals,
        "coverage_pct": coverage,
        "opponent_strength": "not_adjusted_for_strength_of_opponents_faced",
        "small_sample_control": "already_in_active_formula_via_prior_matches_and_minimum_three_samples",
        "active_formula_changed": False,
    }


def database_feature_rows(max_season: int):
    connection = connect_lambda_writer()
    try:
        connection.set_session(readonly=True)
        with connection.cursor(name=f"lambda_feature_audit_{max_season}") as cursor:
            cursor.itersize = 2000
            cursor.execute(
                FEATURE_QUERY,
                (LEAGUE_ID, max_season, LEAGUE_ID, max_season, LEAGUE_ID, max_season),
            )
            batch = cursor.fetchmany(2000)
            if not batch:
                return
            # psycopg2 named cursors may expose description only after the
            # first fetch has caused the server-side cursor to return rows.
            columns = [column[0] for column in cursor.description]
            while batch:
                for values in batch:
                    yield add_derived_features(dict(zip(columns, values)))
                batch = cursor.fetchmany(2000)
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def run_availability_audit(max_season: int = 2026) -> dict[str, Any]:
    report = feature_availability_report(database_feature_rows(max_season))
    report.update({
        "engine_id": "mls-feature-availability-audit",
        "max_season": max_season,
        "read_only": True,
        "formula_candidates": [
            "recency_weighted_goals",
            "match_stats_xg_separate",
            "asa_xg_separate",
            "incremental_home_advantage",
            "altitude_difference",
            "away_travel_distance",
            "rest_days_difference",
            "previous_match_red_card_advantage",
            "previous_match_penalty_advantage",
            "known_absence_advantage",
        ],
    })
    return report


def main() -> int:
    report = run_availability_audit()
    print(json.dumps(report, ensure_ascii=False, default=str))
    return 0 if report["status"] == "audited" else 2


if __name__ == "__main__":
    raise SystemExit(main())
