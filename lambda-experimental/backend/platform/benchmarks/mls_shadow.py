"""Daily, immutable shadow predictions and post-match scoring in the isolated Lambda DB."""
from __future__ import annotations

import json
import os
from collections import defaultdict, deque
from datetime import datetime, timezone
from math import sqrt
from typing import Any, Iterable

from psycopg2.extras import Json

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG, LambdaConfig, _calculate_from_state, _day, _poisson_deviance,
    _team_id, calculate_fixture_lambda,
)
from backend.platform.benchmarks.mls_feature_candidates import _adjust, _mixed_target
from backend.platform.benchmarks.mls_feature_data import add_derived_features
from backend.platform.db.lambda_database import connect_lambda_read_only, connect_lambda_writer

HISTORY_SQL = """
SELECT m.fixture_id, m.season, m.match_date::date AS match_day,
       m.home_team_id, m.away_team_id, m.home_goals, m.away_goals,
       m.competition_phase, stats.home_xg AS match_stats_home_xg,
       stats.away_xg AS match_stats_away_xg,
       asa.home_xg AS asa_home_xg, asa.away_xg AS asa_away_xg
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
WHERE m.league_id = 253 AND m.status_short = 'FT'
  AND m.competition_phase = 'regular_season'
  AND m.match_date IS NOT NULL
ORDER BY m.match_date, m.fixture_id
"""
UPCOMING_SQL = """
WITH team_matches AS (
    SELECT home_team_id AS team_id, match_date::date AS match_day
    FROM usa_mls.matches
    WHERE league_id = 253 AND status_short = 'FT'
      AND competition_phase = 'regular_season' AND match_date IS NOT NULL
    UNION ALL
    SELECT away_team_id AS team_id, match_date::date AS match_day
    FROM usa_mls.matches
    WHERE league_id = 253 AND status_short = 'FT'
      AND competition_phase = 'regular_season' AND match_date IS NOT NULL
), team_days AS (
    SELECT team_id, match_day FROM team_matches
    WHERE team_id IS NOT NULL GROUP BY team_id, match_day
), team_rest AS (
    SELECT team_id, match_day,
           (match_day - LAG(match_day) OVER (PARTITION BY team_id ORDER BY match_day))::integer AS rest_days
    FROM team_days
)
SELECT m.fixture_id, m.season, m.match_date, m.match_date::date AS match_day,
       m.home_team_id, m.away_team_id, m.competition_phase,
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
LEFT JOIN usa_mls.venues match_venue ON match_venue.venue_id = m.venue_id
LEFT JOIN usa_mls.teams away_team ON away_team.team_id = m.away_team_id
LEFT JOIN usa_mls.venues away_venue ON away_venue.venue_id = away_team.venue_id
LEFT JOIN team_rest home_rest ON home_rest.team_id = m.home_team_id
      AND home_rest.match_day = m.match_date::date
LEFT JOIN team_rest away_rest ON away_rest.team_id = m.away_team_id
      AND away_rest.match_day = m.match_date::date
LEFT JOIN LATERAL (
    SELECT previous.fixture_id FROM usa_mls.matches previous
    WHERE previous.league_id = m.league_id AND previous.status_short = 'FT'
      AND previous.competition_phase = 'regular_season'
      AND (previous.home_team_id = m.home_team_id OR previous.away_team_id = m.home_team_id)
      AND previous.match_date::date < m.match_date::date
    ORDER BY previous.match_date DESC, previous.fixture_id DESC LIMIT 1
) home_previous ON TRUE
LEFT JOIN LATERAL (
    SELECT previous.fixture_id FROM usa_mls.matches previous
    WHERE previous.league_id = m.league_id AND previous.status_short = 'FT'
      AND previous.competition_phase = 'regular_season'
      AND (previous.home_team_id = m.away_team_id OR previous.away_team_id = m.away_team_id)
      AND previous.match_date::date < m.match_date::date
    ORDER BY previous.match_date DESC, previous.fixture_id DESC LIMIT 1
) away_previous ON TRUE
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS event_rows,
           COUNT(*) FILTER (WHERE team_id = m.home_team_id AND event_type = 'Card'
               AND (detail ILIKE '%red%' OR detail ILIKE '%second yellow%')) AS red_cards,
           COUNT(*) FILTER (WHERE team_id = m.home_team_id
               AND detail IN ('Penalty', 'Missed Penalty')) AS penalties
    FROM usa_mls.match_events
    WHERE fixture_id = home_previous.fixture_id
) home_prev_events ON TRUE
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS event_rows,
           COUNT(*) FILTER (WHERE team_id = m.away_team_id AND event_type = 'Card' AND (detail ILIKE '%red%' OR detail ILIKE '%second yellow%')) AS red_cards,
           COUNT(*) FILTER (WHERE team_id = m.away_team_id AND detail IN ('Penalty', 'Missed Penalty')) AS penalties
    FROM usa_mls.match_events
    WHERE fixture_id = away_previous.fixture_id
) away_prev_events ON TRUE
WHERE m.league_id = 253 AND m.status_short = 'NS'
  AND m.competition_phase = 'regular_season'
  AND m.match_date >= CURRENT_DATE
ORDER BY m.match_date, m.fixture_id
"""
CREATE_SHADOW_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS usa_mls.shadow_predictions (
    fixture_id BIGINT NOT NULL,
    kickoff TIMESTAMPTZ NOT NULL,
    prediction_role TEXT NOT NULL CHECK (prediction_role IN ('active', 'candidate')),
    formula_version TEXT NOT NULL,
    snapshot_at TIMESTAMPTZ NOT NULL,
    lambda_home DOUBLE PRECISION NOT NULL CHECK (lambda_home > 0),
    lambda_away DOUBLE PRECISION NOT NULL CHECK (lambda_away > 0),
    baseline_home DOUBLE PRECISION NOT NULL CHECK (baseline_home > 0),
    baseline_away DOUBLE PRECISION NOT NULL CHECK (baseline_away > 0),
    actual_home_goals INTEGER,
    actual_away_goals INTEGER,
    scored_at TIMESTAMPTZ,
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (fixture_id, kickoff, prediction_role, formula_version)
)
"""
INSERT_SHADOW_SQL = """
INSERT INTO usa_mls.shadow_predictions
    (fixture_id, kickoff, prediction_role, formula_version, snapshot_at,
     lambda_home, lambda_away, baseline_home, baseline_away, report)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (fixture_id, kickoff, prediction_role, formula_version) DO NOTHING
