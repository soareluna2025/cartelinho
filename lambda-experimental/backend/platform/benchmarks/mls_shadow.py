"""Daily, immutable shadow predictions and post-match scoring in the isolated Lambda DB."""
from __future__ import annotations

import json
import os
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from math import sqrt
from typing import Any, Iterable

from psycopg2.extras import Json

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG, LambdaConfig, _calculate_from_state, _day, _poisson_deviance,
    _team_id, calculate_fixture_lambda,
)
from backend.platform.benchmarks.mls_feature_candidates import (
    _adjust, _mixed_target, _opponent_strength_prediction, _shrink_history_to_league,
)
from backend.platform.benchmarks.mls_feature_data import add_derived_features
from backend.platform.db.lambda_database import connect_lambda_writer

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
WHERE m.league_id = 253 AND m.status_short IN ('FT', 'AET', 'PEN')
  AND m.match_date IS NOT NULL
ORDER BY m.match_date, m.fixture_id
"""
CALIBRATION_REPORT_SQL = """
SELECT result
FROM common.job_status
WHERE job_name = 'mls_calibration' AND status = 'success'
ORDER BY updated_at DESC
LIMIT 1
"""
UPCOMING_SQL = """
WITH team_matches AS (
    SELECT home_team_id AS team_id, match_date::date AS match_day
    FROM usa_mls.matches
    WHERE league_id = 253 AND status_short IN ('FT', 'AET', 'PEN')
      AND match_date IS NOT NULL
    UNION ALL
    SELECT away_team_id AS team_id, match_date::date AS match_day
    FROM usa_mls.matches
    WHERE league_id = 253 AND status_short IN ('FT', 'AET', 'PEN')
      AND match_date IS NOT NULL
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
    WHERE previous.league_id = m.league_id AND previous.status_short IN ('FT', 'AET', 'PEN')
      AND (previous.home_team_id = m.home_team_id OR previous.away_team_id = m.home_team_id)
      AND previous.match_date::date < m.match_date::date
    ORDER BY previous.match_date DESC, previous.fixture_id DESC LIMIT 1
) home_previous ON TRUE
LEFT JOIN LATERAL (
    SELECT previous.fixture_id FROM usa_mls.matches previous
    WHERE previous.league_id = m.league_id AND previous.status_short IN ('FT', 'AET', 'PEN')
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
  AND m.match_date > clock_timestamp()
ORDER BY m.match_date, m.fixture_id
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
  AND m.status_short IN ('FT', 'AET', 'PEN')
  AND m.home_goals IS NOT NULL AND m.away_goals IS NOT NULL
  AND p.actual_home_goals IS NULL
"""
SHADOW_SCORES_SQL = """
SELECT fixture_id, kickoff, prediction_role, formula_version,
       lambda_home, lambda_away, baseline_home, baseline_away,
       actual_home_goals, actual_away_goals
FROM usa_mls.shadow_predictions
WHERE formula_version IN (%s, %s)
  AND actual_home_goals IS NOT NULL AND actual_away_goals IS NOT NULL
ORDER BY kickoff, fixture_id, prediction_role
"""


def _fetch_all(connection, sql: str) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(sql)
        columns = [item[0] for item in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def select_shadow_configuration(calibration_report: dict[str, Any] | None) -> dict[str, Any]:
    """Read parameters selected on the prior season; never tune on current shadow outcomes."""
    defaults = {
        "xg_source": "asa", "xg_weight": 0.5,
        "opponent_decay": 0.90, "opponent_prior_matches": 8.0,
        "feature_weights": {}, "calibration_season": None,
        "selection_source": "safe_defaults_no_completed_calibration",
    }
    if not calibration_report:
        return defaults
    feature_report = calibration_report.get("feature_benchmark") or {}
    results = feature_report.get("results") or []
    if not results:
        return defaults
    latest = max(results, key=lambda item: int(item.get("season") or 0))
    features = latest.get("features") or {}
    eligibility = feature_report.get("eligibility_all_three_seasons") or {}
    xg_candidates = []
    for source, feature in (
        ("asa", "asa_xg_blend"),
        ("match_stats", "match_stats_xg_blend"),
        ("combined", "combined_xg_rating"),
    ):
        result = features.get(feature) or {}
        validation = result.get("validation") or {}
        selected = result.get("selected_parameter")
        all_seasons_eligible = (eligibility.get(feature) or {}).get("eligible_all_test_seasons")
        if (result.get("status") != "evaluated" or not result.get("eligible_in_test")
                or not all_seasons_eligible or selected is None):
            continue
        deviance = validation.get("model_poisson_deviance_per_match")
        if deviance is not None:
            xg_candidates.append((float(deviance), source, float(selected)))
    if xg_candidates:
        _, defaults["xg_source"], defaults["xg_weight"] = min(xg_candidates)
    e5_map = {
        "altitude_difference": "altitude_difference",
        "away_travel_distance": "away_travel_distance",
        "rest_days_difference": "rest_days_difference",
        "previous_match_red_card_advantage": "previous_match_red_card_advantage",
        "previous_match_penalty_advantage": "previous_match_penalty_advantage",
        "known_absence_advantage": "known_absence_advantage",
    }
    for key, feature in e5_map.items():
        result = features.get(feature) or {}
        all_seasons_eligible = (eligibility.get(feature) or {}).get("eligible_all_test_seasons")
        if result.get("status") == "evaluated" and result.get("eligible_in_test") and all_seasons_eligible:
            selected = result.get("selected_parameter")
            if selected is not None:
                defaults["feature_weights"][key] = float(selected)
    opponent_reports = feature_report.get("opponent_strength_results") or []
    if opponent_reports:
        opponent = max(opponent_reports, key=lambda item: int(item.get("season") or 0))
        selected = opponent.get("selected_parameters") or {}
        opponent_eligible = (eligibility.get("opponent_strength") or {}).get("eligible_all_test_seasons")
        if opponent.get("status") == "evaluated" and opponent.get("eligible_in_test") and opponent_eligible:
            defaults["opponent_decay"] = float(selected.get("decay", defaults["opponent_decay"]))
            defaults["opponent_prior_matches"] = float(
                selected.get("prior_matches", defaults["opponent_prior_matches"])
            )
    defaults["calibration_season"] = latest.get("season")
    defaults["selection_source"] = "latest_completed_prior-season_validation_with_test_gate"
    return defaults


def _apply_h2h_shrinkage(
    fixture: dict[str, Any],
    prior_rows: Iterable[dict[str, Any]],
    prediction: dict[str, Any],
    *,
    window_days: int = 730,
    half_life_days: float = 180.0,
    prior_matches: float = 12.0,
    max_weight: float = 0.35,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply a conservative, venue-specific H2H adjustment for shadow testing only."""
    fixture_day = _day(fixture)
    home, away = _team_id(fixture, "home"), _team_id(fixture, "away")
    if not fixture_day or not home or not away:
        return dict(prediction), {"matches": 0, "effective_matches": 0.0, "weight": 0.0}
    target_day = datetime.fromisoformat(fixture_day).date()
    cutoff = target_day - timedelta(days=window_days)
    weighted_home = weighted_away = weight_sum = 0.0
    count = 0
    for row in prior_rows:
        if _team_id(row, "home") != home or _team_id(row, "away") != away:
            continue
        day_text = _day(row)
        if not day_text:
            continue
        day = datetime.fromisoformat(day_text).date()
        if day < cutoff or day >= target_day:
            continue
        try:
            home_goals = float(row["home_goals"])
            away_goals = float(row["away_goals"])
        except (KeyError, TypeError, ValueError):
            continue
        age = max(0, (target_day - day).days)
        weight = 0.5 ** (age / max(half_life_days, 1.0))
        weighted_home += home_goals * weight
        weighted_away += away_goals * weight
        weight_sum += weight
        count += 1
    if count == 0 or weight_sum <= 0:
        return dict(prediction), {"matches": 0, "effective_matches": 0.0, "weight": 0.0}
    h2h_home = weighted_home / weight_sum
    h2h_away = weighted_away / weight_sum
    blend_weight = min(max_weight, weight_sum / (weight_sum + prior_matches))
    adjusted = dict(prediction)
    adjusted["lambda_home"] = (
        (1.0 - blend_weight) * float(prediction["lambda_home"])
        + blend_weight * h2h_home
    )
    adjusted["lambda_away"] = (
        (1.0 - blend_weight) * float(prediction["lambda_away"])
        + blend_weight * h2h_away
    )
    adjusted["lambda_total"] = adjusted["lambda_home"] + adjusted["lambda_away"]
    return adjusted, {
        "matches": count,
        "effective_matches": round(weight_sum, 4),
        "weight": round(blend_weight, 4),
        "home_goals_mean": round(h2h_home, 4),
        "away_goals_mean": round(h2h_away, 4),
        "window_days": window_days,
        "half_life_days": half_life_days,
    }


def build_shadow_predictions(
    history_rows: Iterable[dict[str, Any]],
    upcoming_rows: Iterable[dict[str, Any]],
    candidate_config: LambdaConfig,
    snapshot_at: datetime | None = None,
    xg_source: str = "asa",
    xg_weight: float = 0.5,
    feature_weights: dict[str, float] | None = None,
    opponent_decay: float = 0.90,
    opponent_prior_matches: float = 8.0,
) -> list[dict[str, Any]]:
    """Freeze active and goals+xG candidate Lambdas using only prior-day matches."""
    if xg_source not in ("asa", "match_stats", "combined"):
        raise ValueError("xg_source must be 'asa', 'match_stats' or 'combined'")
    home_key = (
        "asa_home_xg" if xg_source == "asa" else
        "match_stats_home_xg" if xg_source == "match_stats" else
        "combined_home_xg"
    )
    away_key = (
        "asa_away_xg" if xg_source == "asa" else
        "match_stats_away_xg" if xg_source == "match_stats" else
        "combined_away_xg"
    )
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
        kickoff_dt = kickoff if isinstance(kickoff, datetime) else datetime.fromisoformat(
            str(kickoff).replace("Z", "+00:00")
        )
        if kickoff_dt.tzinfo is None:
            kickoff_dt = kickoff_dt.replace(tzinfo=timezone.utc)
        if kickoff_dt <= timestamp:
            continue
        prior = [row for row in history if _day(row) < fixture_day]
        active = calculate_fixture_lambda(prior, fixture, ACTIVE_CONFIG)
        if active is None:
            continue
        mixed_history = defaultdict(lambda: deque(maxlen=candidate_config.window))
        totals = [0.0, 0.0, 0.0]
        mixed_rows = []
        previous_season = None
        for row in prior:
            season = int(row.get("season") or 0)
            if previous_season is not None and season != previous_season and totals[2]:
                _shrink_history_to_league(
                    mixed_history, totals[0] / totals[2], totals[1] / totals[2], 0.25
                )
            previous_season = season
            home, away = _team_id(row, "home"), _team_id(row, "away")
            if not home or not away:
                continue
            if xg_source == "combined":
                home_values = (row.get("match_stats_home_xg"), row.get("asa_home_xg"))
                away_values = (row.get("match_stats_away_xg"), row.get("asa_away_xg"))
                xg_home = sum(float(value) for value in home_values) / 2 if all(
                    value is not None for value in home_values
                ) else None
                xg_away = sum(float(value) for value in away_values) / 2 if all(
                    value is not None for value in away_values
                ) else None
            else:
                xg_home, xg_away = row.get(home_key), row.get(away_key)
            hg = _mixed_target(row["home_goals"], xg_home, xg_weight)
            ag = _mixed_target(row["away_goals"], xg_away, xg_weight)
            mixed_history[(home, "home_scored")].append(hg)
            mixed_history[(home, "home_conceded")].append(ag)
            mixed_history[(away, "away_scored")].append(ag)
            mixed_history[(away, "away_conceded")].append(hg)
            mixed_row = dict(row)
            mixed_row["home_goals"], mixed_row["away_goals"] = hg, ag
            mixed_rows.append(mixed_row)
            totals[0] += hg
            totals[1] += ag
            totals[2] += 1
        if totals[2] < 30:
            continue
        xg_rating = _calculate_from_state(
            fixture, mixed_history, totals[0] / totals[2], totals[1] / totals[2],
            candidate_config,
        )
        cutoff_day = (datetime.fromisoformat(fixture_day) - timedelta(days=730)).date()
        mixed_24m = [
            row for row in mixed_rows
            if datetime.fromisoformat(_day(row)).date() >= cutoff_day
        ]
        opponent_candidate = None
        if len(mixed_24m) >= 30:
            league_home = sum(float(row["home_goals"]) for row in mixed_24m) / len(mixed_24m)
            league_away = sum(float(row["away_goals"]) for row in mixed_24m) / len(mixed_24m)
            opponent_candidate = _opponent_strength_prediction(
                fixture, mixed_24m, league_home, league_away,
                opponent_decay, opponent_prior_matches,
            )
        # The shadow candidate combines E3 opponent adjustment with E4's
        # chronological mixed-target history; fall back to the E4 rating
        # while the rolling opponent sample is not yet sufficient.
        candidate = opponent_candidate or xg_rating
        if candidate is None:
            continue
        candidate, h2h_report = _apply_h2h_shrinkage(fixture, prior, candidate)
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
                    "calculation_basis": "all completed MLS goal matches before fixture day",
                    "xg_source": xg_source if role == "candidate" else None,
                    "xg_weight": xg_weight if role == "candidate" else None,
                    "feature_weights": (feature_weights or {}) if role == "candidate" else {},
                    "opponent_strength_adjusted": bool(opponent_candidate) if role == "candidate" else False,
                    "opponent_decay": opponent_decay if role == "candidate" else None,
                    "opponent_prior_matches": opponent_prior_matches if role == "candidate" else None,
                    "h2h": h2h_report if role == "candidate" else None,
                    "data_leakage": False,
                    "active_formula_changed": False,
                },
            })
    return output

