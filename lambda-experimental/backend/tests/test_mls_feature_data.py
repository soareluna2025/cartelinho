from backend.platform.benchmarks.mls_feature_data import (
    add_derived_features,
    feature_availability_report,
    haversine_km,
)


def test_haversine_returns_reasonable_city_distance():
    distance = haversine_km(40.7128, -74.0060, 34.0522, -118.2437)
    assert distance is not None
    assert 3900 < distance < 4000


def test_haversine_rejects_missing_or_invalid_coordinates():
    assert haversine_km(None, 0, 1, 1) is None
    assert haversine_km(100, 0, 1, 1) is None


def test_feature_mapping_keeps_match_stats_and_asa_xg_separate():
    row = add_derived_features({
        "match_stats_home_xg": 1.4, "match_stats_away_xg": 0.8,
        "asa_home_xg": 1.1, "asa_away_xg": 0.9,
        "match_altitude_m": 1600, "away_home_altitude_m": 100,
        "away_home_latitude": 40.7, "away_home_longitude": -74.0,
        "match_latitude": 39.7, "match_longitude": -105.0,
        "home_rest_days": 7, "away_rest_days": 4,
    })
    assert row["match_stats_xg_total"] == 2.2
    assert row["asa_xg_total"] == 2.0
    assert row["altitude_difference_m"] == 1500
    assert row["rest_difference_days"] == 3
    assert row["away_travel_km"] is not None


def test_availability_report_exposes_each_feature_coverage_separately():
    report = feature_availability_report([
        {"match_stats_home_xg": 1.1, "match_stats_away_xg": 0.8,
         "asa_home_xg": None, "asa_away_xg": None,
         "match_altitude_m": 1200, "away_home_altitude_m": 100,
         "away_home_latitude": 40, "away_home_longitude": -75,
         "match_latitude": 39, "match_longitude": -104,
         "home_rest_days": 6, "away_rest_days": 4},
        {"match_stats_home_xg": None, "match_stats_away_xg": None,
         "asa_home_xg": 1.0, "asa_away_xg": 1.2,
         "match_altitude_m": None, "away_home_altitude_m": None,
         "away_home_latitude": None, "away_home_longitude": None,
         "match_latitude": None, "match_longitude": None,
         "home_rest_days": None, "away_rest_days": None},
    ])
    assert report["matches"] == 2
    assert report["match_stats_xg_complete"] == 1
    assert report["asa_xg_complete"] == 1
    assert report["altitude_complete"] == 1
    assert report["travel_distance_complete"] == 1
    assert report["rest_days_complete"] == 1
    assert report["opponent_strength"].startswith("already_in_active_formula")
    assert report["active_formula_changed"] is False
