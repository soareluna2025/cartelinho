"""Chronological MLS Lambda engine using team IDs and a fixed active formula."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from math import log
from typing import Any, Iterable


@dataclass(frozen=True)
class LambdaConfig:
    version: str = "mls-lambda-w20-p8-v1"
    window: int = 20
    prior_matches: float = 8.0


ACTIVE_CONFIG = LambdaConfig()
CANDIDATE_CONFIGS = (
    LambdaConfig(version="mls-lambda-w10-p8-diagnostic", window=10),
    ACTIVE_CONFIG,
    LambdaConfig(version="mls-lambda-w30-p8-diagnostic", window=30),
)


def _team_id(row: dict[str, Any], side: str) -> str | None:
    value = row.get(f"{side}_team_id")
    if value is None:
        value = row.get(f"{side}_team")
    return str(value) if value is not None and str(value).strip() else None


def _day(row: dict[str, Any]) -> str:
    value = row.get("match_day") or row.get("match_date")
    return str(value)[:10] if value else ""


def _valid_match(row: dict[str, Any]) -> bool:
    try:
        home, away = _team_id(row, "home"), _team_id(row, "away")
        hg, ag = row["home_goals"], row["away_goals"]
        return bool(home and away and home != away and _day(row)
                    and isinstance(hg, int) and not isinstance(hg, bool) and hg >= 0
                    and isinstance(ag, int) and not isinstance(ag, bool) and ag >= 0)
    except (KeyError, TypeError):
        return False


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _rate(history: dict[tuple[str, str], deque], team: str, venue: str,
          league_average: float, prior: float) -> tuple[float, int]:
    values = history[(team, venue)]
    n = len(values)
    if n == 0:
        return league_average, 0
    return (sum(values) + prior * league_average) / (n + prior), n


def _poisson_deviance(actual: int, expected: float) -> float:
    mu = max(float(expected), 1e-9)
    if actual == 0:
        return 2.0 * mu
    return 2.0 * (actual * log(actual / mu) - (actual - mu))


def _calculate_from_state(row: dict[str, Any],
                          history: dict[tuple[str, str], deque],
                          league_home_avg: float, league_away_avg: float,
                          config: LambdaConfig) -> dict[str, Any] | None:
    home, away = _team_id(row, "home"), _team_id(row, "away")
    if not home or not away:
        return None
    home_attack, home_n = _rate(history, home, "home_scored", league_home_avg, config.prior_matches)
    home_defence, home_d_n = _rate(history, home, "home_conceded", league_away_avg, config.prior_matches)
    away_attack, away_n = _rate(history, away, "away_scored", league_away_avg, config.prior_matches)
    away_defence, away_d_n = _rate(history, away, "away_conceded", league_home_avg, config.prior_matches)
    samples = (home_n, home_d_n, away_n, away_d_n)
    if min(samples) < 3:
        return None
    lambda_home = league_home_avg * (home_attack / max(league_home_avg, 1e-9)) * (away_defence / max(league_home_avg, 1e-9))
    lambda_away = league_away_avg * (away_attack / max(league_away_avg, 1e-9)) * (home_defence / max(league_away_avg, 1e-9))
    home_away_rate, home_away_n = _rate(history, home, "away_scored", league_away_avg, config.prior_matches)
    away_home_rate, away_home_n = _rate(history, away, "home_scored", league_home_avg, config.prior_matches)
    team_home = round((home_attack + home_away_rate) / 2, 4) if min(home_n, home_away_n) >= 3 else None
    team_away = round((away_attack + away_home_rate) / 2, 4) if min(away_n, away_home_n) >= 3 else None
    lh, la = round(lambda_home, 4), round(lambda_away, 4)
    return {
        "fixture_id": str(row.get("fixture_id")) if row.get("fixture_id") is not None else None,
        "match_date": str(row.get("match_date") or ""),
        "match_day": _day(row),
        "home_team_id": home,
        "away_team_id": away,
        "lambda_home": lh,
        "lambda_away": la,
        "lambda_total": round(lh + la, 4),
        "lambda_home_team": team_home,
        "lambda_away_team": team_away,
        "sample": {"home_attack": home_n, "home_defence": home_d_n,
                   "away_attack": away_n, "away_defence": away_d_n},
        "baseline_home": round(league_home_avg, 6),
        "baseline_away": round(league_away_avg, 6),
        "formula_version": config.version,
        "calculation_basis": "fixtures_history_FT_before_match_day",
    }


def _append_batch(history: dict[tuple[str, str], deque], batch: list[dict[str, Any]],
                  totals: list[float]) -> None:
    for row in batch:
        home, away = _team_id(row, "home"), _team_id(row, "away")
        hg, ag = float(row["home_goals"]), float(row["away_goals"])
        history[(home, "home_scored")].append(hg)
        history[(home, "home_conceded")].append(ag)
        history[(away, "away_scored")].append(ag)
        history[(away, "away_conceded")].append(hg)
        totals[0] += hg
        totals[1] += ag
        totals[2] += 1


def _group_by_day(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    batches: list[list[dict[str, Any]]] = []
    for row in rows:
        day = _day(row)
        if not batches or _day(batches[-1][0]) != day:
            batches.append([row])
        else:
            batches[-1].append(row)
    return batches


def run_chronological_engine(rows: Iterable[dict[str, Any]],
                             config: LambdaConfig = ACTIVE_CONFIG) -> dict[str, Any]:
    """Calculate historical match Lambda without same-day or future leakage."""
    matches = [dict(row) for row in rows if _valid_match(dict(row))]
    matches.sort(key=lambda r: (_day(r), str(r.get("fixture_id", ""))))
    if len(matches) < 2:
        return {"engine_id": "mls-usa", "formula_version": config.version,
                "status": "insufficient_data", "matches_loaded": len(matches),
                "lambda_rows": [], "metrics": None, "league_baseline": None}
    history: dict[tuple[str, str], deque] = defaultdict(lambda: deque(maxlen=config.window))
    totals = [0.0, 0.0, 0.0]
    calculated: list[dict[str, Any]] = []
    warmup_excluded = 0
    for batch in _group_by_day(matches):
        count = int(totals[2])
        if count >= 30:
            mu_home, mu_away = totals[0] / count, totals[1] / count
            for row in batch:
                result = _calculate_from_state(row, history, mu_home, mu_away, config)
                if result is None:
                    warmup_excluded += 1
                    continue
                result["score"] = {"home": row["home_goals"], "away": row["away_goals"]}
                calculated.append(result)
        else:
            warmup_excluded += len(batch)
        _append_batch(history, batch, totals)

    deviance_model: list[float] = []
    deviance_baseline: list[float] = []
    for item in calculated:
        score = item["score"]
        deviance_model.append(
            _poisson_deviance(score["home"], item["lambda_home"]) +
            _poisson_deviance(score["away"], item["lambda_away"])
        )
        deviance_baseline.append(
            _poisson_deviance(score["home"], item["baseline_home"]) +
            _poisson_deviance(score["away"], item["baseline_away"])
        )
    model = _mean(deviance_model) if deviance_model else None
    baseline = _mean(deviance_baseline) if deviance_baseline else None
    improvement = ((baseline - model) / baseline * 100.0
                   if model is not None and baseline and baseline > 0 else None)
    latest_baseline = None
    if totals[2] >= 1:
        latest_baseline = {"home_goals_per_match": round(totals[0] / totals[2], 5),
                           "away_goals_per_match": round(totals[1] / totals[2], 5)}
    return {
        "engine_id": "mls-usa", "formula_version": config.version,
        "status": "calculated" if calculated else "insufficient_history",
        "matches_loaded": len(matches), "matches_calculated": len(calculated),
        "warmup_excluded": warmup_excluded, "window": config.window,
        "prior_matches": config.prior_matches, "league_baseline": latest_baseline,
        "latest_historical_lambda": calculated[-1] if calculated else None,
        "lambda_rows": calculated,
        "metrics": {
            "evaluated_matches": len(calculated),
            "poisson_deviance_per_match": round(model, 6) if model is not None else None,
            "league_mean_baseline_deviance_per_match": round(baseline, 6) if baseline is not None else None,
            "improvement_vs_league_mean_pct": round(improvement, 3) if improvement is not None else None,
            "metric": "mean_two_sided_poisson_deviance_lower_is_better",
        },
    }


def calculate_fixture_lambda(history_rows: Iterable[dict[str, Any]],
                              fixture: dict[str, Any],
                              config: LambdaConfig = ACTIVE_CONFIG) -> dict[str, Any] | None:
    """Calculate a scheduled fixture using only FT matches before its UTC day."""
    if not _day(fixture):
        return None
    prior = [dict(row) for row in history_rows
             if _valid_match(dict(row)) and _day(dict(row)) < _day(fixture)]
    prior.sort(key=lambda r: (_day(r), str(r.get("fixture_id", ""))))
    if len(prior) < 30:
        return None
    history: dict[tuple[str, str], deque] = defaultdict(lambda: deque(maxlen=config.window))
    totals = [0.0, 0.0, 0.0]
    for batch in _group_by_day(prior):
        _append_batch(history, batch, totals)
    count = int(totals[2])
    if count < 30:
        return None
    return _calculate_from_state(fixture, history, totals[0] / count, totals[1] / count, config)


def calculate_team_lambda(history_rows: Iterable[dict[str, Any]], team_id: Any,
                          as_of_day: str | None = None,
                          config: LambdaConfig = ACTIVE_CONFIG) -> float | None:
    """Team Lambda is the mean of smoothed home-scored and away-scored rates."""
    cutoff = as_of_day or datetime.now(timezone.utc).date().isoformat()
    rows = [dict(row) for row in history_rows
            if _valid_match(dict(row)) and _day(dict(row)) < cutoff]
    rows.sort(key=lambda r: (_day(r), str(r.get("fixture_id", ""))))
    if len(rows) < 30:
        return None
    history: dict[tuple[str, str], deque] = defaultdict(lambda: deque(maxlen=config.window))
    totals = [0.0, 0.0, 0.0]
    for batch in _group_by_day(rows):
        _append_batch(history, batch, totals)
    count = int(totals[2])
    mu_home, mu_away = totals[0] / count, totals[1] / count
    team = str(team_id)
    home_rate, home_n = _rate(history, team, "home_scored", mu_home, config.prior_matches)
    away_rate, away_n = _rate(history, team, "away_scored", mu_away, config.prior_matches)
    if min(home_n, away_n) < 3:
        return None
    return round((home_rate + away_rate) / 2, 4)


def select_active_config(_learning: dict[str, Any] | None = None) -> LambdaConfig:
    """Active formula is deliberately fixed; experiments cannot auto-promote."""
    return ACTIVE_CONFIG
