from backend.engines.mls_usa.lambda_engine import (
    LambdaConfig,
    run_chronological_engine,
    select_active_config,
    select_candidate,
)


def make_rows(n=80):
    return [
        {
            "fixture_id": str(i),
            "match_date": f"2025-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}T18:00:00+00:00",
            "home_team": "Club A",
            "away_team": "Club B",
            "home_goals": 1 + (i % 3 == 0),
            "away_goals": 1 if i % 4 else 0,
        }
        for i in range(n)
    ]


def test_engine_calculates_only_after_historical_warmup_and_sums_lambda():
    result = run_chronological_engine(make_rows(), LambdaConfig(window=20))
    assert result["status"] == "calculated"
    assert result["matches_loaded"] == 80
    assert result["matches_calculated"] > 0
    latest = result["latest_historical_lambda"]
    assert latest["lambda_total"] == round(
        latest["lambda_home"] + latest["lambda_away"], 4
    )
    assert latest["calculation_basis"] == "prior_mls_matches_only"


def test_chronological_calculation_does_not_depend_on_future_scores():
    rows = make_rows()
    baseline = run_chronological_engine(rows[:50], LambdaConfig(window=20))
    changed_future = [dict(row) for row in rows]
    for row in changed_future[50:]:
        row["home_goals"] = 9
        row["away_goals"] = 8
    extended = run_chronological_engine(changed_future, LambdaConfig(window=20))
    first_latest = baseline["latest_historical_lambda"]
    matching = next(
        item for item in extended["lambda_rows"]
        if item["fixture_id"] == first_latest["fixture_id"]
    )
    assert matching["lambda_home"] == first_latest["lambda_home"]
    assert matching["lambda_away"] == first_latest["lambda_away"]


def test_candidate_selection_uses_chronological_holdout_and_updates_active_config():
    result = select_candidate(make_rows())
    assert result["learning_status"] == "chronological_holdout_selection_complete"
    assert result["promotion_status"] == "auto_selected_for_active_calculation"
    assert result["validation_start_date"] is not None
    assert len(result["candidate_results"]) == 3
    assert result["best_candidate"] is not None
    assert result["best_candidate"]["metrics"]["evaluation"] == "chronological_last_20_percent_holdout"
    assert select_active_config(result).version == result["best_candidate"]["formula_version"]


def test_empty_or_tiny_dataset_is_reported_as_insufficient():
    result = run_chronological_engine(make_rows(1), LambdaConfig())
    assert result["status"] == "insufficient_data"
    assert result["metrics"] is None


def test_short_history_returns_no_invented_league_baseline():
    result = run_chronological_engine(make_rows(20), LambdaConfig())
    assert result["status"] == "insufficient_history"
    assert result["league_baseline"] is None
    assert result["latest_historical_lambda"] is None

def test_matches_on_same_calendar_day_cannot_leak_scores_into_each_other():
    rows = make_rows(80)
    rows[50]["match_date"] = rows[51]["match_date"]
    baseline = run_chronological_engine(rows, LambdaConfig(window=20))
    changed = [dict(row) for row in rows]
    changed[50]["home_goals"] = 9
    changed[50]["away_goals"] = 7
    recalculated = run_chronological_engine(changed, LambdaConfig(window=20))
    baseline_match = next(
        item for item in baseline["lambda_rows"]
        if item["fixture_id"] == rows[51]["fixture_id"]
    )
    changed_match = next(
        item for item in recalculated["lambda_rows"]
        if item["fixture_id"] == rows[51]["fixture_id"]
    )
    assert changed_match["lambda_home"] == baseline_match["lambda_home"]
    assert changed_match["lambda_away"] == baseline_match["lambda_away"]

def test_candidate_selection_falls_back_when_holdout_is_too_small():
    learning = select_candidate(make_rows(20))
    assert learning["learning_status"] == "insufficient_validation_history"
    assert learning["best_candidate"] is None
    assert learning["promotion_status"] == "no_candidate_selected_insufficient_validation"
    assert select_active_config(learning).window == 20

