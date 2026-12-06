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
    """Run a leakage-safe chronological calculation over completed MLS matches.

    Matches sharing a calendar date are evaluated against the same prior-day
    history. Their scores enter team and league histories only after the whole
    date batch is calculated, because kickoff ordering is not guaranteed by
    the historical source.
    """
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

    date_batches: list[list[dict[str, Any]]] = []
    for row in matches:
        match_day = str(row["match_date"])[:10]
        if not date_batches or str(date_batches[-1][0]["match_date"])[:10] != match_day:
            date_batches.append([row])
        else:
            date_batches[-1].append(row)

    for batch in date_batches:
        # All matches on a calendar date use data available before that date.
        if prior_match_count >= 30:
            league_home_avg = prior_home_goals / prior_match_count
            league_away_avg = prior_away_goals / prior_match_count
            latest_league_home_avg = league_home_avg
            latest_league_away_avg = league_away_avg
            for row in batch:
                result = calculate_match_lambda(
                    row, history, league_home_avg, league_away_avg, config
                )
                if min(result["sample"].values()) >= 3:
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
            warmup_excluded += len(batch)

        # Only after calculating the full date batch may its scores update history.
        for row in batch:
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
    """Select the strongest window on a chronological 20% holdout.

    Each match Lambda is calculated only from earlier calendar dates. The
    latest holdout is used to compare candidate errors, and at least ten
    evaluated holdout matches are required before selecting a candidate.
    """
    source = [dict(row) for row in rows if _valid_match(dict(row))]
    source.sort(key=lambda r: (str(r["match_date"]), str(r.get("fixture_id", ""))))
    unique_days = sorted({str(row["match_date"])[:10] for row in source})
    split_index = max(1, int(len(unique_days) * 0.8)) if unique_days else 0
    validation_start = unique_days[split_index] if split_index < len(unique_days) else None

    results = [run_chronological_engine(source, cfg) for cfg in CANDIDATE_CONFIGS]
    candidate_results: list[dict[str, Any]] = []
    eligible: list[dict[str, Any]] = []
    for result in results:
        validation_rows = [
            row for row in result.get("lambda_rows", [])
            if validation_start is not None
            and str(row.get("match_date", ""))[:10] >= validation_start
        ]
        errors: list[float] = []
        signed: list[float] = []
        for row in validation_rows:
            errors.extend((
                abs(float(row["lambda_home"]) - float(row["score"]["home"])),
                abs(float(row["lambda_away"]) - float(row["score"]["away"])),
            ))
            signed.extend((
                float(row["lambda_home"]) - float(row["score"]["home"]),
                float(row["lambda_away"]) - float(row["score"]["away"]),
            ))
        metrics = None
        if len(validation_rows) >= 10:
            metrics = {
                "validation_matches": len(validation_rows),
                "evaluated_sides": len(errors),
                "mae_goals": round(_mean(errors), 5),
                "mean_bias_goals": round(_mean(signed), 5),
                "evaluation": "chronological_last_20_percent_holdout",
            }
        candidate = {
            "formula_version": result["formula_version"],
            "window": result.get("window"),
            "prior_matches": result.get("prior_matches"),
            "matches_loaded": result.get("matches_loaded"),
            "matches_calculated": result.get("matches_calculated"),
            "validation_matches": len(validation_rows),
            "metrics": metrics,
        }
        candidate_results.append(candidate)
        if metrics is not None:
            eligible.append(candidate)

    eligible.sort(key=lambda item: item["metrics"]["mae_goals"])
    best = eligible[0] if eligible else None
    return {
        "engine_id": "mls-usa",
        "learning_status": (
            "chronological_holdout_selection_complete"
            if best else "insufficient_validation_history"
        ),
        "promotion_status": (
            "auto_selected_for_active_calculation"
            if best else "no_candidate_selected_insufficient_validation"
        ),
        "selection_rule": "lowest_MAE_on_latest_20_percent_of_calendar_dates_minimum_10_matches",
        "validation_start_date": validation_start,
        "candidate_results": candidate_results,
        "best_candidate": (
            {
                "formula_version": best["formula_version"],
                "window": best["window"],
                "prior_matches": best["prior_matches"],
                "validation_matches": best["validation_matches"],
                "metrics": best["metrics"],
            } if best else None
        ),
        "note": (
            "Candidate selection uses the latest chronological holdout. "
            "This is internal historical validation, not an external "
            "independent release test or a forecast."
        ),
    }


def select_active_config(learning: dict[str, Any]) -> LambdaConfig:
    """Return the automatically selected candidate, or the safe W20 fallback."""
    selected = (learning.get("best_candidate") or {}).get("formula_version")
    return next(
        (config for config in CANDIDATE_CONFIGS if config.version == selected),
        CANDIDATE_CONFIGS[1],
    )

