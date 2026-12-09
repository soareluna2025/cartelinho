"""Simultaneous, recency-weighted Poisson attack/defence ratings for MLS."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import exp, log
from typing import Any, Iterable

from backend.leagues.mls.engine import _day, _team_id


@dataclass(frozen=True)
class PoissonRatingConfig:
    version: str
    half_life_days: int
    prior_matches: float
    iterations: int = 20


def _normalise_geometric(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    geometric_mean = exp(
        sum(log(max(value, 1e-9)) for value in values.values()) / len(values)
    )
    return {
        team: min(2.5, max(0.4, value / max(geometric_mean, 1e-9)))
        for team, value in values.items()
    }


def _one_year_before(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:
        return day.replace(year=day.year - 1, day=28)


def fit_poisson_ratings(
    rows: Iterable[dict[str, Any]],
    as_of_day: date,
    league_home_mean: float,
    league_away_mean: float,
    config: PoissonRatingConfig,
) -> dict[str, Any] | None:
    """Fit team attack and defensive-vulnerability multipliers using only prior 24m.

    Home and away goal processes are fitted together by alternating Poisson
    coordinate updates. Exponential half-life weights model recency; Gamma-like
    pseudo-match mass shrinks sparse team ratings toward league average 1.0.
    """
    if config.half_life_days <= 0 or config.iterations <= 0:
        raise ValueError("half_life_days and iterations must be positive")
    home_mean = max(float(league_home_mean), 0.05)
    away_mean = max(float(league_away_mean), 0.05)
    cutoff = as_of_day - timedelta(days=730)
    observations: list[tuple[str, str, int, int, float, date]] = []
    weight_sum = weight_sq_sum = 0.0

    for row in rows:
        day_text = _day(row)
        try:
            match_day = date.fromisoformat(day_text)
            home = _team_id(row, "home")
            away = _team_id(row, "away")
            home_goals = int(row["home_goals"])
            away_goals = int(row["away_goals"])
        except (KeyError, TypeError, ValueError):
            continue
        if (
            match_day < cutoff or match_day >= as_of_day
            or not home or not away or home == away
            or home_goals < 0 or away_goals < 0
        ):
            continue
        age_days = max((as_of_day - match_day).days, 1)
        weight = exp(-0.6931471805599453 * age_days / config.half_life_days)
        observations.append((home, away, home_goals, away_goals, weight, match_day))
        weight_sum += weight
        weight_sq_sum += weight * weight

    if len(observations) < 30:
        return None

    teams = sorted({item[0] for item in observations} | {item[1] for item in observations})
    prior_mass = max(config.prior_matches, 0.0) * ((home_mean + away_mean) / 2.0)
    attack = {team: 1.0 for team in teams}
    defence_vulnerability = {team: 1.0 for team in teams}
    iterations_used = 0

    for iteration in range(config.iterations):
        attack_numerator = {team: prior_mass for team in teams}
        attack_denominator = {team: prior_mass for team in teams}
        for home, away, home_goals, away_goals, weight, _ in observations:
            attack_numerator[home] += weight * home_goals
            attack_denominator[home] += weight * home_mean * defence_vulnerability[away]
            attack_numerator[away] += weight * away_goals
            attack_denominator[away] += weight * away_mean * defence_vulnerability[home]

        next_attack = _normalise_geometric({
            team: attack_numerator[team] / max(attack_denominator[team], 1e-9)
            for team in teams
        })

        defence_numerator = {team: prior_mass for team in teams}
        defence_denominator = {team: prior_mass for team in teams}
        for home, away, home_goals, away_goals, weight, _ in observations:
            defence_numerator[away] += weight * home_goals
            defence_denominator[away] += weight * home_mean * next_attack[home]
            defence_numerator[home] += weight * away_goals
            defence_denominator[home] += weight * away_mean * next_attack[away]

        next_defence = _normalise_geometric({
            team: defence_numerator[team] / max(defence_denominator[team], 1e-9)
            for team in teams
        })
        max_change = max(
            [
                abs(log(max(next_attack[team], 1e-9) / max(attack[team], 1e-9)))
                for team in teams
            ] + [
                abs(log(max(next_defence[team], 1e-9) / max(defence_vulnerability[team], 1e-9)))
                for team in teams
            ]
        )
        attack, defence_vulnerability = next_attack, next_defence
        iterations_used = iteration + 1
        if max_change < 1e-5:
            break

    return {
        "formula_version": config.version,
        "attack": attack,
        "defence_vulnerability": defence_vulnerability,
        "defence_strength": {
            team: 1.0 / max(value, 1e-9)
            for team, value in defence_vulnerability.items()
        },
        "training_matches": len(observations),
        "effective_sample_size": (
            weight_sum * weight_sum / weight_sq_sum if weight_sq_sum > 0 else 0.0
        ),
        "training_start": min(item[5] for item in observations).isoformat(),
        "training_end": max(item[5] for item in observations).isoformat(),
        "as_of_day": as_of_day.isoformat(),
        "half_life_days": config.half_life_days,
        "prior_matches": config.prior_matches,
        "iterations": iterations_used,
        "league_home_mean": home_mean,
        "league_away_mean": away_mean,
        "home_advantage_ratio": home_mean / away_mean,
        "data_leakage": False,
    }


def predict_fixture_poisson(
    row: dict[str, Any],
    ratings: dict[str, Any],
) -> dict[str, Any] | None:
    """Predict home/away goals using fitted attack and opponent defence ratings."""
    home = _team_id(row, "home")
    away = _team_id(row, "away")
    if not home or not away:
        return None
    attack = ratings["attack"]
    defence = ratings["defence_vulnerability"]
    lambda_home = (
        ratings["league_home_mean"]
        * attack.get(home, 1.0)
        * defence.get(away, 1.0)
    )
    lambda_away = (
        ratings["league_away_mean"]
        * attack.get(away, 1.0)
        * defence.get(home, 1.0)
    )
    lambda_home = min(6.0, max(0.05, lambda_home))
    lambda_away = min(6.0, max(0.05, lambda_away))
    return {
        "lambda_home": lambda_home,
        "lambda_away": lambda_away,
        "lambda_total": lambda_home + lambda_away,
        "ratings": {
            "home_attack": attack.get(home, 1.0),
            "home_defence_strength": ratings["defence_strength"].get(home, 1.0),
            "away_attack": attack.get(away, 1.0),
            "away_defence_strength": ratings["defence_strength"].get(away, 1.0),
        },
        "home_advantage_ratio": ratings["home_advantage_ratio"],
        "training_matches": ratings["training_matches"],
        "effective_sample_size": ratings["effective_sample_size"],
        "formula_version": ratings.get("formula_version"),
    }
