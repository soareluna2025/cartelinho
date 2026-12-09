"""Chronological, isolated feature experiments for the MLS Lambda formula.

Every feature is tuned on the season immediately before its test season. Each
xG source is tested separately. Results are experimental only; the active
engine is never changed by this module.
"""
from __future__ import annotations

import json
from collections import defaultdict, deque
from datetime import date, timedelta
from math import exp, log
from typing import Any, Callable

from psycopg2.extras import Json

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG,
    LambdaConfig,
    _calculate_from_state,
    _day,
    _poisson_deviance,
    _team_id,
)
from backend.platform.benchmarks.mls_chronological import (
    MIN_VALIDATION_MATCHES,
    TEST_SEASONS,
    _Baseline,
    _append_state,
    _iter_day_batches,
    _metrics,
    evaluate_season,
)
from backend.platform.benchmarks.mls_feature_data import (
    add_derived_features,
    database_feature_rows,
    feature_availability_report,
)
from backend.platform.db.lambda_database import connect_lambda_writer

FEATURE_CANDIDATES = {
    "recency_weighted_goals": (1.0, 0.95, 0.90),
    "match_stats_xg_blend": (0.0, 0.25, 0.50, 0.75),
    "asa_xg_blend": (0.0, 0.25, 0.50, 0.75),
    "combined_xg_rating": (0.0, 0.25, 0.50, 0.75),
    "incremental_home_advantage": (-0.05, 0.0, 0.05),
    "altitude_difference": (-0.05, 0.0, 0.05),
    "away_travel_distance": (-0.05, 0.0, 0.05),
    "rest_days_difference": (-0.05, 0.0, 0.05),
    "previous_match_red_card_advantage": (-0.05, 0.0, 0.05),
    "previous_match_penalty_advantage": (-0.05, 0.0, 0.05),
    "known_absence_advantage": (-0.05, 0.0, 0.05),
}
OPPONENT_STRENGTH_CANDIDATES = {
    "decay": (1.0, 0.95, 0.90),
    "prior_matches": (4.0, 8.0, 12.0),
}

def _xg_config(base_config: LambdaConfig) -> LambdaConfig:
    return LambdaConfig(
        version=f"{base_config.version}-xg",
        window=base_config.window,
        prior_matches=base_config.prior_matches,
    )


def _weighted_rate(history, team: str, venue: str, league_average: float,
                   prior: float, decay: float) -> tuple[float, int]:
    values = list(history[(team, venue)])
    count = len(values)
    if not count:
        return league_average, 0
    weights = [decay ** (count - index - 1) for index in range(count)]
    weight_total = sum(weights)
    weighted_total = sum(value * weight for value, weight in zip(values, weights))
    return (weighted_total + prior * league_average) / (weight_total + prior), count


def _calculate_recency_prediction(row, history, league_home, league_away, decay, base_config):
    home, away = _team_id(row, "home"), _team_id(row, "away")
    if not home or not away:
        return None
    home_attack, home_n = _weighted_rate(
        history, home, "home_scored", league_home, base_config.prior_matches, decay
    )
    home_defence, home_d_n = _weighted_rate(
        history, home, "home_conceded", league_away, base_config.prior_matches, decay
    )
    away_attack, away_n = _weighted_rate(
        history, away, "away_scored", league_away, base_config.prior_matches, decay
    )
    away_defence, away_d_n = _weighted_rate(
        history, away, "away_conceded", league_home, base_config.prior_matches, decay
    )
    if min(home_n, home_d_n, away_n, away_d_n) < 3:
        return None
    return {
        "lambda_home": max(1e-9, league_home
            * (home_attack / max(league_home, 1e-9))
            * (away_defence / max(league_home, 1e-9))),
        "lambda_away": max(1e-9, league_away
            * (away_attack / max(league_away, 1e-9))
            * (home_defence / max(league_away, 1e-9))),
    }


def _blend(base: dict[str, float], xg: dict[str, Any] | None, weight: float):
    if xg is None:
        return None
    return {
        "lambda_home": (1.0 - weight) * base["lambda_home"] + weight * xg["lambda_home"],
        "lambda_away": (1.0 - weight) * base["lambda_away"] + weight * xg["lambda_away"],
    }


def _bounded_exp(value: float) -> float:
    return exp(max(-2.0, min(2.0, value)))


def _adjust(base: dict[str, float], feature: str, value: float, weight: float):
    if feature == "incremental_home_advantage":
        effect = weight
        home_factor, away_factor = _bounded_exp(effect), _bounded_exp(-effect)
    elif feature == "altitude_difference":
        effect = weight * value / 1000.0
        home_factor, away_factor = _bounded_exp(effect), _bounded_exp(-effect)
    elif feature == "away_travel_distance":
        effect = weight * value / 1000.0
        home_factor, away_factor = 1.0, _bounded_exp(-effect)
    elif feature == "rest_days_difference":
        effect = weight * value / 7.0
        home_factor, away_factor = _bounded_exp(effect), _bounded_exp(-effect)
    elif feature in ("previous_match_red_card_advantage", "previous_match_penalty_advantage"):
        effect = weight * value
        home_factor, away_factor = _bounded_exp(effect), _bounded_exp(-effect)
    elif feature == "known_absence_advantage":
        effect = -weight * value
        home_factor, away_factor = _bounded_exp(effect), _bounded_exp(-effect)
    else:
        raise ValueError(f"Unknown feature adjustment: {feature}")
    return {
        "lambda_home": max(1e-9, base["lambda_home"] * home_factor),
        "lambda_away": max(1e-9, base["lambda_away"] * away_factor),
    }


def _new_stats() -> dict[str, float | int]:
    return {
        "validation_model_sum": 0.0, "validation_baseline_sum": 0.0,
        "validation_matches": 0, "validation_active_sum": 0.0,
        "test_model_sum": 0.0, "test_baseline_sum": 0.0,
        "test_active_sum": 0.0, "test_matches": 0,
        "validation_paired_differences": [], "test_paired_differences": [],
        "validation_lambda_home_sum": 0.0, "validation_lambda_away_sum": 0.0,
        "test_lambda_home_sum": 0.0, "test_lambda_away_sum": 0.0,
        "validation_actual_home_sum": 0.0, "validation_actual_away_sum": 0.0,
        "test_actual_home_sum": 0.0, "test_actual_away_sum": 0.0,
    }


