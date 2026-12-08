from datetime import date, timedelta

from backend.platform.benchmarks.mls_chronological import evaluate_season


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
    assert report["source_rows_in_test_season"] == 40
    assert report["data_leakage"] is False


def test_missing_validation_season_falls_back_to_fixed_active_formula():
    rows = [row for row in _rows() if row["season"] != 2023]
    report = evaluate_season(lambda maximum: [row for row in rows if row["season"] <= maximum], 2024)
    assert report["selection_status"] == "fallback_active_no_candidate_beats_12m_baseline"
    assert report["selected_parameters"]["formula_version"] == "mls-lambda-w20-p8-v1"
    assert report["active_formula_changed"] is False
