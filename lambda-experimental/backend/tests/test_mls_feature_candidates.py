from datetime import date, timedelta

from backend.leagues.mls.engine import ACTIVE_CONFIG, _rate
from backend.platform.benchmarks.mls_feature_candidates import (
    _adjust,
    _blend,
    _weighted_rate,
    evaluate_feature_season,
)


def test_recency_decay_one_matches_active_rate_exactly():
    from collections import defaultdict, deque

    history = defaultdict(lambda: deque(maxlen=20))
    history[("1", "home_scored")].extend([0.5, 1.0, 2.0, 1.5])
    active = _rate(history, "1", "home_scored", 1.2, ACTIVE_CONFIG.prior_matches)
    weighted = _weighted_rate(
        history, "1", "home_scored", 1.2, ACTIVE_CONFIG.prior_matches, 1.0
    )
    assert weighted == active


def test_zero_weight_feature_adjustments_and_xg_blend_equal_base():
    base = {"lambda_home": 1.4, "lambda_away": 0.9}
    xg = {"lambda_home": 1.1, "lambda_away": 1.0}
    assert _adjust(base, "incremental_home_advantage", 1.0, 0.0) == base
    assert _adjust(base, "altitude_difference", 900.0, 0.0) == base
    assert _adjust(base, "away_travel_distance", 1200.0, 0.0) == base
    assert _adjust(base, "rest_days_difference", 3.0, 0.0) == base
    assert _blend(base, xg, 0.0) == base


def _feature_rows():
    rows = []
    fixture_id = 1
    for season in (2022, 2023, 2024, 2025):
        start = date(season, 3, 1)
        for index in range(40):
            day = start + timedelta(days=index)
            home = 1 if index % 2 == 0 else 2
            away = 2 if home == 1 else 1
            home_goals = 1 + (index % 3 == 0)
            away_goals = 1 if index % 4 == 0 else 0
            rows.append({
                "fixture_id": fixture_id, "season": season, "match_date": day.isoformat(),
                "home_team_id": home, "away_team_id": away,
                "home_goals": home_goals, "away_goals": away_goals,
                "match_stats_home_xg": max(0.1, home_goals - 0.1),
                "match_stats_away_xg": max(0.1, away_goals + 0.1),
                "asa_home_xg": max(0.1, home_goals - 0.05),
                "asa_away_xg": max(0.1, away_goals + 0.05),
                "altitude_difference_m": 800.0,
                "away_travel_km": 500.0,
                "rest_difference_days": 1,
            })
            fixture_id += 1
    return rows


def test_feature_parameter_selection_uses_previous_season_not_test_outcomes():
    rows = _feature_rows()
    normal = evaluate_feature_season(
        lambda maximum: [row for row in rows if row["season"] <= maximum], 2025
    )
    changed_rows = []
    for row in rows:
        changed = dict(row)
        if changed["season"] == 2025:
            changed["home_goals"] = 6
            changed["away_goals"] = 5
        changed_rows.append(changed)
    changed = evaluate_feature_season(
        lambda maximum: [row for row in changed_rows if row["season"] <= maximum], 2025
    )
    assert normal["data_leakage"] is False
    assert normal["training_cutoff"] == "2024-04-09"
    assert normal["training_cutoff"] < normal["evaluation_start"]
    assert normal["active_formula_changed"] is False
    assert normal["formula_approval_required_before_promotion"] is True
    assert normal["comparison_formula_version"] == ACTIVE_CONFIG.version
    for feature in normal["features"]:
        assert normal["features"][feature]["selected_parameter"] == changed["features"][feature]["selected_parameter"]
        assert normal["features"][feature]["validation"] == changed["features"][feature]["validation"]


def test_recency_stability_report_aggregates_fixed_parameters_without_test_tuning():
    from backend.platform.benchmarks.mls_feature_candidates import _recency_stability_report

    reports = [
        {"season": 2024, "validation_season": 2023, "features": {"recency_weighted_goals": {
            "selected_parameter": 0.95, "eligible_in_test": True, "candidates": [
                {"parameter": 0.95, "test": {"evaluated_matches": 100,
                    "model_poisson_deviance_per_match": 2.0,
                    "baseline_12m_poisson_deviance_per_match": 2.2,
                    "active_formula_deviance_per_match": 2.1}},
                {"parameter": 0.90, "test": {"evaluated_matches": 100,
                    "model_poisson_deviance_per_match": 1.9,
                    "baseline_12m_poisson_deviance_per_match": 2.2,
                    "active_formula_deviance_per_match": 2.1}},
            ]}}},
        {"season": 2025, "validation_season": 2024, "features": {"recency_weighted_goals": {
            "selected_parameter": 0.90, "eligible_in_test": True, "candidates": [
                {"parameter": 0.95, "test": {"evaluated_matches": 300,
                    "model_poisson_deviance_per_match": 2.4,
                    "baseline_12m_poisson_deviance_per_match": 2.3,
                    "active_formula_deviance_per_match": 2.5}},
                {"parameter": 0.90, "test": {"evaluated_matches": 300,
                    "model_poisson_deviance_per_match": 2.2,
                    "baseline_12m_poisson_deviance_per_match": 2.3,
                    "active_formula_deviance_per_match": 2.5}},
            ]}}},
    ]
    result = _recency_stability_report(reports)
    assert result["selection_consistent_across_seasons"] is False
    assert [row["selected_parameter"] for row in result["selected_parameter_by_season"]] == [0.95, 0.90]
    assert result["fixed_parameter_sensitivity"]["0.95"]["pooled_test"]["evaluated_matches"] == 400
    assert result["fixed_parameter_sensitivity"]["0.95"]["pooled_test"]["model_poisson_deviance_per_match"] == 2.3
    assert result["fixed_parameter_sensitivity"]["0.9"]["pooled_test"]["model_poisson_deviance_per_match"] == 2.125
    assert result["test_metrics_used_for_parameter_selection"] is False
    assert result["promotion_decision"] == "not_authorized"


