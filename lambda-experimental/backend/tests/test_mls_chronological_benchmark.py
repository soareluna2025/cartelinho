from datetime import date, timedelta
from unittest.mock import call, MagicMock, patch

from backend.platform.benchmarks.mls_chronological import (
    _database_rows,
    _eligible_candidate_versions,
    evaluate_season,
)


def _rows():
    rows = []
    fixture_id = 1
    for season in (2022, 2023, 2024, 2025, 2026):
        start = date(season, 3, 1)
        for index in range(40):
            day = start + timedelta(days=index)
            home = 1 if index % 2 == 0 else 2
            away = 2 if home == 1 else 1
            rows.append({
                "fixture_id": fixture_id,
                "season": season,
                "match_date": day.isoformat(),
                "home_team_id": home,
                "home_team_name": f"Team {home}",
                "away_team_id": away,
                "away_team_name": f"Team {away}",
                "home_goals": 1 + (index % 3 == 0),
                "away_goals": 1 if index % 4 == 0 else 0,
            })
            fixture_id += 1
    return rows


def test_each_test_season_uses_only_previous_season_for_parameter_selection():
    rows = _rows()
    report = evaluate_season(lambda maximum: [row for row in rows if row["season"] <= maximum], 2025)

    assert report["status"] == "evaluated"
    assert report["season"] == 2025
    assert report["validation_season"] == 2024
    assert report["training_cutoff"] == "2024-04-09"
    assert report["training_cutoff"] < report["evaluation_start"]
    assert report["data_leakage"] is False
    assert report["baseline_window"] == "previous_12_calendar_months"
    assert report["active_formula_changed"] is False
    assert report["formula_approval_required_before_promotion"] is True


def test_future_test_results_cannot_change_prior_validation_or_selected_parameters():
    rows = _rows()
    normal = evaluate_season(lambda maximum: [row for row in rows if row["season"] <= maximum], 2025)

    altered = []
    for row in rows:
        changed = dict(row)
        if changed["season"] == 2025:
            changed["home_goals"] = 6
            changed["away_goals"] = 5
        altered.append(changed)
    changed_report = evaluate_season(
        lambda maximum: [row for row in altered if row["season"] <= maximum], 2025
    )

    assert normal["selected_parameters"] == changed_report["selected_parameters"]
    assert normal["validation"] == changed_report["validation"]
    assert normal["test"] != changed_report["test"]


def test_2024_uses_2023_validation_and_does_not_read_later_seasons():
    rows = _rows()
    report = evaluate_season(lambda maximum: [row for row in rows if row["season"] <= maximum], 2024)
    assert report["validation_season"] == 2023
    assert report["training_cutoff"] == "2023-04-09"
    assert report["source_rows_in_test_season"] == 40
    assert report["data_leakage"] is False


def test_missing_validation_season_falls_back_to_fixed_active_formula():
    rows = [row for row in _rows() if row["season"] != 2023]
    report = evaluate_season(lambda maximum: [row for row in rows if row["season"] <= maximum], 2024)
    assert report["selection_status"] == "fallback_active_no_12m_candidate_beats_active_and_baseline"
    assert report["selected_parameters"]["formula_version"] == "mls-lambda-w20-p8-all-phases-v2"
    assert report["active_formula_changed"] is False



def test_database_reader_sets_read_only_before_opening_named_cursor():
    connection = MagicMock()
    connection.closed = 0
    cursor = MagicMock()
    cursor.description = [("fixture_id",)]
    cursor.fetchmany.return_value = []
    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    connection.cursor.return_value = cursor_context

    with patch(
        "backend.platform.benchmarks.mls_chronological.connect_lambda_writer",
        return_value=connection,
    ):
        assert list(_database_rows(2026)) == []

    assert connection.mock_calls[0] == call.set_session(readonly=True)
    assert connection.mock_calls[1] == call.cursor(name="lambda_benchmark_2026")
    cursor.execute.assert_called_once()
    assert "SET TRANSACTION READ ONLY" not in cursor.execute.call_args.args[0]
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()



def test_database_reader_fetches_before_reading_named_cursor_description():
    connection = MagicMock()
    connection.closed = 0
    cursor = MagicMock()
    cursor.description = None
    columns = [
        ("fixture_id",), ("season",), ("match_date",), ("home_team_id",),
        ("home_team_name",), ("away_team_id",), ("away_team_name",),
        ("home_goals",), ("away_goals",),
    ]
    batches = [[(1, 2026, date(2026, 3, 1), 10, "Home", 20, "Away", 2, 1)], []]

    def fetchmany(_size):
        batch = batches.pop(0)
        if batch:
            cursor.description = columns
        return batch

    cursor.fetchmany.side_effect = fetchmany
    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    connection.cursor.return_value = cursor_context

    with patch(
        "backend.platform.benchmarks.mls_chronological.connect_lambda_writer",
        return_value=connection,
    ):
        rows = list(_database_rows(2026))

    assert rows == [{
        "fixture_id": 1,
        "season": 2026,
        "match_date": date(2026, 3, 1),
        "home_team_id": 10,
        "home_team_name": "Home",
        "away_team_id": 20,
        "away_team_name": "Away",
        "home_goals": 2,
        "away_goals": 1,
    }]
    assert connection.mock_calls[0] == call.set_session(readonly=True)
    assert connection.mock_calls[1] == call.cursor(name="lambda_benchmark_2026")
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_database_reader_handles_empty_named_cursor_without_description():
    connection = MagicMock()
    connection.closed = 0
    cursor = MagicMock()
    cursor.description = None
    cursor.fetchmany.return_value = []
    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    connection.cursor.return_value = cursor_context

    with patch(
        "backend.platform.benchmarks.mls_chronological.connect_lambda_writer",
        return_value=connection,
    ):
        assert list(_database_rows(2026)) == []

    connection.rollback.assert_called_once()
    connection.close.assert_called_once()



