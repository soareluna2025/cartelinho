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
    assert report["opponent_strength"] == "not_adjusted_for_strength_of_opponents_faced"
    assert report["active_formula_changed"] is False


def test_database_feature_rows_fetches_before_reading_named_cursor_description():
    from unittest.mock import MagicMock, call, patch
    from backend.platform.benchmarks.mls_feature_data import database_feature_rows

    connection = MagicMock()
    connection.closed = 0
    cursor = MagicMock()
    cursor.description = None
    cursor.fetchmany.side_effect = [
        [(1, 2026, "2026-03-01", 10, 20, 1, 0, None, None, 1.2, 0.8,
          None, None, None, None, None, None, 5, 4)],
        [],
    ]
    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    connection.cursor.return_value = cursor_context
    columns = [
        ("fixture_id",), ("season",), ("match_day",), ("home_team_id",),
        ("away_team_id",), ("home_goals",), ("away_goals",),
        ("match_stats_home_xg",), ("match_stats_away_xg",),
        ("asa_home_xg",), ("asa_away_xg",), ("match_latitude",),
        ("match_longitude",), ("match_altitude_m",), ("away_home_latitude",),
        ("away_home_longitude",), ("away_home_altitude_m",),
        ("home_rest_days",), ("away_rest_days",),
    ]

    batches = [
        [(1, 2026, "2026-03-01", 10, 20, 1, 0, None, None, 1.2, 0.8,
          None, None, None, None, None, None, 5, 4)],
        [],
    ]

    def fetchmany(_size):
        result = batches.pop(0)
        if result:
            cursor.description = columns
        return result

    cursor.fetchmany.side_effect = fetchmany
    with patch(
        "backend.platform.benchmarks.mls_feature_data.connect_lambda_writer",
        return_value=connection,
    ):
        rows = list(database_feature_rows(2026))

    assert len(rows) == 1
    assert rows[0]["fixture_id"] == 1
    assert rows[0]["asa_xg_total"] == 2.0
    assert connection.mock_calls[0] == call.set_session(readonly=True)
    assert connection.rollback.called
    assert connection.close.called


def test_database_feature_rows_handles_empty_named_cursor_without_description():
    from unittest.mock import MagicMock, patch
    from backend.platform.benchmarks.mls_feature_data import database_feature_rows

    connection = MagicMock()
    connection.closed = 0
    cursor = MagicMock()
    cursor.description = None
    cursor.fetchmany.return_value = []
    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    connection.cursor.return_value = cursor_context

    with patch(
        "backend.platform.benchmarks.mls_feature_data.connect_lambda_writer",
        return_value=connection,
    ):
        assert list(database_feature_rows(2026)) == []

    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_previous_match_red_cards_penalties_and_known_absences_are_pre_match_features():
    row = add_derived_features({
        "home_previous_red_cards": 1,
        "away_previous_red_cards": 0,
        "home_previous_penalties": 0,
        "away_previous_penalties": 2,
        "home_absence_impact": 0.8,
        "away_absence_impact": 0.2,
    })
    assert row["previous_match_red_card_advantage"] == -1
    assert row["previous_match_penalty_advantage"] == 2
    assert abs(row["known_absence_advantage"] - 0.6) < 1e-9


def test_unknown_previous_match_events_or_absences_remain_missing_not_zero():
    row = add_derived_features({
        "home_previous_red_cards": None, "away_previous_red_cards": None,
        "home_previous_penalties": None, "away_previous_penalties": None,
    })
    assert row["previous_match_red_card_advantage"] is None
    assert row["previous_match_penalty_advantage"] is None
    assert row["known_absence_advantage"] is None


def test_feature_query_uses_only_previous_match_events_before_current_match_day():
    from backend.platform.benchmarks.mls_feature_data import FEATURE_QUERY
    assert "previous.match_date::date < m.match_date::date" in FEATURE_QUERY
    assert "usa_mls.match_events" in FEATURE_QUERY
    assert "event_type = 'Card'" in FEATURE_QUERY
    assert "detail IN ('Penalty', 'Missed Penalty')" in FEATURE_QUERY