"""
SCORE_SHADOW_SQL = """
UPDATE usa_mls.shadow_predictions p
SET actual_home_goals = m.home_goals,
    actual_away_goals = m.away_goals,
    scored_at = clock_timestamp()
FROM usa_mls.matches m
WHERE p.fixture_id = m.fixture_id
  AND m.status_short = 'FT'
  AND m.home_goals IS NOT NULL AND m.away_goals IS NOT NULL
  AND p.actual_home_goals IS NULL
"""


def _fetch_all(connection, sql: str) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(sql)
        columns = [item[0] for item in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def build_shadow_predictions(
    history_rows: Iterable[dict[str, Any]],
    upcoming_rows: Iterable[dict[str, Any]],
    candidate_config: LambdaConfig,
    snapshot_at: datetime | None = None,
    xg_source: str = "asa",
    xg_weight: float = 0.5,
    feature_weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Freeze active and goals+xG candidate Lambdas using only prior-day matches."""
    if xg_source not in ("asa", "match_stats"):
        raise ValueError("xg_source must be 'asa' or 'match_stats'")
    home_key = "asa_home_xg" if xg_source == "asa" else "match_stats_home_xg"
    away_key = "asa_away_xg" if xg_source == "asa" else "match_stats_away_xg"
    history = [dict(row) for row in history_rows]
    history.sort(key=lambda row: (_day(row), str(row.get("fixture_id", ""))))
    timestamp = snapshot_at or datetime.now(timezone.utc)
    output = []
    for source_fixture in upcoming_rows:
        fixture = add_derived_features(dict(source_fixture))
        kickoff = fixture.get("match_date")
        fixture_day = _day(fixture)
        if not kickoff or not fixture_day or fixture.get("fixture_id") is None:
            continue
        prior = [row for row in history if _day(row) < fixture_day]
        active = calculate_fixture_lambda(prior, fixture, ACTIVE_CONFIG)
        if active is None:
            continue
        mixed_history = defaultdict(lambda: deque(maxlen=candidate_config.window))
        totals = [0.0, 0.0, 0.0]
        for row in prior:
            home, away = _team_id(row, "home"), _team_id(row, "away")
            if not home or not away:
                continue
            hg = _mixed_target(row["home_goals"], row.get(home_key), xg_weight)
            ag = _mixed_target(row["away_goals"], row.get(away_key), xg_weight)
            mixed_history[(home, "home_scored")].append(hg)
            mixed_history[(home, "home_conceded")].append(ag)
            mixed_history[(away, "away_scored")].append(ag)
            mixed_history[(away, "away_conceded")].append(hg)
            totals[0] += hg
            totals[1] += ag
            totals[2] += 1
        if totals[2] < 30:
            continue
        xg_rating = _calculate_from_state(
            fixture, mixed_history, totals[0] / totals[2], totals[1] / totals[2],
            candidate_config,
        )
        candidate = xg_rating
        if candidate is None:
            continue
        values = {
            "altitude_difference": fixture.get("altitude_difference_m"),
            "away_travel_distance": fixture.get("away_travel_km"),
            "rest_days_difference": fixture.get("rest_difference_days"),
            "previous_match_red_card_advantage": fixture.get("previous_match_red_card_advantage"),
            "previous_match_penalty_advantage": fixture.get("previous_match_penalty_advantage"),
            "known_absence_advantage": fixture.get("known_absence_advantage"),
        }
        for feature, weight in (feature_weights or {}).items():
            value = values.get(feature)
            if value is not None and weight:
                candidate = _adjust(candidate, feature, float(value), float(weight))
        for role, version, prediction in (
            ("active", ACTIVE_CONFIG.version, active),
            ("candidate", candidate_config.version, candidate),
        ):
            output.append({
                "fixture_id": int(fixture["fixture_id"]),
                "kickoff": kickoff,
                "prediction_role": role,
                "formula_version": version,
                "snapshot_at": timestamp,
                "lambda_home": float(prediction["lambda_home"]),
                "lambda_away": float(prediction["lambda_away"]),
                "baseline_home": float(active["baseline_home"]),
                "baseline_away": float(active["baseline_away"]),
                "report": {
                    "sample": prediction.get("sample"),
                    "calculation_basis": "FT regular-season matches before fixture day",
                    "xg_source": xg_source if role == "candidate" else None,
                    "xg_weight": xg_weight if role == "candidate" else None,
                    "feature_weights": feature_weights or {} if role == "candidate" else {},
                    "data_leakage": False,
                    "active_formula_changed": False,
                },
            })
    return output