def test_benchmark_compares_separate_12m_home_away_base_with_exact_active_formula():
    rows = _rows()
    report = evaluate_season(
        lambda maximum: [row for row in rows if row["season"] <= maximum], 2025
    )
    candidates = report["candidate_validation"]
    active = next(item for item in candidates if item["league_base"] == "all_history")
    rolling = [
        item for item in candidates
        if item["league_base"] == "12m" and item["model_kind"] == "rolling_window"
    ]
    opponent_adjusted = [
        item for item in candidates
        if item["league_base"] == "12m" and item["model_kind"] == "opponent_adjusted"
    ]

    assert len(rolling) == 9
    assert {item["window"] for item in rolling} == {10, 20, 30}
    assert {item["prior_matches"] for item in rolling} == {4.0, 8.0, 12.0}
    assert len(opponent_adjusted) == 9
    assert {item["recency_half_life_days"] for item in opponent_adjusted} == {90, 180, 365}
    assert {item["prior_matches"] for item in opponent_adjusted} == {4.0, 8.0, 12.0}
    assert active["formula_version"] == "mls-lambda-w20-p8-all-phases-v2"
    assert report["baseline_home_away_separate"] is True
    assert report["candidate_league_base"] == "previous_12_calendar_months"
    assert report["active_formula_league_base"] == "full_available_history"
    assert report["active_formula_changed"] is False

def test_active_formula_is_scored_on_the_same_test_matches_as_selected_candidate():
    rows = _rows()
    report = evaluate_season(
        lambda maximum: [row for row in rows if row["season"] <= maximum], 2025
    )

    active_test = report["active_formula_test"]
    selected_test = report["test"]
    paired = report["paired_evaluation"]

    assert active_test["evaluated_matches"] > 0
    assert active_test["model_poisson_deviance_per_match"] is not None
    assert active_test["evaluated_matches"] == selected_test["evaluated_matches"]
    assert paired["test_same_sample"] is True
    assert paired["selected_test_matches"] == paired["active_test_matches"]
    assert paired["validation_same_sample"] is True
    assert len(set(paired["validation_match_counts"].values())) == 1
    assert len(report["candidate_test"]) == 19
    assert len(set(paired["test_match_counts"].values())) == 1
    assert selected_test["mean_lambda_total"] is not None
    assert selected_test["mean_goals_total"] is not None
    assert set(selected_test["lambda_bands"]) == {"low", "medium", "high"}
    poisson_candidate = next(
        item for item in report["candidate_test"]
        if item["model_kind"] == "opponent_adjusted"
    )
    assert poisson_candidate["rating_fit"]["data_leakage"] is False
    assert len(poisson_candidate["team_ratings"]) == 2




def test_database_benchmark_query_includes_all_completed_mls_phases():
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchmany.side_effect = [[], []]
    with patch("backend.platform.benchmarks.mls_chronological.connect_lambda_writer", return_value=connection):
        list(_database_rows(2026))
    query = cursor.execute.call_args.args[0]
    assert "competition_phase = 'regular_season'" not in query
    assert "status_short IN ('FT', 'AET', 'PEN')" in query



def test_candidate_promotion_requires_validation_and_test_improvement_in_all_seasons():
    def item(version, baseline, active, count=40):
        return {
            "formula_version": version, "league_base": "12m",
            "evaluated_matches": count,
            "improvement_vs_12m_baseline_pct": baseline,
            "improvement_vs_active_formula_pct": active,
        }

    reports = []
    for season in (2024, 2025, 2026):
        validation = [item("candidate-a", 1.0, 1.0), item("candidate-b", 2.0, 2.0)]
        test = [item("candidate-a", 1.0, 1.0), item("candidate-b", 2.0, 2.0)]
        if season == 2025:
            test[1] = item("candidate-b", 2.0, -0.1)
        reports.append({
            "season": season, "status": "evaluated",
            "candidate_validation": validation, "candidate_test": test,
            "paired_evaluation": {"validation_same_sample": True, "test_same_sample": True},
        })

    assert _eligible_candidate_versions(reports) == ["candidate-a"]


def test_candidate_promotion_fails_closed_when_any_test_season_is_not_evaluated():
    reports = [
        {"season": 2024, "status": "evaluated", "candidate_validation": [], "candidate_test": [],
         "paired_evaluation": {"validation_same_sample": True, "test_same_sample": True}},
        {"season": 2025, "status": "evaluated", "candidate_validation": [], "candidate_test": [],
         "paired_evaluation": {"validation_same_sample": True, "test_same_sample": True}},
        {"season": 2026, "status": "insufficient_test_data", "candidate_validation": [], "candidate_test": [],
         "paired_evaluation": {"validation_same_sample": True, "test_same_sample": True}},
    ]
    assert _eligible_candidate_versions(reports) == []
