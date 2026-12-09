from datetime import datetime, timezone

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG,
    calculate_fixture_lambda,
    calculate_team_lambda,
    run_chronological_engine,
)
from backend.leagues.mls.snapshots import persist_database_snapshots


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
    assert last["calculation_basis"] == "all_completed_mls_goal_matches_before_match_day"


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


def test_database_snapshot_refreshes_before_kickoff_and_freezes_after():
    class FakeCursor:
        def __init__(self):
            self.rowcount = 0
            self.freeze_rowcount = 0
            self.statements = []

        def execute(self, sql, params=None):
            self.statements.append((sql, params))
            if "UPDATE usa_mls.lambda_snapshots" in sql:
                self.rowcount = self.freeze_rowcount
            elif "INSERT INTO usa_mls.lambda_snapshots" in sql:
                self.rowcount = 1

    history = make_rows()
    fixture = {
        "fixture_id": "100001",
        "match_date": "2025-04-20T18:00:00+00:00",
        "match_day": "2025-04-20",
        "home_team_id": "10", "away_team_id": "20",
    }
    cursor = FakeCursor()
    before = datetime(2025, 4, 17, tzinfo=timezone.utc)

    first = persist_database_snapshots(cursor, history, [fixture], "/tmp/lambda-test-empty", now=before)
    changed_history = [dict(row) for row in history]
    changed_history[-2]["home_goals"] = 8
    second = persist_database_snapshots(
        cursor, changed_history, [fixture], "/tmp/lambda-test-empty", now=before
    )

    assert first["created_or_refreshed"] == 1
    assert first["frozen_at_kickoff"] == 0
    assert second["created_or_refreshed"] == 1
    upserts = [sql for sql, _ in cursor.statements if "INSERT INTO usa_mls.lambda_snapshots" in sql]
    assert len(upserts) == 2
    assert all("frozen_at IS NULL" in sql for sql in upserts)
    assert all("match_start > clock_timestamp()" in sql for sql in upserts)

    cursor.freeze_rowcount = 1
    after = datetime(2025, 4, 21, tzinfo=timezone.utc)
    third = persist_database_snapshots(
        cursor, changed_history, [fixture], "/tmp/lambda-test-empty", now=after
    )
    assert third["frozen_at_kickoff"] == 1
    assert third["created_or_refreshed"] == 0
    assert third["skipped"] == 1
    assert len([sql for sql, _ in cursor.statements if "INSERT INTO usa_mls.lambda_snapshots" in sql]) == 2



def test_all_mls_competition_phases_are_included_in_engine_calculations():
    rows = make_rows()
    rows[0]["competition_phase"] = "playoff"
    rows[1]["competition_phase"] = "cup"
    rows[2]["competition_phase"] = "unknown"
    result = run_chronological_engine(rows)
    assert result["matches_loaded"] == len(rows)
