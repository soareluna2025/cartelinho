from datetime import date, timedelta

from backend.platform.benchmarks.mls_poisson_ratings import (
    PoissonRatingConfig,
    fit_poisson_ratings,
    predict_fixture_poisson,
)


def _synthetic_rows():
    teams = ("A", "B", "C", "D")
    attack = {"A": 1.5, "B": 0.7, "C": 1.2, "D": 0.8}
    vulnerability = {"A": 0.65, "B": 1.45, "C": 0.85, "D": 1.15}
    rows = []
    as_of = date(2026, 12, 1)
    index = 0
    for home in teams:
        for away in teams:
            if home == away:
                continue
            for repeat in range(10):
                expected_home = 1.5 * attack[home] * vulnerability[away]
                expected_away = 1.1 * attack[away] * vulnerability[home]
                home_goals = int(expected_home) + int(
                    repeat % 10 < (expected_home - int(expected_home)) * 10
                )
                away_goals = int(expected_away) + int(
                    repeat % 10 < (expected_away - int(expected_away)) * 10
                )
                rows.append({
                    "fixture_id": index + 1,
                    "match_date": (as_of - timedelta(days=120 - index)).isoformat(),
                    "home_team_id": home,
                    "away_team_id": away,
                    "home_goals": home_goals,
                    "away_goals": away_goals,
                })
                index += 1
    return rows, as_of


def test_simultaneous_poisson_ratings_adjust_for_opponents_and_home_advantage():
    rows, as_of = _synthetic_rows()
    config = PoissonRatingConfig("test-ratings", 180, 8.0)
    ratings = fit_poisson_ratings(rows, as_of, 1.5, 1.1, config)

    assert ratings is not None
    assert ratings["training_matches"] == len(rows)
    assert ratings["formula_version"] == "test-ratings"
    assert ratings["data_leakage"] is False
    assert ratings["home_advantage_ratio"] == 1.5 / 1.1
    assert ratings["attack"]["A"] > ratings["attack"]["B"]
    assert ratings["defence_strength"]["A"] > ratings["defence_strength"]["B"]

    prediction = predict_fixture_poisson({
        "home_team_id": "A", "away_team_id": "B",
    }, ratings)
    assert prediction is not None
    assert prediction["formula_version"] == "test-ratings"
    assert prediction["lambda_home"] > prediction["lambda_away"]
    assert prediction["ratings"]["home_attack"] > prediction["ratings"]["away_attack"]


def test_poisson_ratings_exclude_same_day_and_future_results():
    rows, as_of = _synthetic_rows()
    config = PoissonRatingConfig("test-ratings", 180, 8.0)
    baseline = fit_poisson_ratings(rows, as_of, 1.5, 1.1, config)
    contaminated = rows + [
        {
            "fixture_id": 9000, "match_date": (as_of - timedelta(days=731)).isoformat(),
            "home_team_id": "A", "away_team_id": "B",
            "home_goals": 40, "away_goals": 0,
        },
        {
            "fixture_id": 9001, "match_date": as_of.isoformat(),
            "home_team_id": "A", "away_team_id": "B",
            "home_goals": 20, "away_goals": 0,
        },
        {
            "fixture_id": 9002, "match_date": (as_of + timedelta(days=1)).isoformat(),
            "home_team_id": "A", "away_team_id": "B",
            "home_goals": 30, "away_goals": 0,
        },
    ]
    after = fit_poisson_ratings(contaminated, as_of, 1.5, 1.1, config)

    assert baseline is not None and after is not None
    assert after["training_matches"] == baseline["training_matches"]
    assert after["attack"] == baseline["attack"]
    assert after["defence_vulnerability"] == baseline["defence_vulnerability"]


def test_recency_half_life_changes_effective_sample_weight():
    rows, as_of = _synthetic_rows()
    short = fit_poisson_ratings(
        rows, as_of, 1.5, 1.1, PoissonRatingConfig("short", 90, 8.0)
    )
    long = fit_poisson_ratings(
        rows, as_of, 1.5, 1.1, PoissonRatingConfig("long", 365, 8.0)
    )

    assert short is not None and long is not None
    assert short["effective_sample_size"] < long["effective_sample_size"]


def test_shrinkage_keeps_sparse_team_rating_near_league_average():
    rows, as_of = _synthetic_rows()
    rows.append({
        "fixture_id": 10000,
        "match_date": (as_of - timedelta(days=2)).isoformat(),
        "home_team_id": "rare",
        "away_team_id": "A",
        "home_goals": 4,
        "away_goals": 0,
    })
    ratings = fit_poisson_ratings(
        rows, as_of, 1.5, 1.1, PoissonRatingConfig("shrink", 180, 12.0)
    )

    assert ratings is not None
    assert 0.4 < ratings["attack"]["rare"] < 2.5
    assert abs(ratings["attack"]["rare"] - 1.0) < 1.0