def _record(stats: dict[str, Any], prediction: dict[str, float] | None,
            active_prediction: dict[str, float], row: dict[str, Any],
            baseline: tuple[float, float] | None, phase: str) -> None:
    if prediction is None or active_prediction is None or baseline is None:
        return
    actual_home, actual_away = int(row["home_goals"]), int(row["away_goals"])
    model_deviance = (
        _poisson_deviance(actual_home, prediction["lambda_home"])
        + _poisson_deviance(actual_away, prediction["lambda_away"])
    )
    active_deviance = (
        _poisson_deviance(actual_home, active_prediction["lambda_home"])
        + _poisson_deviance(actual_away, active_prediction["lambda_away"])
    )
    baseline_deviance = (
        _poisson_deviance(actual_home, baseline[0])
        + _poisson_deviance(actual_away, baseline[1])
    )
    stats[f"{phase}_model_sum"] += model_deviance
    stats[f"{phase}_active_sum"] += active_deviance
    stats[f"{phase}_baseline_sum"] += baseline_deviance
    stats[f"{phase}_matches"] += 1
    stats[f"{phase}_paired_differences"].append(baseline_deviance - model_deviance)
    stats[f"{phase}_lambda_home_sum"] += float(prediction["lambda_home"])
    stats[f"{phase}_lambda_away_sum"] += float(prediction["lambda_away"])
    stats[f"{phase}_actual_home_sum"] += actual_home
    stats[f"{phase}_actual_away_sum"] += actual_away



def _mixed_target(goals: Any, xg: Any, weight: float) -> float:
    """Blend a single observed goal target with xG; missing xG falls back to goals."""
    actual = float(goals)
    if xg is None:
        return actual
    try:
        expected = float(xg)
    except (TypeError, ValueError):
        return actual
    if expected < 0:
        return actual
    return (1.0 - float(weight)) * actual + float(weight) * expected


def _append_mixed_target(history, batch, weight: float, home_key: str, away_key: str) -> None:
    """Append mixed targets to the same venue-specific rating history as goals."""
    for row in batch:
        home, away = _team_id(row, "home"), _team_id(row, "away")
        if not home or not away:
            continue
        hg = _mixed_target(row["home_goals"], row.get(home_key), weight)
        ag = _mixed_target(row["away_goals"], row.get(away_key), weight)
        history[(home, "home_scored")].append(hg)
        history[(home, "home_conceded")].append(ag)
        history[(away, "away_scored")].append(ag)
        history[(away, "away_conceded")].append(hg)


def _shrink_history_to_league(history, league_home: float, league_away: float,
                               strength: float = 0.25) -> None:
    """Shrink carried team observations toward venue-specific league means at season change."""
    for (team, venue), values in history.items():
        mean = league_home if venue in ("home_scored", "away_conceded") else league_away
        if values:
            history[(team, venue)] = deque(
                (mean + (float(value) - mean) * (1.0 - strength) for value in values),
                maxlen=values.maxlen,
            )


def _append_xg(history, totals: list[float], batch: list[dict[str, Any]],
               home_key: str, away_key: str) -> None:
    for row in batch:
        home_xg, away_xg = row.get(home_key), row.get(away_key)
        if home_xg is None or away_xg is None:
            continue
        try:
            home_xg, away_xg = float(home_xg), float(away_xg)
        except (TypeError, ValueError):
            continue
        if home_xg < 0 or away_xg < 0:
            continue
        home, away = _team_id(row, "home"), _team_id(row, "away")
        if not home or not away:
            continue
        history[(home, "home_scored")].append(home_xg)
        history[(home, "home_conceded")].append(away_xg)
        history[(away, "away_scored")].append(away_xg)
        history[(away, "away_conceded")].append(home_xg)
        totals[0] += home_xg
        totals[1] += away_xg
        totals[2] += 1


def _xg_prediction(row, history, totals, xg_config):
    count = int(totals[2])
    if count < 30:
        return None
    return _calculate_from_state(
        row, history, totals[0] / count, totals[1] / count, xg_config
    )


def _feature_is_available(feature: str, row: dict[str, Any]) -> bool:
    if feature in ("recency_weighted_goals", "incremental_home_advantage"):
        return True
    keys = {
        "match_stats_xg_blend": ("match_stats_home_xg", "match_stats_away_xg"),
        "asa_xg_blend": ("asa_home_xg", "asa_away_xg"),
        "altitude_difference": ("altitude_difference_m",),
        "away_travel_distance": ("away_travel_km",),
        "rest_days_difference": ("rest_difference_days",),
        "previous_match_red_card_advantage": ("previous_match_red_card_advantage",),
        "previous_match_penalty_advantage": ("previous_match_penalty_advantage",),
        "known_absence_advantage": ("known_absence_advantage",),
    }
    if feature == "combined_xg_rating":
        return all(row.get(key) is not None for key in (
            "match_stats_home_xg", "match_stats_away_xg",
            "asa_home_xg", "asa_away_xg",
        ))
    required = keys.get(feature, ())
    return bool(required) and all(row.get(key) is not None for key in required)


def _candidate_prediction(feature: str, parameter: float, row: dict[str, Any],
                          base: dict[str, float], recency_predictions: dict[float, Any],
                          match_stats_prediction: dict[str, Any] | None,
                          asa_prediction: dict[str, Any] | None):
    if feature == "recency_weighted_goals":
        return recency_predictions.get(parameter)
    if feature == "match_stats_xg_blend":
        return _blend(base, match_stats_prediction, parameter)
    if feature == "asa_xg_blend":
        return _blend(base, asa_prediction, parameter)
    feature_values = {
        "incremental_home_advantage": 1.0,
        "altitude_difference": row.get("altitude_difference_m"),
        "away_travel_distance": row.get("away_travel_km"),
        "rest_days_difference": row.get("rest_difference_days"),
        "previous_match_red_card_advantage": row.get("previous_match_red_card_advantage"),
        "previous_match_penalty_advantage": row.get("previous_match_penalty_advantage"),
        "known_absence_advantage": row.get("known_absence_advantage"),
    }
    value = feature_values.get(feature)
    if value is None:
        return base
    return _adjust(base, feature, float(value), parameter)