def test_recency_stability_report_handles_missing_test_samples():
    from backend.platform.benchmarks.mls_feature_candidates import _recency_stability_report

    result = _recency_stability_report([{"season": 2024, "validation_season": 2023,
        "features": {"recency_weighted_goals": {"selected_parameter": None, "candidates": [
            {"parameter": 0.95, "test": {"evaluated_matches": 0}}
        ]}}}])
    assert result["selection_consistent_across_seasons"] is False
    assert result["fixed_parameter_sensitivity"]["0.95"]["pooled_test"]["evaluated_matches"] == 0


def test_asa_stability_report_aggregates_fixed_weights_and_ignores_missing_seasons():
    from backend.platform.benchmarks.mls_feature_candidates import _asa_stability_report

    reports = [
        {"season": 2024, "validation_season": 2023, "features": {"asa_xg_blend": {
            "selected_parameter": None, "eligible_in_test": False, "candidates": [
                {"parameter": 0.25, "test": {"evaluated_matches": 0}},
                {"parameter": 0.50, "test": {"evaluated_matches": 0}},
                {"parameter": 0.75, "test": {"evaluated_matches": 0}},
            ]}}},
        {"season": 2025, "validation_season": 2024, "features": {"asa_xg_blend": {
            "selected_parameter": 0.25, "eligible_in_test": True, "candidates": [
                {"parameter": 0.25, "test": {"evaluated_matches": 527,
                    "model_poisson_deviance_per_match": 2.40,
                    "baseline_12m_poisson_deviance_per_match": 2.45,
                    "active_formula_deviance_per_match": 2.43}},
                {"parameter": 0.50, "test": {"evaluated_matches": 527,
                    "model_poisson_deviance_per_match": 2.39,
                    "baseline_12m_poisson_deviance_per_match": 2.45,
                    "active_formula_deviance_per_match": 2.43}},
                {"parameter": 0.75, "test": {"evaluated_matches": 527,
                    "model_poisson_deviance_per_match": 2.41,
                    "baseline_12m_poisson_deviance_per_match": 2.45,
                    "active_formula_deviance_per_match": 2.43}},
            ]}}},
        {"season": 2026, "validation_season": 2025, "features": {"asa_xg_blend": {
            "selected_parameter": 0.75, "eligible_in_test": True, "candidates": [
                {"parameter": 0.25, "test": {"evaluated_matches": 533,
                    "model_poisson_deviance_per_match": 2.30,
                    "baseline_12m_poisson_deviance_per_match": 2.35,
                    "active_formula_deviance_per_match": 2.34}},
                {"parameter": 0.50, "test": {"evaluated_matches": 533,
                    "model_poisson_deviance_per_match": 2.29,
                    "baseline_12m_poisson_deviance_per_match": 2.35,
                    "active_formula_deviance_per_match": 2.34}},
                {"parameter": 0.75, "test": {"evaluated_matches": 533,
                    "model_poisson_deviance_per_match": 2.28,
                    "baseline_12m_poisson_deviance_per_match": 2.35,
                    "active_formula_deviance_per_match": 2.34}},
            ]}}},
    ]
    result = _asa_stability_report(reports)
    assert result["selection_consistent_across_seasons"] is False
    assert [row["selected_parameter"] for row in result["selected_parameter_by_season"]] == [None, 0.25, 0.75]
    pooled = result["fixed_parameter_sensitivity"]["0.25"]["pooled_test"]
    assert pooled["evaluated_matches"] == 1060
    assert pooled["model_poisson_deviance_per_match"] == 2.349717
    assert result["fixed_parameter_sensitivity"]["0.5"]["pooled_test"]["evaluated_matches"] == 1060
    assert result["test_metrics_used_for_parameter_selection"] is False
    assert result["promotion_decision"] == "not_authorized"


def test_asa_stability_report_handles_no_test_samples():
    from backend.platform.benchmarks.mls_feature_candidates import _asa_stability_report

    result = _asa_stability_report([{"season": 2024, "validation_season": 2023,
        "features": {"asa_xg_blend": {"selected_parameter": None, "candidates": [
            {"parameter": 0.25, "test": {"evaluated_matches": 0}},
            {"parameter": 0.50, "test": {"evaluated_matches": 0}},
            {"parameter": 0.75, "test": {"evaluated_matches": 0}},
        ]}}}])
    assert result["selection_consistent_across_seasons"] is False
    assert result["fixed_parameter_sensitivity"]["0.25"]["pooled_test"]["evaluated_matches"] == 0
    assert result["fixed_parameter_sensitivity"]["0.75"]["pooled_test"]["model_poisson_deviance_per_match"] is None
