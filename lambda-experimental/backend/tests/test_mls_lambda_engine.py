from datetime import datetime, timezone
import json

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG,
    calculate_fixture_lambda,
    calculate_team_lambda,
    run_chronological_engine,
)
from backend.leagues.mls.snapshots import persist_pre_match_snapshots


def make_rows(n=100):
    rows = []
    for i in range(n):
        day = i + 1
        rows.append({
            "fixture_id": str(i + 1),
            "match_date": f"2025-{(day - 1) // 28 + 1:02d}-{(day - 1) % 28 + 1:02d}T18:00:00+00:00",
            "match_day": f"2025-{(day - 1) // 28 + 1:02d}-{(day - 1) % 28 + 1:02d}",
            "home_team_id": "10" if i % 2 == 0 else "20",
            "away_team_id": "20" if i % 2 == 0 else "10",
            "home_goals": 1 + (i % 3 == 0),
            "away_goals": 1 if i % 4 else 0,
        })
    return rows


def test_active_formula_is_fixed_at_window_20_prior_8():
    assert ACTIVE_CONFIG.window == 20
    assert ACTIVE_CONFIG.prior_matches == 8.0


def test_engine_uses_team_ids_and_poisson_deviance_against_league_mean():
    result = run_chronological_engine(make_rows(), ACTIVE_CONFIG)
    assert result["status"] == "calculated"
    assert result["matches_loaded"] == 100
    assert result["matches_calculated"] > 0
    assert result["metrics"]["metric"] == "mean_two_sided_poisson_deviance_lower_is_better"
    assert result["metrics"]["poisson_deviance_per_match"] is not None
    assert result["metrics"]["league_mean_baseline_deviance_per_match"] is not None
    last = result["latest_historical_lambda"]
    assert last["lambda_total"] == round(last["lambda_home"] + last["lambda_away"], 4)
    assert {last["home_team_id"], last["away_team_id"]} == {"10", "20"}
    assert last["calculation_basis"] == "fixtures_history_FT_before_match_day"


def test_same_day_scores_never_leak_into_each_other():
    rows = make_rows()
    rows[70]["match_day"] = rows[71]["match_day"]
    baseline = run_chronological_engine(rows)
    changed = [dict(row) for row in rows]
    changed[70]["home_goals"] = 9
    changed[70]["away_goals"] = 7
    altered = run_chronological_engine(changed)
    target_id = rows[71]["fixture_id"]
    a = next(row for row in baseline["lambda_rows"] if row["fixture_id"] == target_id)
    b = next(row for row in altered["lambda_rows"] if row["fixture_id"] == target_id)
    assert (a["lambda_home"], a["lambda_away"]) == (b["lambda_home"], b["lambda_away"])


def test_future_fixture_uses_only_history_before_its_calendar_day():
    history = make_rows()
    fixture = {
        "fixture_id": "future-1", "match_date": "2025-04-20T18:00:00+00:00",
        "match_day": "2025-04-20", "home_team_id": "10", "away_team_id": "20",
    }
    value = calculate_fixture_lambda(history, fixture)
    assert value is not None
    altered = history + [{
        "fixture_id": "same-day", "match_date": "2025-04-20T12:00:00+00:00",
        "match_day": "2025-04-20", "home_team_id": "10", "away_team_id": "20",
        "home_goals": 9, "away_goals": 9,
    }]
    assert calculate_fixture_lambda(altered, fixture) == value


def test_team_lambda_is_mean_of_smoothed_home_and_away_scoring_rates():
    value = calculate_team_lambda(make_rows(), "10", as_of_day="2025-04-20")
    assert isinstance(value, float)
    assert value > 0


def test_insufficient_history_returns_none_not_a_fabricated_lambda():
    assert calculate_fixture_lambda(make_rows(20), {
        "fixture_id": "future", "match_date": "2025-04-20T18:00:00+00:00",
        "match_day": "2025-04-20", "home_team_id": "10", "away_team_id": "20",
    }) is None
    assert calculate_team_lambda(make_rows(20), "10", as_of_day="2025-04-20") is None


def test_snapshot_refreshes_before_kickoff_and_freezes_after(tmp_path):
    history = make_rows()
    fixture = {
        "fixture_id": "fixture-immutable",
        "match_date": "2025-04-20T18:00:00+00:00",
        "match_day": "2025-04-20",
        "home_team_id": "10", "away_team_id": "20",
    }
    before = datetime(2025, 4, 1, tzinfo=timezone.utc)
    first = persist_pre_match_snapshots(history, [fixture], tmp_path, now=before)
    path = tmp_path / "scheduled" / "fixture-immutable.json"
    initial = json.loads(path.read_text())
    changed_history = [dict(row) for row in history]
    changed_history[-2]["home_goals"] = 8
    second = persist_pre_match_snapshots(changed_history, [fixture], tmp_path, now=before)
    refreshed = json.loads(path.read_text())
    assert first["created"] == 1
    assert second["refreshed_before_kickoff"] == 1
    assert refreshed["lambda"] != initial["lambda"]

    after = datetime(2025, 4, 21, tzinfo=timezone.utc)
    after_kickoff = dict(fixture, match_date="2025-04-20T18:00:00+00:00")
    third = persist_pre_match_snapshots(changed_history, [after_kickoff], tmp_path, now=after)
    assert third["skipped"] == 1
    assert path.read_text() == json.dumps(refreshed, ensure_ascii=False, indent=2) + "\n"
    assert refreshed["immutable_after_kickoff"] is True
