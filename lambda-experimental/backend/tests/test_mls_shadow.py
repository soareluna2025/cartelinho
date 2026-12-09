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
    start = datetime(2025, 6, 1)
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


def test_h2h_shadow_shrinkage_uses_only_recent_same_venue_prior_meetings():
    from backend.platform.benchmarks.mls_shadow import _apply_h2h_shrinkage

    fixture = {
        "match_day": "2026-03-01",
        "home_team_id": 1,
        "away_team_id": 2,
    }
    prior = [
        {"match_day": "2025-03-01", "home_team_id": 1, "away_team_id": 2,
         "home_goals": 3, "away_goals": 0},
        {"match_day": "2026-01-01", "home_team_id": 1, "away_team_id": 2,
         "home_goals": 2, "away_goals": 1},
        {"match_day": "2026-02-01", "home_team_id": 2, "away_team_id": 1,
         "home_goals": 0, "away_goals": 4},
        {"match_day": "2026-03-01", "home_team_id": 1, "away_team_id": 2,
         "home_goals": 9, "away_goals": 9},
        {"match_day": "2026-03-02", "home_team_id": 1, "away_team_id": 2,
         "home_goals": 9, "away_goals": 9},
        {"match_day": "2024-01-01", "home_team_id": 1, "away_team_id": 2,
         "home_goals": 9, "away_goals": 9},
    ]
    base = {"lambda_home": 1.5, "lambda_away": 1.0, "lambda_total": 2.5}
    adjusted, report = _apply_h2h_shrinkage(fixture, prior, base)

    assert report["matches"] == 2
    assert 0 < report["weight"] <= 0.35
    assert adjusted["lambda_home"] > base["lambda_home"]
    assert adjusted["lambda_away"] < base["lambda_away"]
    assert abs(adjusted["lambda_total"] - adjusted["lambda_home"] - adjusted["lambda_away"]) < 1e-9