def _is_incremental_parameter(feature: str, parameter: float) -> bool:
    if feature == "recency_weighted_goals":
        return parameter < 1.0
    return parameter != 0.0


def _metric_for(stats: dict[str, Any], phase: str) -> dict[str, Any]:
    metrics = _metrics(
        stats[f"{phase}_model_sum"],
        stats[f"{phase}_baseline_sum"],
        stats[f"{phase}_matches"],
    )
    count = stats[f"{phase}_matches"]
    active = stats[f"{phase}_active_sum"] / count if count else None
    candidate = metrics["model_poisson_deviance_per_match"]
    improvement = (
        (active - candidate) / active * 100.0
        if active is not None and candidate is not None and active > 0 else None
    )
    metrics["active_formula_deviance_per_match"] = round(active, 6) if active is not None else None
    metrics["improvement_vs_active_formula_pct"] = round(improvement, 3) if improvement is not None else None
    differences = stats.get(f"{phase}_paired_differences", [])
    if differences:
        mean_difference = sum(differences) / len(differences)
        variance = (sum((value - mean_difference) ** 2 for value in differences)
                    / (len(differences) - 1)) if len(differences) > 1 else None
        margin = 1.96 * (variance / len(differences)) ** 0.5 if variance is not None else None
        metrics["deviance_improvement_vs_12m_baseline"] = round(mean_difference, 6)
        metrics["deviance_improvement_ci95"] = (
            [round(mean_difference - margin, 6), round(mean_difference + margin, 6)]
            if margin is not None else None
        )
        metrics["mean_lambda_home"] = round(stats[f"{phase}_lambda_home_sum"] / len(differences), 6)
        metrics["mean_lambda_away"] = round(stats[f"{phase}_lambda_away_sum"] / len(differences), 6)
        metrics["mean_actual_home_goals"] = round(stats[f"{phase}_actual_home_sum"] / len(differences), 6)
        metrics["mean_actual_away_goals"] = round(stats[f"{phase}_actual_away_sum"] / len(differences), 6)
    else:
        metrics["deviance_improvement_vs_12m_baseline"] = None
        metrics["deviance_improvement_ci95"] = None
        metrics["mean_lambda_home"] = metrics["mean_lambda_away"] = None
        metrics["mean_actual_home_goals"] = metrics["mean_actual_away_goals"] = None
    return metrics


def _fit_opponent_strength(rows, league_home: float, league_away: float,
                            decay: float, prior_matches: float,
                            iterations: int = 12):
    """Fit pre-match attack/defence ratings from prior 12-month matches only."""
    if len(rows) < 30:
        return None
    attack = defaultdict(lambda: 1.0)
    defence = defaultdict(lambda: 1.0)
    weights = [decay ** (len(rows) - index - 1) for index in range(len(rows))]
    for _ in range(iterations):
        attack_num, attack_den = defaultdict(float), defaultdict(float)
        defence_num, defence_den = defaultdict(float), defaultdict(float)
        for row, weight in zip(rows, weights):
            home, away = _team_id(row, "home"), _team_id(row, "away")
            if not home or not away:
                continue
            hg, ag = float(row["home_goals"]), float(row["away_goals"])
            attack_num[home] += weight * hg
            attack_den[home] += weight * league_home * defence[away]
            attack_num[away] += weight * ag
            attack_den[away] += weight * league_away * defence[home]
            defence_num[away] += weight * hg
            defence_den[away] += weight * league_home * attack[home]
            defence_num[home] += weight * ag
            defence_den[home] += weight * league_away * attack[away]
        teams = set(attack_num) | set(defence_num)
        next_attack, next_defence = {}, {}
        for team in teams:
            next_attack[team] = (attack_num[team] + prior_matches) / max(
                attack_den[team] + prior_matches, 1e-9
            )
            next_defence[team] = (defence_num[team] + prior_matches) / max(
                defence_den[team] + prior_matches, 1e-9
            )
        # Fix the multiplicative scale without changing relative team strength.
        if next_attack:
            scale = exp(sum(log(max(value, 1e-9)) for value in next_attack.values()) / len(next_attack))
            next_attack = {team: value / scale for team, value in next_attack.items()}
        if next_defence:
            scale = exp(sum(log(max(value, 1e-9)) for value in next_defence.values()) / len(next_defence))
            next_defence = {team: value / scale for team, value in next_defence.items()}
        attack.update(next_attack)
        defence.update(next_defence)
    return dict(attack), dict(defence)


def _opponent_strength_prediction(row, rows_before, league_home, league_away,
                                  decay, prior_matches):
    ratings = _fit_opponent_strength(
        rows_before, league_home, league_away, decay, prior_matches
    )
    if ratings is None:
        return None
    attack, defence = ratings
    home, away = _team_id(row, "home"), _team_id(row, "away")
    if not home or not away:
        return None
    return {
        "lambda_home": max(1e-9, league_home * attack.get(home, 1.0) * defence.get(away, 1.0)),
        "lambda_away": max(1e-9, league_away * attack.get(away, 1.0) * defence.get(home, 1.0)),
    }


