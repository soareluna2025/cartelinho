"""Daily, immutable shadow predictions and post-match scoring in the isolated Lambda DB."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from math import sqrt
from typing import Any, Iterable

from psycopg2.extras import Json

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG, LambdaConfig, _poisson_deviance, calculate_fixture_lambda,
)
from backend.platform.db.lambda_database import connect_lambda_read_only, connect_lambda_writer

HISTORY_SQL = """
SELECT fixture_id, season, match_date::date AS match_day,
       home_team_id, away_team_id, home_goals, away_goals,
       competition_phase
FROM usa_mls.matches
WHERE league_id = 253 AND status_short = 'FT'
  AND competition_phase = 'regular_season'
  AND match_date IS NOT NULL
ORDER BY match_date, fixture_id
"""
UPCOMING_SQL = """
SELECT fixture_id, season, match_date, match_date::date AS match_day,
       home_team_id, away_team_id, competition_phase
FROM usa_mls.matches
WHERE league_id = 253 AND status_short = 'NS'
  AND competition_phase = 'regular_season'
  AND match_date >= CURRENT_DATE
ORDER BY match_date, fixture_id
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
) -> list[dict[str, Any]]:
    """Freeze active and candidate Lambdas using completed matches before kickoff day."""
    history = [dict(row) for row in history_rows]
    timestamp = snapshot_at or datetime.now(timezone.utc)
    output = []
    for fixture in upcoming_rows:
        fixture = dict(fixture)
        kickoff = fixture.get("match_date")
        if not kickoff or fixture.get("fixture_id") is None:
            continue
        active = calculate_fixture_lambda(history, fixture, ACTIVE_CONFIG)
        candidate = calculate_fixture_lambda(history, fixture, candidate_config)
        if active is None or candidate is None:
            continue
        baseline_home = float(active["baseline_home"])
        baseline_away = float(active["baseline_away"])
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
                "baseline_home": baseline_home,
                "baseline_away": baseline_away,
                "report": {
                    "sample": prediction.get("sample"),
                    "calculation_basis": "FT regular-season matches before fixture day",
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

    candidate_config = LambdaConfig(
        version=os.environ.get("LAMBDA_SHADOW_FORMULA_VERSION", "mls-shadow-w20-p12-v1"),
        window=int(os.environ.get("LAMBDA_SHADOW_WINDOW", "20")),
        prior_matches=float(os.environ.get("LAMBDA_SHADOW_PRIOR_MATCHES", "12")),
    )
    predictions = build_shadow_predictions(history, upcoming, candidate_config)
    writer = connect_lambda_writer()
    try:
        with writer.cursor() as cursor:
            cursor.execute(CREATE_SHADOW_TABLE_SQL)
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