def test_shadow_score_reports_paired_deviance_ci_and_actual_goal_means():
    records = [
        {"fixture_id": 1, "kickoff": "2026-03-01T18:00:00+00:00", "prediction_role": "active", "actual_home_goals": 2, "actual_away_goals": 1,
         "lambda_home": 1.5, "lambda_away": 1.0, "baseline_home": 1.4, "baseline_away": 1.1},
        {"fixture_id": 1, "kickoff": "2026-03-01T18:00:00+00:00", "prediction_role": "candidate", "actual_home_goals": 2, "actual_away_goals": 1,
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
        for fixture_id, (home_goals, away_goals) in enumerate(((2, 1), (1, 0)), start=1):
            records.append({
                "fixture_id": fixture_id,
                "kickoff": f"2026-03-0{fixture_id}T18:00:00+00:00",
                "prediction_role": role,
                "actual_home_goals": home_goals, "actual_away_goals": away_goals,
                "lambda_home": home_lambda, "lambda_away": away_lambda,
                "baseline_home": 1.3, "baseline_away": 1.0,
            })
    report = paired_shadow_metrics(records)
    assert report["paired_comparison"]["candidate"]["n"] == 2
    assert report["paired_comparison"]["candidate"]["ci95"] is not None


def test_shadow_configuration_uses_only_calibration_selected_parameters():
    from backend.platform.benchmarks.mls_shadow import select_shadow_configuration

    report = {
        "feature_benchmark": {
            "eligibility_all_three_seasons": {
                "asa_xg_blend": {"eligible_all_test_seasons": True},
                "match_stats_xg_blend": {"eligible_all_test_seasons": True},
                "rest_days_difference": {"eligible_all_test_seasons": True},
                "known_absence_advantage": {"eligible_all_test_seasons": False},
                "opponent_strength": {"eligible_all_test_seasons": True},
            },
            "results": [{
                "season": 2026,
                "features": {
                    "asa_xg_blend": {
                        "status": "evaluated", "eligible_in_test": True,
                        "selected_parameter": 0.5,
                        "validation": {"model_poisson_deviance_per_match": 1.8},
                    },
                    "match_stats_xg_blend": {
                        "status": "evaluated", "eligible_in_test": True,
                        "selected_parameter": 0.25,
                        "validation": {"model_poisson_deviance_per_match": 1.9},
                    },
                    "rest_days_difference": {
                        "status": "evaluated", "eligible_in_test": True,
                        "selected_parameter": 0.05,
                    },
                    "known_absence_advantage": {
                        "status": "insufficient_validation_feature_coverage",
                        "eligible_in_test": False, "selected_parameter": None,
                    },
                },
            }],
            "opponent_strength_results": [{
                "season": 2026,
                "status": "evaluated", "eligible_in_test": True,
                "selected_parameters": {"decay": 0.85, "prior_matches": 10},
            }],
        }
    }
    selected = select_shadow_configuration(report)
    assert selected["xg_source"] == "asa"
    assert selected["xg_weight"] == 0.5
    assert selected["opponent_decay"] == 0.85
    assert selected["opponent_prior_matches"] == 10
    assert selected["feature_weights"] == {"rest_days_difference": 0.05}
    assert selected["calibration_season"] == 2026


def test_shadow_configuration_uses_safe_defaults_without_calibration():
    from backend.platform.benchmarks.mls_shadow import select_shadow_configuration

    selected = select_shadow_configuration(None)
    assert selected["xg_source"] == "asa"
    assert selected["xg_weight"] == 0.5
    assert selected["feature_weights"] == {}
    assert selected["selection_source"] == "safe_defaults_no_completed_calibration"


def test_shadow_candidate_can_use_combined_xg_source_and_prior_season_e3_parameters():
    history = _shadow_history()
    for row in history:
        row["match_stats_home_xg"] = row["home_goals"] - 0.1
        row["match_stats_away_xg"] = max(0.1, row["away_goals"] - 0.1)
        row["asa_home_xg"] = row["home_goals"] + 0.1
        row["asa_away_xg"] = max(0.1, row["away_goals"] + 0.1)
    fixture = {
        "fixture_id": 9002,
        "season": 2026,
        "match_date": "2026-03-01T18:00:00+00:00",
        "match_day": "2026-03-01",
        "home_team_id": 1,
        "away_team_id": 2,
        "competition_phase": "regular_season",
    }
    rows = build_shadow_predictions(
        history, [fixture], LambdaConfig(version="shadow-combined", prior_matches=10),
        snapshot_at=datetime(2026, 2, 28, tzinfo=timezone.utc),
        xg_source="combined", xg_weight=0.5,
        opponent_decay=0.85, opponent_prior_matches=10,
    )
    candidate = next(row for row in rows if row["prediction_role"] == "candidate")
    assert candidate["report"]["xg_source"] == "combined"
    assert candidate["report"]["opponent_decay"] == 0.85
    assert candidate["report"]["opponent_prior_matches"] == 10
    assert candidate["report"]["opponent_strength_adjusted"] is True


def test_shadow_does_not_create_snapshot_at_or_after_kickoff():
    history = _shadow_history()
    fixture = {
        "fixture_id": 9003, "season": 2026,
        "match_date": "2026-03-01T18:00:00+00:00",
        "match_day": "2026-03-01", "home_team_id": 1, "away_team_id": 2,
    }
    rows = build_shadow_predictions(
        history, [fixture], LambdaConfig(version="shadow-time-guard"),
        snapshot_at=datetime(2026, 3, 1, 18, 0, tzinfo=timezone.utc),
    )
    assert rows == []


def test_shadow_metrics_exclude_unpaired_fixtures():
    paired = []
    for role in ("active", "candidate"):
        paired.append({
            "fixture_id": 1, "kickoff": "2026-03-01T18:00:00+00:00",
            "prediction_role": role, "actual_home_goals": 2, "actual_away_goals": 1,
            "lambda_home": 1.5, "lambda_away": 1.0,
            "baseline_home": 1.4, "baseline_away": 1.1,
        })
    paired.append({
        "fixture_id": 2, "kickoff": "2026-03-02T18:00:00+00:00",
        "prediction_role": "active", "actual_home_goals": 0, "actual_away_goals": 0,
        "lambda_home": 1.5, "lambda_away": 1.0,
        "baseline_home": 1.4, "baseline_away": 1.1,
    })
    report = paired_shadow_metrics(paired)
    assert report["paired_fixtures"] == 1
    assert report["paired_comparison"]["active"]["n"] == 1
    assert report["paired_comparison"]["candidate"]["n"] == 1


def test_daily_shadow_uses_lambda_sync_identity_but_enforces_read_only_source_transaction(monkeypatch):
    from unittest.mock import MagicMock
    from backend.platform.benchmarks import mls_shadow

    read_connection = MagicMock()
    read_connection.closed = 0
    writer_connection = MagicMock()
    writer_connection.closed = 0
    cursor = MagicMock()
    cursor.rowcount = 0
    cursor.description = [("fixture_id",)]
    cursor.fetchall.return_value = []
    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    writer_connection.cursor.return_value = cursor_context
    connections = iter([read_connection, writer_connection])
    monkeypatch.setattr(mls_shadow, "connect_lambda_writer", lambda: next(connections))
    monkeypatch.setattr(mls_shadow, "_fetch_all", lambda connection, sql: [])
    monkeypatch.setattr(mls_shadow, "build_shadow_predictions", lambda *args, **kwargs: [])

    report = mls_shadow.run_shadow_cycle()
    read_connection.set_session.assert_called_once_with(readonly=True)
    read_connection.rollback.assert_called_once()
    read_connection.close.assert_called_once()
    writer_connection.commit.assert_called_once()
    assert report["read_only_source"] is True