def paired_shadow_metrics(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Score only fixtures with both active and candidate snapshots (paired sample)."""
    pairs: dict[tuple[Any, Any], dict[str, dict[str, Any]]] = {}
    for row in records:
        role = row.get("prediction_role")
        if role not in ("active", "candidate"):
            continue
        key = (row.get("fixture_id"), row.get("kickoff"))
        pairs.setdefault(key, {})[role] = row

    grouped: dict[str, list[float]] = {"active": [], "candidate": []}
    means = {"active": [0.0, 0.0], "candidate": [0.0, 0.0]}
    actual = {"active": [0.0, 0.0], "candidate": [0.0, 0.0]}
    for paired_rows in pairs.values():
        if "active" not in paired_rows or "candidate" not in paired_rows:
            continue
        for role, row in paired_rows.items():
            if row.get("actual_home_goals") is None or row.get("actual_away_goals") is None:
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
                    if n > 1 else None) if n else None
        margin = 1.96 * sqrt(variance / n) if variance is not None else None
        result[role] = {
            "n": n,
            "mean_deviance_improvement_vs_12m": round(mean, 6) if mean is not None else None,
            "ci95": [round(mean - margin, 6), round(mean + margin, 6)]
                if margin is not None else None,
            "mean_lambda_home": round(means[role][0] / n, 6) if n else None,
            "mean_lambda_away": round(means[role][1] / n, 6) if n else None,
            "mean_actual_home_goals": round(actual[role][0] / n, 6) if n else None,
            "mean_actual_away_goals": round(actual[role][1] / n, 6) if n else None,
        }
    return {
        "paired_fixtures": sum(1 for rows in pairs.values()
                               if "active" in rows and "candidate" in rows),
        "paired_comparison": result,
        "candidate_beats_active": bool(
            result["candidate"]["n"] and result["active"]["n"]
            and result["candidate"]["n"] == result["active"]["n"]
            and result["candidate"]["mean_deviance_improvement_vs_12m"] is not None
            and result["active"]["mean_deviance_improvement_vs_12m"] is not None
            and result["candidate"]["mean_deviance_improvement_vs_12m"]
                > result["active"]["mean_deviance_improvement_vs_12m"]
        ),
        "promotion_decision": "not_authorized",
    }


def run_shadow_cycle() -> dict[str, Any]:
    """Daily job: read Lambda fixtures, freeze predictions, then score finished snapshots."""
    # learning_job runs as lambda-sync and owns lambda-sync.pgpass. Reuse
    # that identity for reads, but force the source transaction read-only.
    read_connection = connect_lambda_writer()
    try:
        read_connection.set_session(readonly=True)
        history = _fetch_all(read_connection, HISTORY_SQL)
        upcoming = _fetch_all(read_connection, UPCOMING_SQL)
        calibration_rows = _fetch_all(read_connection, CALIBRATION_REPORT_SQL)
    finally:
        read_connection.rollback()
        read_connection.close()
    calibration_report = calibration_rows[0].get("result") if calibration_rows else None
    if isinstance(calibration_report, str):
        calibration_report = json.loads(calibration_report)
    selected = select_shadow_configuration(calibration_report)
    xg_source = os.environ.get("LAMBDA_SHADOW_XG_SOURCE", selected["xg_source"])
    xg_weight = float(os.environ.get("LAMBDA_SHADOW_XG_WEIGHT", str(selected["xg_weight"])))
    opponent_decay = float(os.environ.get("LAMBDA_SHADOW_OPPONENT_DECAY", str(selected["opponent_decay"])))
    opponent_prior = float(os.environ.get("LAMBDA_SHADOW_OPPONENT_PRIOR", str(selected["opponent_prior_matches"])))
    feature_env = {
        "altitude_difference": "LAMBDA_SHADOW_ALTITUDE_WEIGHT",
        "away_travel_distance": "LAMBDA_SHADOW_TRAVEL_WEIGHT",
        "rest_days_difference": "LAMBDA_SHADOW_REST_WEIGHT",
        "previous_match_red_card_advantage": "LAMBDA_SHADOW_RED_CARD_WEIGHT",
        "previous_match_penalty_advantage": "LAMBDA_SHADOW_PENALTY_WEIGHT",
        "known_absence_advantage": "LAMBDA_SHADOW_ABSENCE_WEIGHT",
    }
    feature_weights = {
        feature: float(os.environ.get(env_name, str(selected["feature_weights"].get(feature, 0))))
        for feature, env_name in feature_env.items()
    }
    candidate_window = int(os.environ.get("LAMBDA_SHADOW_WINDOW", "20"))
    e5_tag = ",".join(
        f"{feature}:{weight:g}" for feature, weight in sorted(feature_weights.items()) if weight
    ) or "none"
    candidate_version = os.environ.get(
        "LAMBDA_SHADOW_FORMULA_VERSION",
        f"mls-shadow-{xg_source}-xg-w{xg_weight:g}-e3-d{opponent_decay:g}-p{opponent_prior:g}-w{candidate_window}-e5-{e5_tag}-v1",
    )
    candidate_config = LambdaConfig(
        version=candidate_version, window=candidate_window,
        prior_matches=opponent_prior,
    )
    predictions = build_shadow_predictions(
        history, upcoming, candidate_config, xg_source=xg_source,
        xg_weight=xg_weight, feature_weights=feature_weights,
        opponent_decay=opponent_decay, opponent_prior_matches=opponent_prior,
    )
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
            cursor.execute(SHADOW_SCORES_SQL, (ACTIVE_CONFIG.version, candidate_config.version))
            scored_records = [
                dict(zip([column[0] for column in cursor.description], row))
                for row in cursor.fetchall()
            ]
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
        "candidate_opponent_decay": opponent_decay,
        "candidate_opponent_prior_matches": opponent_prior,
        "calibration_season": selected["calibration_season"],
        "parameter_selection_source": selected["selection_source"],
        "candidate_feature_weights": feature_weights,
        "scored_rows_updated": scored_rows,
        "scored_metrics": paired_shadow_metrics(scored_records),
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