def paired_shadow_metrics(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Summarize paired candidate-vs-12m-baseline deviance after results arrive."""
    grouped: dict[str, list[float]] = {"active": [], "candidate": []}
    means = {"active": [0.0, 0.0], "candidate": [0.0, 0.0]}
    actual = {"active": [0.0, 0.0], "candidate": [0.0, 0.0]}
    for row in records:
        if row.get("actual_home_goals") is None or row.get("actual_away_goals") is None:
            continue
        role = row["prediction_role"]
        if role not in grouped:
            continue
        hg, ag = int(row["actual_home_goals"]), int(row["actual_away_goals"])
        model = (_poisson_deviance(hg, row["lambda_home"])
                 + _poisson_deviance(ag, row["lambda_away"]))
        baseline = (_poisson_deviance(hg, row["baseline_home"])
                    + _poisson_deviance(ag, row["baseline_away"]))
        grouped[role].append(baseline - model)
        means[role][0] += float(row["lambda_home"])
        means[role][1] += float(row["lambda_away"])
        actual[role][0] += hg
        actual[role][1] += ag

    result = {}
    for role, differences in grouped.items():
        n = len(differences)
        mean = sum(differences) / n if n else None
        variance = (sum((value - mean) ** 2 for value in differences) / (n - 1)
                    if n > 1 else 0.0) if n else None
        margin = 1.96 * sqrt(variance / n) if n else None
        result[role] = {
            "n": n,
            "mean_deviance_improvement_vs_12m": round(mean, 6) if mean is not None else None,
            "ci95": [round(mean - margin, 6), round(mean + margin, 6)]
                if mean is not None else None,
            "mean_lambda_home": round(means[role][0] / n, 6) if n else None,
            "mean_lambda_away": round(means[role][1] / n, 6) if n else None,
            "mean_actual_home_goals": round(actual[role][0] / n, 6) if n else None,
            "mean_actual_away_goals": round(actual[role][1] / n, 6) if n else None,
        }
    return {
        "paired_comparison": result,
        "candidate_beats_active": bool(
            result["candidate"]["n"] and result["active"]["n"]
            and result["candidate"]["mean_deviance_improvement_vs_12m"] is not None
            and result["active"]["mean_deviance_improvement_vs_12m"] is not None
            and result["candidate"]["mean_deviance_improvement_vs_12m"]
                > result["active"]["mean_deviance_improvement_vs_12m"]
        ),
        "promotion_decision": "not_authorized",
    }


def run_shadow_cycle() -> dict[str, Any]:
    """Daily job: read Lambda fixtures, freeze predictions, then score finished snapshots."""
    read_connection = connect_lambda_read_only()
    try:
        history = _fetch_all(read_connection, HISTORY_SQL)
        upcoming = _fetch_all(read_connection, UPCOMING_SQL)
    finally:
        read_connection.rollback()
        read_connection.close()

    xg_source = os.environ.get("LAMBDA_SHADOW_XG_SOURCE", "asa")
    xg_weight = float(os.environ.get("LAMBDA_SHADOW_XG_WEIGHT", "0.5"))
    candidate_config = LambdaConfig(
        version=os.environ.get("LAMBDA_SHADOW_FORMULA_VERSION", f"mls-shadow-{xg_source}-xg-w{xg_weight:g}-p12-v1"),
        window=int(os.environ.get("LAMBDA_SHADOW_WINDOW", "20")),
        prior_matches=float(os.environ.get("LAMBDA_SHADOW_PRIOR_MATCHES", "12")),
    )
    feature_weights = {
        "altitude_difference": float(os.environ.get("LAMBDA_SHADOW_ALTITUDE_WEIGHT", "0")),
        "away_travel_distance": float(os.environ.get("LAMBDA_SHADOW_TRAVEL_WEIGHT", "0")),
        "rest_days_difference": float(os.environ.get("LAMBDA_SHADOW_REST_WEIGHT", "0")),
        "previous_match_red_card_advantage": float(os.environ.get("LAMBDA_SHADOW_RED_CARD_WEIGHT", "0")),
        "previous_match_penalty_advantage": float(os.environ.get("LAMBDA_SHADOW_PENALTY_WEIGHT", "0")),
        "known_absence_advantage": float(os.environ.get("LAMBDA_SHADOW_ABSENCE_WEIGHT", "0")),
    }
    predictions = build_shadow_predictions(history, upcoming, candidate_config,
                                            xg_source=xg_source, xg_weight=xg_weight,
                                            feature_weights=feature_weights)
    writer = connect_lambda_writer()
    try:
        with writer.cursor() as cursor:
            for item in predictions:
                cursor.execute(INSERT_SHADOW_SQL, (
                    item["fixture_id"], item["kickoff"], item["prediction_role"],
                    item["formula_version"], item["snapshot_at"], item["lambda_home"],
                    item["lambda_away"], item["baseline_home"], item["baseline_away"],
                    Json(item["report"]),
                ))
            cursor.execute(SCORE_SHADOW_SQL)
            scored_rows = cursor.rowcount
        writer.commit()
    except Exception:
        writer.rollback()
        raise
    finally:
        if not writer.closed:
            writer.close()
    return {
        "engine_id": "mls-daily-shadow",
        "status": "completed",
        "history_matches": len(history),
        "upcoming_fixtures": len(upcoming),
        "snapshots_proposed": len(predictions),
        "candidate_formula_version": candidate_config.version,
        "candidate_xg_source": xg_source,
        "candidate_xg_weight": xg_weight,
        "scored_rows_updated": scored_rows,
        "read_only_source": True,
        "write_target": "isolated_lambda.usa_mls.shadow_predictions",
        "snapshot_policy": "insert_only_immutable_until_match_result",
        "active_formula_changed": False,
        "promotion_decision": "not_authorized",
    }


def main() -> int:
    print(json.dumps(run_shadow_cycle(), ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