def evaluate_opponent_strength_season(row_factory, test_season: int):
    """Tune recency/prior on t-1, then evaluate on t using only prior 12m data."""
    validation_season = test_season - 1
    baseline = _Baseline()
    history_rows = deque()
    all_history = defaultdict(lambda: deque(maxlen=ACTIVE_CONFIG.window))
    all_totals = [0.0, 0.0, 0.0]
    stats = {
        (decay, prior): _new_stats()
        for decay in OPPONENT_STRENGTH_CANDIDATES["decay"]
        for prior in OPPONENT_STRENGTH_CANDIDATES["prior_matches"]
    }
    training_cutoff = evaluation_start = evaluation_end = None
    validation_rows = test_rows = 0
    feature_availability = {
        feature: {"validation": 0, "test": 0}
        for feature in FEATURE_CANDIDATES
    }
    previous_season = None

    for batch in _iter_day_batches(row_factory(test_season), test_season):
        season = int(batch[0]["season"])
        day_text = _day(batch[0])
        day = date.fromisoformat(day_text)
        baseline.trim(day)
        cutoff = day - timedelta(days=365)
        while history_rows and date.fromisoformat(_day(history_rows[0])) < cutoff:
            history_rows.popleft()
        league_average = baseline.averages()
        phase = "validation" if season == validation_season else (
            "test" if season == test_season else None
        )
        if phase == "validation":
            training_cutoff = day_text
            validation_rows += len(batch)
        elif season < validation_season:
            training_cutoff = day_text
        elif phase == "test":
            test_rows += len(batch)
            evaluation_start = evaluation_start or day_text
            evaluation_end = day_text

        if phase and league_average and int(all_totals[2]) >= 30:
            all_home = all_totals[0] / all_totals[2]
            all_away = all_totals[1] / all_totals[2]
            predictions = {
                key: {
                    str(row.get("fixture_id")): _opponent_strength_prediction(
                        row, list(history_rows), league_average[0], league_average[1],
                        key[0], key[1],
                    )
                    for row in batch
                }
                for key in stats
            }
            for row in batch:
                active = _calculate_from_state(
                    row, all_history, all_home, all_away, ACTIVE_CONFIG
                )
                if active is None:
                    continue
                for key, candidate_stats in stats.items():
                    prediction = predictions[key].get(str(row.get("fixture_id")))
                    # Keep every E3 candidate on the same fixtures; before enough
                    # 12-month opponent history exists, use the active prediction.
                    _record(candidate_stats, prediction or active, active, row, league_average, phase)

        for row in batch:
            history_rows.append(dict(row))
        _append_state_for_feature_engine(all_history, batch, all_totals)
        baseline.append(batch, day)

    candidates = []
    eligible = []
    for (decay, prior), candidate_stats in stats.items():
        validation = _metric_for(candidate_stats, "validation")
        test = _metric_for(candidate_stats, "test")
        item = {"decay": decay, "prior_matches": prior,
                "validation": validation, "test": test}
        candidates.append(item)
        if (validation["evaluated_matches"] >= MIN_VALIDATION_MATCHES
            and validation["improvement_vs_12m_baseline_pct"] is not None
            and validation["improvement_vs_12m_baseline_pct"] > 0
            and validation["improvement_vs_active_formula_pct"] is not None
            and validation["improvement_vs_active_formula_pct"] > 0):
            eligible.append(item)
    eligible.sort(key=lambda item: (
        item["validation"]["improvement_vs_12m_baseline_pct"],
        -item["prior_matches"], item["decay"]
    ), reverse=True)
    selected = eligible[0] if eligible else None
    selected_test = selected["test"] if selected else None
    test_eligible = bool(
        selected_test and selected_test["evaluated_matches"] >= MIN_VALIDATION_MATCHES
        and selected_test["improvement_vs_12m_baseline_pct"] is not None
        and selected_test["improvement_vs_12m_baseline_pct"] > 0
        and selected_test["improvement_vs_active_formula_pct"] is not None
        and selected_test["improvement_vs_active_formula_pct"] > 0
    )
    return {
        "season": test_season, "validation_season": validation_season,
        "status": "evaluated" if test_rows else "insufficient_test_data",
        "training_cutoff": training_cutoff, "evaluation_start": evaluation_start,
        "evaluation_end": evaluation_end, "source_rows_in_validation_season": validation_rows,
        "source_rows_in_test_season": test_rows, "candidates": candidates,
        "selected_parameters": (
            {"decay": selected["decay"], "prior_matches": selected["prior_matches"]}
            if selected else None
        ),
        "validation": selected["validation"] if selected else None,
        "test": selected_test, "eligible_in_test": test_eligible,
        "data_leakage": False, "league_base": "12_months_home_and_away_separately",
        "active_formula_changed": False, "formula_approval_required_before_promotion": True,
    }


