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
    assert {"match_stats_xg_blend", "asa_xg_blend", "combined_xg_rating"}.issubset(normal["features"])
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


def _opponent_strength_rows():
    rows = []
    fixture_id = 10000
    for season in (2022, 2023, 2024, 2025):
        start = date(season, 3, 1)
        for index in range(120):
            home = (index % 4) + 1
            away = ((index + 1 + (index // 4)) % 4) + 1
            if away == home:
                away = (away % 4) + 1
            rows.append({
                "fixture_id": fixture_id,
                "season": season,
                "match_date": (start + timedelta(days=index * 2)).isoformat(),
                "home_team_id": home,
                "away_team_id": away,
                "home_goals": 2 if home == 1 else (1 if index % 3 else 0),
                "away_goals": 1 if away == 2 else (0 if index % 2 else 1),
            })
            fixture_id += 1
    return rows


def test_opponent_strength_fit_returns_shrunk_finite_attack_and_defence_ratings():
    from backend.platform.benchmarks.mls_feature_candidates import _fit_opponent_strength

    rows = _opponent_strength_rows()[:240]
    ratings = _fit_opponent_strength(rows, 1.45, 1.20, 0.95, 8.0)
    assert ratings is not None
    attack, defence = ratings
    assert set(attack) == {"1", "2", "3", "4"}
    assert set(defence) == {"1", "2", "3", "4"}
    assert all(value > 0 and value < 10 for value in attack.values())
    assert all(value > 0 and value < 10 for value in defence.values())


def test_opponent_strength_experiment_uses_only_previous_season_for_selection():
    from backend.platform.benchmarks.mls_feature_candidates import evaluate_opponent_strength_season

    rows = _opponent_strength_rows()
    normal = evaluate_opponent_strength_season(
        lambda maximum: [row for row in rows if row["season"] <= maximum], 2025
    )
    changed_rows = []
    for row in rows:
        changed = dict(row)
        if changed["season"] == 2025:
            changed["home_goals"] = 7
            changed["away_goals"] = 6
        changed_rows.append(changed)
    changed = evaluate_opponent_strength_season(
        lambda maximum: [row for row in changed_rows if row["season"] <= maximum], 2025
    )
    assert normal["data_leakage"] is False
    assert normal["training_cutoff"] == "2024-10-25"
    assert normal["training_cutoff"] < normal["evaluation_start"]
    assert normal["league_base"] == "12_months_home_and_away_separately"
    assert normal["active_formula_changed"] is False
    assert normal["formula_approval_required_before_promotion"] is True
    assert normal["selected_parameters"] == changed["selected_parameters"]
    assert normal["validation"] == changed["validation"]
    assert len(normal["candidates"]) == 9
    assert all(item["test"]["evaluated_matches"] > 0 for item in normal["candidates"])


def test_database_benchmark_persists_opponent_strength_before_closing_writer(monkeypatch):
    from unittest.mock import MagicMock
    from backend.platform.benchmarks import mls_feature_candidates as module

    writer = MagicMock()
    writer.closed = False
    cursor = writer.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(module, "database_feature_rows", lambda maximum: [])
    monkeypatch.setattr(module, "feature_availability_report", lambda rows: {})
    monkeypatch.setattr(module, "evaluate_season", lambda factory, season: {
        "selected_parameters": {"formula_version": ACTIVE_CONFIG.version,
                                "window": 20, "prior_matches": 8.0}
    })
    monkeypatch.setattr(module, "evaluate_feature_season", lambda factory, season, config: {
        "season": season, "status": "evaluated",
        "features": {
            name: {"status": "not_available", "selected_parameter": None,
                   "test": None, "eligible_in_test": False}
            for name in module.FEATURE_CANDIDATES
        },
    })
    monkeypatch.setattr(module, "evaluate_opponent_strength_season", lambda factory, season: {
        "season": season, "status": "evaluated",
        "training_cutoff": "2025-12-01", "evaluation_start": "2026-03-01",
        "evaluation_end": "2026-10-01",
        "selected_parameters": {"decay": 0.95, "prior_matches": 8.0},
        "test": {
            "evaluated_matches": 50,
            "model_poisson_deviance_per_match": 2.1,
            "baseline_12m_poisson_deviance_per_match": 2.2,
            "improvement_vs_12m_baseline_pct": 4.545,
        },
        "eligible_in_test": True,
    })
    monkeypatch.setattr(module, "connect_lambda_writer", lambda: writer)

    report = module.run_database_feature_benchmarks(seasons=(2026,))

    assert report["opponent_strength"] == (
        "separately_evaluated_chronological_attack_defence_adjustment"
    )
    assert cursor.execute.call_count == 1
    sql = cursor.execute.call_args.args[0]
    params = cursor.execute.call_args.args[1]
    assert "candidate-opponent-strength-d0p95-p8p0" in params
    assert "INSERT INTO usa_mls.test_results" in sql
    writer.commit.assert_called_once()
    writer.close.assert_called_once()



def test_feature_query_includes_all_completed_mls_phases():
    from backend.platform.benchmarks.mls_feature_data import FEATURE_QUERY
    assert "competition_phase = 'regular_season'" not in FEATURE_QUERY
    assert FEATURE_QUERY.count("status_short IN ('FT', 'AET', 'PEN')") == 5


def test_mixed_target_uses_goals_and_xg_and_falls_back_when_missing():
    from backend.platform.benchmarks.mls_feature_candidates import _mixed_target

    assert _mixed_target(2, 1.0, 0.5) == 1.5
    assert _mixed_target(2, None, 0.75) == 2.0
    assert _mixed_target(2, -1.0, 0.75) == 2.0


def test_append_mixed_target_updates_venue_specific_rating_history():
    from collections import defaultdict, deque
    from backend.platform.benchmarks.mls_feature_candidates import _append_mixed_target

    history = defaultdict(lambda: deque(maxlen=20))
    batch = [{"home_team_id": 1, "away_team_id": 2, "home_goals": 2, "away_goals": 1,
              "xgh": 1.0, "xga": 0.5}]
    _append_mixed_target(history, batch, 0.5, "xgh", "xga")
    assert list(history[("1", "home_scored")]) == [1.5]
    assert list(history[("1", "home_conceded")]) == [0.75]
    assert list(history[("2", "away_scored")]) == [0.75]
    assert list(history[("2", "away_conceded")]) == [1.5]


def test_season_boundary_shrinkage_moves_mixed_ratings_toward_venue_means():
    from collections import defaultdict, deque
    from backend.platform.benchmarks.mls_feature_candidates import _shrink_history_to_league

    history = defaultdict(lambda: deque(maxlen=20))
    history[("1", "home_scored")].extend([3.0, 3.0])
    history[("1", "home_conceded")].extend([0.0, 0.0])
    _shrink_history_to_league(history, 2.0, 1.0, strength=0.25)
    assert list(history[("1", "home_scored")]) == [2.75, 2.75]
    assert list(history[("1", "home_conceded")]) == [0.25, 0.25]


def test_feature_candidate_set_includes_separate_and_combined_xg_rating_sources():
    from backend.platform.benchmarks.mls_feature_candidates import FEATURE_CANDIDATES

    assert "match_stats_xg_blend" in FEATURE_CANDIDATES
    assert "asa_xg_blend" in FEATURE_CANDIDATES
    assert "combined_xg_rating" in FEATURE_CANDIDATES
    assert FEATURE_CANDIDATES["combined_xg_rating"] == (0.0, 0.25, 0.50, 0.75)


def test_e4_uses_goals_xg_mixed_target_directly_without_a_second_blend():
    from backend.platform.benchmarks.mls_feature_candidates import _mixed_target

    assert _mixed_target(2, 1.0, 0.5) == 1.5
    assert _mixed_target(1, 2.0, 0.5) == 1.5


def test_metric_report_includes_paired_baseline_confidence_interval_and_goals_means():
    from backend.platform.benchmarks.mls_feature_candidates import _metric_for

    stats = {
        "test_model_sum": 18.0, "test_baseline_sum": 20.0,
        "test_active_sum": 19.0, "test_matches": 2,
        "test_paired_differences": [1.0, 1.0],
        "test_lambda_home_sum": 3.0, "test_lambda_away_sum": 2.0,
        "test_actual_home_sum": 4.0, "test_actual_away_sum": 2.0,
    }
    result = _metric_for(stats, "test")
    assert result["deviance_improvement_vs_12m_baseline"] == 1.0
    assert result["deviance_improvement_ci95"] == [1.0, 1.0]
    assert result["mean_lambda_home"] == 1.5
    assert result["mean_lambda_away"] == 1.0
    assert result["mean_actual_home_goals"] == 2.0
    assert result["mean_actual_away_goals"] == 1.0


def test_e5_previous_match_events_and_known_absences_adjust_home_away_lambdas():
    from backend.platform.benchmarks.mls_feature_candidates import _adjust

    base = {"lambda_home": 1.5, "lambda_away": 1.0}
    red = _adjust(base, "previous_match_red_card_advantage", 1.0, 0.05)
    penalty = _adjust(base, "previous_match_penalty_advantage", 1.0, 0.05)
    absence = _adjust(base, "known_absence_advantage", 1.0, 0.05)
    assert red["lambda_home"] > base["lambda_home"]
    assert red["lambda_away"] < base["lambda_away"]
    assert penalty["lambda_home"] > base["lambda_home"]
    assert absence["lambda_home"] < base["lambda_home"]
    assert absence["lambda_away"] > base["lambda_away"]


def test_e5_candidates_are_separate_for_each_pre_match_context_feature():
    from backend.platform.benchmarks.mls_feature_candidates import FEATURE_CANDIDATES

    assert "rest_days_difference" in FEATURE_CANDIDATES
    assert "away_travel_distance" in FEATURE_CANDIDATES
    assert "altitude_difference" in FEATURE_CANDIDATES
    assert "previous_match_red_card_advantage" in FEATURE_CANDIDATES
    assert "previous_match_penalty_advantage" in FEATURE_CANDIDATES
    assert "known_absence_advantage" in FEATURE_CANDIDATES


def test_missing_context_feature_uses_base_prediction_but_is_not_marked_available():
    from backend.platform.benchmarks.mls_feature_candidates import (
        _candidate_prediction, _feature_is_available,
    )

    base = {"lambda_home": 1.6, "lambda_away": 1.1}
    row = {"altitude_difference_m": None}
    assert _candidate_prediction("altitude_difference", 0.05, row, base, {}, None, None) == base
    assert _feature_is_available("altitude_difference", row) is False
    assert _feature_is_available("known_absence_advantage", row) is False


def test_known_absence_feature_is_gated_when_probe_rows_have_no_absence_source():
    rows = _feature_rows()
    report = evaluate_feature_season(
        lambda maximum: [row for row in rows if row["season"] <= maximum], 2025
    )
    absence = report["features"]["known_absence_advantage"]
    assert absence["status"] == "insufficient_validation_feature_coverage"
    assert absence["validation_feature_matches"] == 0
    assert absence["selected_parameter"] is None


def test_e4_e5_feature_candidates_share_the_same_held_out_match_count():
    rows = _feature_rows()
    report = evaluate_feature_season(
        lambda maximum: [row for row in rows if row["season"] <= maximum], 2025
    )
    counts = {
        candidate["test"]["evaluated_matches"]
        for feature in report["features"].values()
        for candidate in feature["candidates"]
        if candidate.get("test") and candidate["test"].get("evaluated_matches")
    }
    assert len(counts) == 1
