from datetime import datetime, timezone, timedelta
from pathlib import Path

from backend.leagues.mls.engine import LambdaConfig
from backend.platform.benchmarks.mls_shadow import (
    INSERT_SHADOW_SQL,
    SCORE_SHADOW_SQL,
    build_shadow_predictions,
    paired_shadow_metrics,
)


def _shadow_history():
    rows = []
    start = datetime(2024, 1, 1)
    for index in range(50):
        day = (start + timedelta(days=index * 3)).date().isoformat()
        home, away = (1, 2) if index % 2 == 0 else (2, 1)
        rows.append({
            "fixture_id": index + 1,
            "season": 2024,
            "match_day": day,
            "home_team_id": home,
            "away_team_id": away,
            "home_goals": 2 if home == 1 else 1,
            "away_goals": 0 if away == 2 else 1,
            "competition_phase": "regular_season",
        })
    return rows


def test_shadow_snapshots_active_and_candidate_using_only_prior_fixtures():
    history = _shadow_history()
    fixture = {
        "fixture_id": 9001,
        "season": 2026,
        "match_date": "2026-03-01T18:00:00+00:00",
        "match_day": "2026-03-01",
        "home_team_id": 1,
        "away_team_id": 2,
        "competition_phase": "regular_season",
    }
    snapshot_at = datetime(2026, 2, 28, tzinfo=timezone.utc)
    rows = build_shadow_predictions(
        history, [fixture], LambdaConfig(version="shadow-test-p12", prior_matches=12),
        snapshot_at=snapshot_at,
    )
    assert [row["prediction_role"] for row in rows] == ["active", "candidate"]
    assert rows[0]["fixture_id"] == 9001
    assert rows[0]["snapshot_at"] == snapshot_at
    assert all(row["report"]["data_leakage"] is False for row in rows)
    assert all(row["lambda_home"] > 0 and row["lambda_away"] > 0 for row in rows)
    assert rows[0]["formula_version"] != rows[1]["formula_version"]


def test_shadow_score_reports_paired_deviance_ci_and_actual_goal_means():
    records = [
        {"prediction_role": "active", "actual_home_goals": 2, "actual_away_goals": 1,
         "lambda_home": 1.5, "lambda_away": 1.0, "baseline_home": 1.4, "baseline_away": 1.1},
        {"prediction_role": "candidate", "actual_home_goals": 2, "actual_away_goals": 1,
         "lambda_home": 1.7, "lambda_away": 0.9, "baseline_home": 1.4, "baseline_away": 1.1},
    ]
    report = paired_shadow_metrics(records)
    assert report["paired_comparison"]["active"]["n"] == 1
    assert report["paired_comparison"]["candidate"]["n"] == 1
    assert report["paired_comparison"]["active"]["mean_actual_home_goals"] == 2.0
    assert report["paired_comparison"]["candidate"]["mean_actual_away_goals"] == 1.0
    assert report["paired_comparison"]["candidate"]["ci95"] is None
    assert report["promotion_decision"] == "not_authorized"


def test_shadow_sql_freezes_snapshots_and_scores_only_unscored_rows():
    assert "ON CONFLICT" in INSERT_SHADOW_SQL and "DO NOTHING" in INSERT_SHADOW_SQL
    assert "actual_home_goals IS NULL" in SCORE_SHADOW_SQL
    migration = (Path(__file__).resolve().parents[2] / "deploy" / "sql" / "007-mls-shadow-predictions.sql").read_text()
    assert "CREATE TABLE IF NOT EXISTS usa_mls.shadow_predictions" in migration
    assert "OWNER TO lambda_sync" in migration


def test_shadow_confidence_interval_is_calculated_only_with_multiple_matches():
    records = []
    for role, home_lambda, away_lambda in (
        ("active", 1.4, 1.1), ("candidate", 1.6, 0.9),
    ):
        for home_goals, away_goals in ((2, 1), (1, 0)):
            records.append({
                "prediction_role": role,
                "actual_home_goals": home_goals, "actual_away_goals": away_goals,
                "lambda_home": home_lambda, "lambda_away": away_lambda,
                "baseline_home": 1.3, "baseline_away": 1.0,
            })
    report = paired_shadow_metrics(records)
    assert report["paired_comparison"]["candidate"]["n"] == 2
    assert report["paired_comparison"]["candidate"]["ci95"] is not None