def evaluate_feature_season(row_factory: Callable[[int], Any],
                            test_season: int,
                            base_config: LambdaConfig = ACTIVE_CONFIG) -> dict[str, Any]:
    """Tune each feature on t-1 only, then test the selected value on t."""
    validation_season = test_season - 1
    goal_history = defaultdict(lambda: deque(maxlen=base_config.window))
    goal_totals = [0.0, 0.0, 0.0]
    mixed_sources = {
        "match_stats": ("match_stats_home_xg", "match_stats_away_xg"),
        "asa": ("asa_home_xg", "asa_away_xg"),
        "combined": ("combined_home_xg", "combined_away_xg"),
    }
    mixed_weights = FEATURE_CANDIDATES["match_stats_xg_blend"]
    mixed_histories = {
        (source, weight): defaultdict(lambda: deque(maxlen=base_config.window))
        for source in mixed_sources for weight in mixed_weights
    }
    mixed_totals = {(source, weight): [0.0, 0.0, 0.0]
                    for source in mixed_sources for weight in mixed_weights}
    candidate_stats = {
        feature: {parameter: _new_stats() for parameter in parameters}
        for feature, parameters in FEATURE_CANDIDATES.items()
    }
    baseline = _Baseline()
    training_cutoff = None
    evaluation_start = None
    evaluation_end = None
    validation_rows = test_rows = 0
    feature_availability = {
        feature: {"validation": 0, "test": 0}
        for feature in FEATURE_CANDIDATES
    }
    previous_season = None

    for batch in _iter_day_batches(row_factory(test_season), test_season):
        season = int(batch[0]["season"])
        day_text = _day(batch[0])
        day = date.fromisoformat(day_text)
        baseline.trim(day)
        baseline_average = baseline.averages()
        if previous_season is not None and season != previous_season and baseline_average:
            for history in mixed_histories.values():
                _shrink_history_to_league(history, baseline_average[0], baseline_average[1])
        previous_season = season
        phase = "validation" if season == validation_season else (
            "test" if season == test_season else None
        )
        if phase == "validation":
            # Feature parameters are selected on the complete prior season;
            # persist its final match date as the training cutoff.
            training_cutoff = day_text
            validation_rows += len(batch)
        elif season < validation_season:
            training_cutoff = day_text
        elif phase == "test":
            test_rows += len(batch)
            evaluation_start = evaluation_start or day_text
            evaluation_end = day_text

        if phase is not None and baseline_average is not None and int(goal_totals[2]) >= 30:
            league_home, league_away = baseline_average
            active_home = goal_totals[0] / goal_totals[2]
            active_away = goal_totals[1] / goal_totals[2]
            for source_row in batch:
                row = add_derived_features(source_row)
                for feature in FEATURE_CANDIDATES:
                    if _feature_is_available(feature, row):
                        feature_availability[feature][phase] += 1
                base = _calculate_from_state(
                    row, goal_history, league_home, league_away, base_config
                )
                active = _calculate_from_state(
                    row, goal_history, active_home, active_away, ACTIVE_CONFIG
                )
                if base is None or active is None:
                    continue
                recency_predictions = {
                    decay: _calculate_recency_prediction(
                        row, goal_history, league_home, league_away, decay, base_config
                    )
                    for decay in FEATURE_CANDIDATES["recency_weighted_goals"]
                }
                mixed_predictions = {}
                for source in mixed_sources:
                    feature = "match_stats_xg_blend" if source == "match_stats" else "asa_xg_blend"
                    if source == "combined":
                        feature = "combined_xg_rating"
                    for weight in mixed_weights:
                        history = mixed_histories[(source, weight)]
                        totals = mixed_totals[(source, weight)]
                        count = int(totals[2])
                        if count >= 30:
                            mixed_home, mixed_away = totals[0] / count, totals[1] / count
                            mixed_predictions[(feature, weight)] = _calculate_from_state(
                                row, history, mixed_home, mixed_away, base_config
                            )
                for feature, parameters in FEATURE_CANDIDATES.items():
                    for parameter in parameters:
                        if feature in ("match_stats_xg_blend", "asa_xg_blend", "combined_xg_rating"):
                            prediction = mixed_predictions.get((feature, parameter))
                        else:
                            prediction = _candidate_prediction(
                                feature, parameter, row, base, recency_predictions,
                                None, None,
                            )
                        _record(
                            candidate_stats[feature][parameter],
                            prediction, active, row, baseline_average, phase,
                        )

        _append_state_for_feature_engine(goal_history, batch, goal_totals)
        # Combined source is an equal-weight mean only when both providers
        # report both sides; no source is imputed from the other provider.
        combined_batch = []
        for source_row in batch:
            item = dict(source_row)
            pairs = (
                (item.get("match_stats_home_xg"), item.get("asa_home_xg")),
                (item.get("match_stats_away_xg"), item.get("asa_away_xg")),
            )
            item["combined_home_xg"] = (
                sum(float(value) for value in pairs[0]) / 2
                if all(value is not None for value in pairs[0]) else None
            )
            item["combined_away_xg"] = (
                sum(float(value) for value in pairs[1]) / 2
                if all(value is not None for value in pairs[1]) else None
            )
            combined_batch.append(item)
        for source, (home_key, away_key) in mixed_sources.items():
            source_batch = combined_batch if source == "combined" else batch
            for weight in mixed_weights:
                _append_mixed_target(
                    mixed_histories[(source, weight)], source_batch, weight,
                    home_key, away_key,
                )
                totals = mixed_totals[(source, weight)]
                for item in source_batch:
                    home, away = _team_id(item, "home"), _team_id(item, "away")
                    if not home or not away:
                        continue
                    hg = _mixed_target(item["home_goals"], item.get(home_key), weight)
                    ag = _mixed_target(item["away_goals"], item.get(away_key), weight)
                    totals[0] += hg
                    totals[1] += ag
                    totals[2] += 1
        baseline.append(batch, day)

    features = {}
    for feature, parameters in FEATURE_CANDIDATES.items():
        reports = []
        eligible = []
        validation_feature_matches = feature_availability[feature]["validation"]
        test_feature_matches = feature_availability[feature]["test"]
        for parameter in parameters:
            stats = candidate_stats[feature][parameter]
            validation = _metric_for(stats, "validation")
            test = _metric_for(stats, "test")
            reports.append({
                "parameter": parameter,
                "incremental_parameter": _is_incremental_parameter(feature, parameter),
                "validation": validation,
                "test": test,
            })
            improvement = validation["improvement_vs_12m_baseline_pct"]
            active_improvement = validation["improvement_vs_active_formula_pct"]
            if (
                _is_incremental_parameter(feature, parameter)
                and validation["evaluated_matches"] >= MIN_VALIDATION_MATCHES
                and improvement is not None and improvement > 0
                and active_improvement is not None and active_improvement > 0
            ):
                eligible.append((improvement, parameter))
        if validation_feature_matches < MIN_VALIDATION_MATCHES:
            features[feature] = {
                "status": "insufficient_validation_feature_coverage",
                "selected_parameter": None,
                "validation": None,
                "test": None,
                "eligible_in_test": False,
                "validation_feature_matches": validation_feature_matches,
                "test_feature_matches": test_feature_matches,
                "candidates": reports,
            }
            continue
        if not eligible:
            features[feature] = {
                "status": "no_candidate_beats_validation_baseline",
                "selected_parameter": None,
                "validation": None,
                "test": None,
                "eligible_in_test": False,
                "validation_feature_matches": validation_feature_matches,
                "test_feature_matches": test_feature_matches,
                "candidates": reports,
            }
            continue
        eligible.sort(key=lambda item: (item[0], -abs(item[1])), reverse=True)
        selected_parameter = eligible[0][1]
        selected_report = next(item for item in reports if item["parameter"] == selected_parameter)
        test_metrics = selected_report["test"]
        test_eligible = (
            test_metrics["evaluated_matches"] >= MIN_VALIDATION_MATCHES
            and test_metrics["improvement_vs_12m_baseline_pct"] is not None
            and test_metrics["improvement_vs_12m_baseline_pct"] > 0
            and test_metrics["improvement_vs_active_formula_pct"] is not None
            and test_metrics["improvement_vs_active_formula_pct"] > 0
        )
        features[feature] = {
            "status": "evaluated" if test_metrics["evaluated_matches"] else "insufficient_test_feature_data",
            "selected_parameter": selected_parameter,
            "validation": selected_report["validation"],
            "test": test_metrics,
            "eligible_in_test": bool(test_eligible),
            "validation_feature_matches": validation_feature_matches,
            "test_feature_matches": test_feature_matches,
            "selection_rule": "best_positive_validation_improvement_only",
            "candidates": reports,
        }

    return {
        "season": test_season,
        "validation_season": validation_season,
        "status": "evaluated" if test_rows else "insufficient_test_data",
        "training_cutoff": training_cutoff,
        "evaluation_start": evaluation_start,
        "evaluation_end": evaluation_end,
        "source_rows_in_validation_season": validation_rows,
        "source_rows_in_test_season": test_rows,
        "comparison_formula_version": ACTIVE_CONFIG.version,
        "base_parameters": {
            "formula_version": base_config.version,
            "window": base_config.window,
            "prior_matches": base_config.prior_matches,
        },
        "features": features,
        "xg_target_method": "chronological_goals_xg_mixed_rating_per_source_and_weight",
        "xg_sources": ["match_stats_xg", "asa_xg", "combined_equal_weight_when_both_complete"],
        "xg_missing_policy": "goals_only_for_that_observation",
        "opponent_strength": "separately_evaluated_chronological_attack_defence_adjustment",
        "small_sample_control": "active_prior_and_minimum_three_samples",
        "data_leakage": False,
        "active_formula_changed": False,
        "formula_approval_required_before_promotion": True,
    }


