"""Competition-isolated, chronological Lambda engine for MLS.

Lambda v0.1 is an explicitly experimental goal-intensity function. It uses
only prior MLS scores, never xG or another competition. It emits Lambda values
for historical matches only; it does not create upcoming-match predictions.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class LambdaConfig:
    version: str = "mls-lambda-0.1.0"
    window: int = 20
    prior_matches: float = 8.0


CANDIDATE_CONFIGS = (
    LambdaConfig(window=10, prior_matches=8.0, version="mls-lambda-w10-p8"),
    LambdaConfig(window=20, prior_matches=8.0, version="mls-lambda-w20-p8"),
    LambdaConfig(window=30, prior_matches=8.0, version="mls-lambda-w30-p8"),
)


def _valid_match(row: dict[str, Any]) -> bool:
    try:
        hg, ag = row["home_goals"], row["away_goals"]
        return (
            bool(row.get("home_team")) and bool(row.get("away_team"))
            and row["home_team"] != row["away_team"]
            and isinstance(hg, int) and not isinstance(hg, bool) and hg >= 0
            and isinstance(ag, int) and not isinstance(ag, bool) and ag >= 0
            and bool(row.get("match_date"))
        )
    except (KeyError, TypeError):
        return False


def _team_rates(history: dict[tuple[str, str], deque], team: str, venue: str,
                league_average: float, prior: float) -> tuple[float, int]:
    rows = history[(team, venue)]
    n = len(rows)
    if n == 0:
        return league_average, 0
    goals = sum(rows)
    return (goals + prior * league_average) / (n + prior), n


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def calculate_match_lambda(
    row: dict[str, Any],
    history: dict[tuple[str, str], deque],
    league_home_avg: float,
    league_away_avg: float,
    config: LambdaConfig,
) -> dict[str, Any]:
    """Calculate a match's Lambda using only records already in history."""
    home, away = str(row["home_team"]), str(row["away_team"])
    home_attack, home_n = _team_rates(
        history, home, "home_scored", league_home_avg, config.prior_matches
    )
    home_defence, home_d_n = _team_rates(
        history, home, "home_conceded", league_away_avg, config.prior_matches
    )
    away_attack, away_n = _team_rates(
        history, away, "away_scored", league_away_avg, config.prior_matches
    )
    away_defence, away_d_n = _team_rates(
        history, away, "away_conceded", league_home_avg, config.prior_matches
    )
    lambda_home = league_home_avg * (home_attack / max(league_home_avg, 1e-9)) * (
        away_defence / max(league_home_avg, 1e-9)
    )
    lambda_away = league_away_avg * (away_attack / max(league_away_avg, 1e-9)) * (
        home_defence / max(league_away_avg, 1e-9)
    )
    rounded_home = round(lambda_home, 4)
    rounded_away = round(lambda_away, 4)
    return {
        "fixture_id": row.get("fixture_id"),
        "match_date": row.get("match_date"),
        "home_team": home,
        "away_team": away,
        "score": {"home": row["home_goals"], "away": row["away_goals"]},
        "lambda_home": rounded_home,
        "lambda_away": rounded_away,
        "lambda_total": round(rounded_home + rounded_away, 4),
        "sample": {
            "home_attack_matches": home_n,
            "home_defence_matches": home_d_n,
            "away_attack_matches": away_n,
            "away_defence_matches": away_d_n,
        },
        "formula_version": config.version,
        "calculation_basis": "prior_mls_matches_only",
    }