def _append_state_for_feature_engine(history, batch, totals) -> None:
    for row in batch:
        home, away = _team_id(row, "home"), _team_id(row, "away")
        if not home or not away:
            continue
        home_goals, away_goals = float(row["home_goals"]), float(row["away_goals"])
        history[(home, "home_scored")].append(home_goals)
        history[(home, "home_conceded")].append(away_goals)
        history[(away, "away_scored")].append(away_goals)
        history[(away, "away_conceded")].append(home_goals)
        totals[0] += home_goals
        totals[1] += away_goals
        totals[2] += 1


def _parameter_label(value: float) -> str:
    return str(value).replace("-", "m").replace(".", "p")



def _recency_stability_report(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize decay sensitivity; test metrics are descriptive, never tuning inputs."""
    selected = []
    by_parameter: dict[float, list[dict[str, Any]]] = defaultdict(list)
    for report in reports:
        feature = report.get("features", {}).get("recency_weighted_goals", {})
        selected.append({
            "season": report.get("season"),
            "validation_season": report.get("validation_season"),
            "selected_parameter": feature.get("selected_parameter"),
            "eligible_in_test": bool(feature.get("eligible_in_test", False)),
        })
        for candidate in feature.get("candidates", []):
            parameter = float(candidate["parameter"])
            metric = candidate.get("test") or {}
            by_parameter[parameter].append({
                "season": report.get("season"),
                "evaluated_matches": int(metric.get("evaluated_matches") or 0),
                "model": metric.get("model_poisson_deviance_per_match"),
                "baseline": metric.get("baseline_12m_poisson_deviance_per_match"),
                "active": metric.get("active_formula_deviance_per_match"),
                "improvement_vs_baseline_pct": metric.get("improvement_vs_12m_baseline_pct"),
                "improvement_vs_active_pct": metric.get("improvement_vs_active_formula_pct"),
            })

    selected_values = [item["selected_parameter"] for item in selected]
    known_selected = [value for value in selected_values if value is not None]
    sensitivity = {}
    for parameter, season_rows in sorted(by_parameter.items()):
        valid = [row for row in season_rows if row["evaluated_matches"] > 0
                 and row["model"] is not None and row["baseline"] is not None]
        count = sum(row["evaluated_matches"] for row in valid)
        if count:
            model_mean = sum(row["model"] * row["evaluated_matches"] for row in valid) / count
            baseline_mean = sum(row["baseline"] * row["evaluated_matches"] for row in valid) / count
            active_rows = [row for row in valid if row["active"] is not None]
            active_count = sum(row["evaluated_matches"] for row in active_rows)
            active_mean = (
                sum(row["active"] * row["evaluated_matches"] for row in active_rows) / active_count
                if active_count else None
            )
            base_gain = (baseline_mean - model_mean) / baseline_mean * 100 if baseline_mean > 0 else None
            active_gain = (
                (active_mean - model_mean) / active_mean * 100
                if active_mean is not None and active_mean > 0 else None
            )
            pooled = {
                "evaluated_matches": count,
                "model_poisson_deviance_per_match": round(model_mean, 6),
                "baseline_12m_poisson_deviance_per_match": round(baseline_mean, 6),
                "improvement_vs_12m_baseline_pct": round(base_gain, 3) if base_gain is not None else None,
                "active_formula_deviance_per_match": round(active_mean, 6) if active_mean is not None else None,
                "improvement_vs_active_formula_pct": round(active_gain, 3) if active_gain is not None else None,
            }
        else:
            pooled = {
                "evaluated_matches": 0,
                "model_poisson_deviance_per_match": None,
                "baseline_12m_poisson_deviance_per_match": None,
                "improvement_vs_12m_baseline_pct": None,
                "active_formula_deviance_per_match": None,
                "improvement_vs_active_formula_pct": None,
            }
        sensitivity[str(parameter)] = {"pooled_test": pooled, "season_checks": season_rows}

    return {
        "selected_parameter_by_season": selected,
        "selection_consistent_across_seasons": (
            len(known_selected) == len(reports) and len(set(known_selected)) == 1
        ),
        "fixed_parameter_sensitivity": sensitivity,
        "test_metrics_are_descriptive_only": True,
        "test_metrics_used_for_parameter_selection": False,
        "promotion_decision": "not_authorized",
    }



def _asa_stability_report(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare fixed ASA blend weights across test seasons without test-based tuning."""
    selected = []
    by_parameter: dict[float, list[dict[str, Any]]] = defaultdict(list)
    for report in reports:
        feature = report.get("features", {}).get("asa_xg_blend", {})
        selected.append({
            "season": report.get("season"),
            "validation_season": report.get("validation_season"),
            "selected_parameter": feature.get("selected_parameter"),
            "eligible_in_test": bool(feature.get("eligible_in_test", False)),
        })
        for candidate in feature.get("candidates", []):
            parameter = float(candidate["parameter"])
            if parameter not in (0.25, 0.50, 0.75):
                continue
            metric = candidate.get("test") or {}
            by_parameter[parameter].append({
                "season": report.get("season"),
                "evaluated_matches": int(metric.get("evaluated_matches") or 0),
                "model": metric.get("model_poisson_deviance_per_match"),
                "baseline": metric.get("baseline_12m_poisson_deviance_per_match"),
                "active": metric.get("active_formula_deviance_per_match"),
                "improvement_vs_baseline_pct": metric.get("improvement_vs_12m_baseline_pct"),
                "improvement_vs_active_pct": metric.get("improvement_vs_active_formula_pct"),
            })

    known_selected = [item["selected_parameter"] for item in selected
                      if item["selected_parameter"] is not None]
    sensitivity = {}
    for parameter in (0.25, 0.50, 0.75):
        season_rows = by_parameter.get(parameter, [])
        valid = [row for row in season_rows if row["evaluated_matches"] > 0
                 and row["model"] is not None and row["baseline"] is not None]
        count = sum(row["evaluated_matches"] for row in valid)
        if count:
            model_mean = sum(row["model"] * row["evaluated_matches"] for row in valid) / count
            baseline_mean = sum(row["baseline"] * row["evaluated_matches"] for row in valid) / count
            active_rows = [row for row in valid if row["active"] is not None]
            active_count = sum(row["evaluated_matches"] for row in active_rows)
            active_mean = (
                sum(row["active"] * row["evaluated_matches"] for row in active_rows) / active_count
                if active_count else None
            )
            base_gain = (baseline_mean - model_mean) / baseline_mean * 100 if baseline_mean > 0 else None
            active_gain = (
                (active_mean - model_mean) / active_mean * 100
                if active_mean is not None and active_mean > 0 else None
            )
            pooled = {
                "evaluated_matches": count,
                "model_poisson_deviance_per_match": round(model_mean, 6),
                "baseline_12m_poisson_deviance_per_match": round(baseline_mean, 6),
                "improvement_vs_12m_baseline_pct": round(base_gain, 3) if base_gain is not None else None,
                "active_formula_deviance_per_match": round(active_mean, 6) if active_mean is not None else None,
                "improvement_vs_active_formula_pct": round(active_gain, 3) if active_gain is not None else None,
            }
        else:
            pooled = {
                "evaluated_matches": 0,
                "model_poisson_deviance_per_match": None,
                "baseline_12m_poisson_deviance_per_match": None,
                "improvement_vs_12m_baseline_pct": None,
                "active_formula_deviance_per_match": None,
                "improvement_vs_active_formula_pct": None,
            }
        sensitivity[str(parameter)] = {"pooled_test": pooled, "season_checks": season_rows}

    return {
        "selected_parameter_by_season": selected,
        "selection_consistent_across_seasons": (
            len(known_selected) == len(reports) and len(set(known_selected)) == 1
        ),
        "selection_consistency_scope": "seasons_with_validation_selected_parameters",
        "fixed_parameter_sensitivity": sensitivity,
        "test_metrics_are_descriptive_only": True,
        "test_metrics_used_for_parameter_selection": False,
        "promotion_decision": "not_authorized",
    }


def run_database_feature_benchmarks(seasons: tuple[int, ...] = TEST_SEASONS) -> dict[str, Any]:
    availability = feature_availability_report(database_feature_rows(max(seasons)))
    base_parameter_reports = {
        season: evaluate_season(database_feature_rows, season)
        for season in seasons
    }
    base_configs = {}
    for season, base_report in base_parameter_reports.items():
        selected = base_report.get("selected_parameters") or {}
        base_configs[season] = LambdaConfig(
            version=selected.get("formula_version", ACTIVE_CONFIG.version),
            window=int(selected.get("window", ACTIVE_CONFIG.window)),
            prior_matches=float(selected.get("prior_matches", ACTIVE_CONFIG.prior_matches)),
        )
    reports = [
        evaluate_feature_season(database_feature_rows, season, base_configs[season])
        for season in seasons
    ]
    opponent_strength_reports = [
        evaluate_opponent_strength_season(database_feature_rows, season)
        for season in seasons
    ]
    feature_names = tuple(FEATURE_CANDIDATES)
    eligibility = {}
    for feature in feature_names:
        season_checks = []
        for report in reports:
            result = report["features"][feature]
            season_checks.append({
                "season": report["season"],
                "eligible": result["status"] == "evaluated" and result["eligible_in_test"],
                "improvement_pct": (
                    result["test"]["improvement_vs_12m_baseline_pct"]
                    if result["test"] else None
                ),
                "evaluated_matches": result["test"]["evaluated_matches"] if result["test"] else 0,
                "selected_parameter": result["selected_parameter"],
            })
        eligibility[feature] = {
            "eligible_all_test_seasons": len(season_checks) == len(seasons)
                and all(item["eligible"] for item in season_checks),
            "season_checks": season_checks,
        }

    opponent_strength_checks = [{
        "season": report["season"],
        "eligible": report["status"] == "evaluated" and report["eligible_in_test"],
        "improvement_pct": (
            report["test"]["improvement_vs_12m_baseline_pct"] if report["test"] else None
        ),
        "evaluated_matches": report["test"]["evaluated_matches"] if report["test"] else 0,
        "selected_parameters": report["selected_parameters"],
    } for report in opponent_strength_reports]
    eligibility["opponent_strength"] = {
        "eligible_all_test_seasons": len(opponent_strength_checks) == len(seasons)
            and all(item["eligible"] for item in opponent_strength_checks),
        "season_checks": opponent_strength_checks,
    }

    # Same held-out fixtures, with paired candidate-minus-baseline intervals.
    same_match_comparison = []
    for report in reports:
        season = report["season"]
        for feature, result in report["features"].items():
            for candidate in result.get("candidates", []):
                metrics = candidate.get("test") or {}
                if not metrics or not metrics.get("evaluated_matches"):
                    continue
                same_match_comparison.append({
                    "season": season, "candidate": feature,
                    "parameter": candidate.get("parameter"),
                    "selected_parameter": result.get("selected_parameter"),
                    "selected": candidate.get("parameter") == result.get("selected_parameter"),
                    "n": metrics["evaluated_matches"],
                    "baseline_12m_deviance": metrics.get("baseline_12m_poisson_deviance_per_match"),
                    "active_formula_deviance": metrics.get("active_formula_deviance_per_match"),
                    "candidate_deviance": metrics.get("model_poisson_deviance_per_match"),
                    "deviance_improvement_vs_baseline": metrics.get("deviance_improvement_vs_12m_baseline"),
                    "deviance_improvement_ci95": metrics.get("deviance_improvement_ci95"),
                    "mean_lambda_home": metrics.get("mean_lambda_home"),
                    "mean_lambda_away": metrics.get("mean_lambda_away"),
                    "mean_actual_home_goals": metrics.get("mean_actual_home_goals"),
                    "mean_actual_away_goals": metrics.get("mean_actual_away_goals"),
                })
    for report in opponent_strength_reports:
        selected = report.get("selected_parameters")
        for candidate in report.get("candidates", []):
            metrics = candidate.get("test") or {}
            if not metrics or not metrics.get("evaluated_matches"):
                continue
            params = {"decay": candidate["decay"], "prior_matches": candidate["prior_matches"]}
            same_match_comparison.append({
                "season": report["season"], "candidate": "opponent_strength",
                "parameter": params, "selected_parameter": selected,
                "selected": params == selected,
                "n": metrics["evaluated_matches"],
                "baseline_12m_deviance": metrics.get("baseline_12m_poisson_deviance_per_match"),
                "active_formula_deviance": metrics.get("active_formula_deviance_per_match"),
                "candidate_deviance": metrics.get("model_poisson_deviance_per_match"),
                "deviance_improvement_vs_baseline": metrics.get("deviance_improvement_vs_12m_baseline"),
                "deviance_improvement_ci95": metrics.get("deviance_improvement_ci95"),
                "mean_lambda_home": metrics.get("mean_lambda_home"),
                "mean_lambda_away": metrics.get("mean_lambda_away"),
                "mean_actual_home_goals": metrics.get("mean_actual_home_goals"),
                "mean_actual_away_goals": metrics.get("mean_actual_away_goals"),
            })

    writer = connect_lambda_writer()
    try:
        with writer.cursor() as cursor:
            for report in reports:
                for feature, result in report["features"].items():
                    if result["status"] != "evaluated" or result["selected_parameter"] is None:
                        continue
                    test_metrics = result["test"]
                    if not test_metrics or not test_metrics["evaluated_matches"]:
                        continue
                    base_parameters = report["base_parameters"]
                    formula_version = (
                        f"candidate-{feature}-{_parameter_label(result['selected_parameter'])}"
                        f"-w{base_parameters['window']}-p{_parameter_label(base_parameters['prior_matches'])}"
                    )
                    cursor.execute(
                        """
                        INSERT INTO usa_mls.test_results
                            (season, formula_version, training_cutoff, evaluation_start,
                             evaluation_end, evaluated_matches, model_poisson_deviance,
                             baseline_poisson_deviance, improvement_pct, report)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (season, formula_version, training_cutoff)
                        DO UPDATE SET
                            evaluation_start = EXCLUDED.evaluation_start,
                            evaluation_end = EXCLUDED.evaluation_end,
                            evaluated_matches = EXCLUDED.evaluated_matches,
                            model_poisson_deviance = EXCLUDED.model_poisson_deviance,
                            baseline_poisson_deviance = EXCLUDED.baseline_poisson_deviance,
                            improvement_pct = EXCLUDED.improvement_pct,
                            report = EXCLUDED.report,
                            created_at = clock_timestamp()
                        """,
                        (
                            report["season"], formula_version, report["training_cutoff"],
                            report["evaluation_start"], report["evaluation_end"],
                            test_metrics["evaluated_matches"],
                            test_metrics["model_poisson_deviance_per_match"],
                            test_metrics["baseline_12m_poisson_deviance_per_match"],
                            test_metrics["improvement_vs_12m_baseline_pct"],
                            Json({"feature": feature, "season_report": report}),
                        ),
                    )
            for report in opponent_strength_reports:
                selected = report.get("selected_parameters")
                metrics = report.get("test")
                if not selected or not metrics or not metrics.get("evaluated_matches"):
                    continue
                formula_version = (
                    f"candidate-opponent-strength-d{_parameter_label(selected['decay'])}"
                    f"-p{_parameter_label(selected['prior_matches'])}"
                )
                cursor.execute(
                    """
                    INSERT INTO usa_mls.test_results
                        (season, formula_version, training_cutoff, evaluation_start,
                         evaluation_end, evaluated_matches, model_poisson_deviance,
                         baseline_poisson_deviance, improvement_pct, report)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (season, formula_version, training_cutoff)
                    DO UPDATE SET evaluation_start = EXCLUDED.evaluation_start,
                                  evaluation_end = EXCLUDED.evaluation_end,
                                  evaluated_matches = EXCLUDED.evaluated_matches,
                                  model_poisson_deviance = EXCLUDED.model_poisson_deviance,
                                  baseline_poisson_deviance = EXCLUDED.baseline_poisson_deviance,
                                  improvement_pct = EXCLUDED.improvement_pct,
                                  report = EXCLUDED.report,
                                  created_at = clock_timestamp()
                    """,
                    (
                        report["season"], formula_version, report["training_cutoff"],
                        report["evaluation_start"], report["evaluation_end"],
                        metrics["evaluated_matches"],
                        metrics["model_poisson_deviance_per_match"],
                        metrics["baseline_12m_poisson_deviance_per_match"],
                        metrics["improvement_vs_12m_baseline_pct"],
                        Json({"feature": "opponent_strength", "season_report": report}),
                    ),
                )
        writer.commit()
    except Exception:
        writer.rollback()
        raise
    finally:
        if not writer.closed:
            writer.close()

    return {
        "engine_id": "mls-feature-candidate-benchmark",
        "status": "completed" if all(item["status"] == "evaluated" for item in reports) else "partial",
        "test_seasons": list(seasons),
        "feature_availability": availability,
        "base_parameter_selection": base_parameter_reports,
        "comparison_formula_version": ACTIVE_CONFIG.version,
        "results": reports,
        "opponent_strength_results": opponent_strength_reports,
        "same_match_comparison": same_match_comparison,
        "eligibility_all_three_seasons": eligibility,
        "recency_stability": _recency_stability_report(reports),
        "asa_stability": _asa_stability_report(reports),
        "eligible_features": [
            feature for feature, result in eligibility.items()
            if result["eligible_all_test_seasons"]
        ],
        "opponent_strength": "separately_evaluated_chronological_attack_defence_adjustment",
        "small_sample_control": "active_prior_and_minimum_three_samples",
        "active_formula_changed": False,
        "formula_approval_required_before_promotion": True,
    }


def main() -> int:
    report = run_database_feature_benchmarks()
    print(json.dumps(report, ensure_ascii=False, default=str))
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