def run_chronological_engine(
    rows: Iterable[dict[str, Any]], config: LambdaConfig
) -> dict[str, Any]:
    """Run a leakage-safe chronological calculation over completed MLS matches."""
    matches = [dict(row) for row in rows if _valid_match(dict(row))]
    matches.sort(key=lambda r: (str(r["match_date"]), str(r.get("fixture_id", ""))))
    if len(matches) < 2:
        return {
            "engine_id": "mls-usa", "formula_version": config.version,
            "status": "insufficient_data", "matches_loaded": len(matches),
            "lambda_rows": [], "metrics": None,
        }

    history: dict[tuple[str, str], deque] = defaultdict(
        lambda: deque(maxlen=config.window)
    )
    calculated: list[dict[str, Any]] = []
    abs_errors: list[float] = []
    signed_errors: list[float] = []
    warmup_excluded = 0
    prior_home_goals = 0.0
    prior_away_goals = 0.0
    prior_match_count = 0
    latest_league_home_avg: float | None = None
    latest_league_away_avg: float | None = None

    for row in matches:
        # Use only the league baseline available before this match.
        # Wait for 30 earlier MLS observations; do not inject a guessed rate.
        if prior_match_count >= 30:
            league_home_avg = prior_home_goals / prior_match_count
            league_away_avg = prior_away_goals / prior_match_count
            latest_league_home_avg = league_home_avg
            latest_league_away_avg = league_away_avg
            result = calculate_match_lambda(
                row, history, league_home_avg, league_away_avg, config
            )
            min_history = min(result["sample"].values())
            if min_history >= 3:
                calculated.append(result)
                abs_errors.extend((
                    abs(result["lambda_home"] - row["home_goals"]),
                    abs(result["lambda_away"] - row["away_goals"]),
                ))
                signed_errors.extend((
                    result["lambda_home"] - row["home_goals"],
                    result["lambda_away"] - row["away_goals"],
                ))
            else:
                warmup_excluded += 1
        else:
            warmup_excluded += 1

        home, away = str(row["home_team"]), str(row["away_team"])
        history[(home, "home_scored")].append(float(row["home_goals"]))
        history[(home, "home_conceded")].append(float(row["away_goals"]))
        history[(away, "away_scored")].append(float(row["away_goals"]))
        history[(away, "away_conceded")].append(float(row["home_goals"]))
        prior_home_goals += float(row["home_goals"])
        prior_away_goals += float(row["away_goals"])
        prior_match_count += 1
    metrics = None
    if abs_errors:
        metrics = {
            "evaluated_sides": len(abs_errors),
            "mae_goals": round(_mean(abs_errors), 5),
            "mean_bias_goals": round(_mean(signed_errors), 5),
            "evaluation": "chronological_in_sample_diagnostic_not_release_validation",
        }
    latest = calculated[-1] if calculated else None
    return {
        "engine_id": "mls-usa",
        "formula_version": config.version,
        "status": "calculated" if calculated else "insufficient_history",
        "matches_loaded": len(matches),
        "matches_calculated": len(calculated),
        "warmup_excluded": warmup_excluded,
        "window": config.window,
        "prior_matches": config.prior_matches,
        "league_baseline": (
            {
                "home_goals_per_match": round(latest_league_home_avg, 5),
                "away_goals_per_match": round(latest_league_away_avg, 5),
            }
            if latest_league_home_avg is not None and latest_league_away_avg is not None
            else None
        ),
        "latest_historical_lambda": latest,
        "lambda_rows": calculated,
        "metrics": metrics,
    }


def select_candidate(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Compare fixed candidate windows; selection is diagnostic, not auto-promotion."""
    source = [dict(row) for row in rows]
    results = [run_chronological_engine(source, cfg) for cfg in CANDIDATE_CONFIGS]
    eligible = [r for r in results if r.get("metrics")]
    eligible.sort(key=lambda r: r["metrics"]["mae_goals"])
    return {
        "engine_id": "mls-usa",
        "learning_status": "candidate_comparison_complete" if eligible else "insufficient_data",
        "promotion_status": "not_promoted",
        "selection_rule": "lowest_chronological_diagnostic_mae",
        "candidate_results": [
            {
                "formula_version": r["formula_version"],
                "window": r["window"],
                "prior_matches": r["prior_matches"],
                "matches_loaded": r["matches_loaded"],
                "matches_calculated": r["matches_calculated"],
                "metrics": r["metrics"],
            }
            for r in results
        ],
        "best_candidate": (
            {
                "formula_version": eligible[0]["formula_version"],
                "window": eligible[0]["window"],
                "prior_matches": eligible[0]["prior_matches"],
                "metrics": eligible[0]["metrics"],
            } if eligible else None
        ),
        "note": (
            "This is an experimental diagnostic on historical MLS data. "
            "It is not a forecast, betting output, or independent release validation."
        ),
    }
