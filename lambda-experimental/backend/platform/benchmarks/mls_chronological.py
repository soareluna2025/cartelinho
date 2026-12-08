"""Season-separated chronological MLS benchmark.

Hyperparameters are selected on the immediately preceding season only.
The test season is never used for parameter selection. Active Lambda config
is not changed by this experiment.
"""
from __future__ import annotations

import json
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Callable, Iterable

from psycopg2.extras import Json

from backend.leagues.mls.engine import (
    ACTIVE_CONFIG,
    LambdaConfig,
    _calculate_from_state,
    _day,
    _poisson_deviance,
    _valid_match,
)
from backend.platform.db.lambda_database import (
    connect_lambda_writer,
)

LEAGUE_ID = 253
TEST_SEASONS = (2024, 2025, 2026)
WINDOW_CANDIDATES = (10, 20, 30)
PRIOR_CANDIDATES = (4.0, 8.0, 12.0)
MIN_VALIDATION_MATCHES = 30


@dataclass
class _State:
    config: LambdaConfig
    baseline_mode: str = "12m"
    history: dict[tuple[str, str], deque] = field(default_factory=dict)
    totals: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    validation_model_sum: float = 0.0
    validation_baseline_sum: float = 0.0
    validation_matches: int = 0
    test_model_sum: float = 0.0
    test_baseline_sum: float = 0.0
    test_matches: int = 0
    warmup_excluded: int = 0

    def __post_init__(self) -> None:
        self.history = defaultdict(lambda: deque(maxlen=self.config.window))


@dataclass
class _Baseline:
    rows: deque = field(default_factory=deque)
    home_sum: float = 0.0
    away_sum: float = 0.0
    count: int = 0

    def trim(self, day: date) -> None:
        try:
            cutoff = day.replace(year=day.year - 1)
        except ValueError:
            cutoff = day.replace(year=day.year - 1, day=28)
        while self.rows and self.rows[0][0] < cutoff:
            _, home, away = self.rows.popleft()
            self.home_sum -= home
            self.away_sum -= away
            self.count -= 1

    def averages(self) -> tuple[float, float] | None:
        if self.count <= 0:
            return None
        return self.home_sum / self.count, self.away_sum / self.count

    def append(self, batch: list[dict[str, Any]], day: date) -> None:
        for row in batch:
            home, away = int(row["home_goals"]), int(row["away_goals"])
            self.rows.append((day, home, away))
            self.home_sum += home
            self.away_sum += away
            self.count += 1


def candidate_configs() -> list[LambdaConfig]:
    """12-month league-base candidates across every window/prior combination."""
    configs = []
    for window in WINDOW_CANDIDATES:
        for prior in PRIOR_CANDIDATES:
            prior_label = str(int(prior)) if float(prior).is_integer() else str(prior)
            version = f"mls-lambda-12m-w{window}-p{prior_label}-experiment"
            configs.append(LambdaConfig(version=version, window=window, prior_matches=prior))
    return configs


def _season(row: dict[str, Any]) -> int | None:
    try:
        return int(row.get("season"))
    except (TypeError, ValueError):
        return None


def _iter_day_batches(rows: Iterable[dict[str, Any]], max_season: int):
    batch: list[dict[str, Any]] = []
    current_day = ""
    for source_row in rows:
        row = dict(source_row)
        season = _season(row)
        day = _day(row)
        if season is None or season > max_season or not day or not _valid_match(row):
            continue
        if batch and day != current_day:
            yield batch
            batch = []
        current_day = day
        batch.append(row)
    if batch:
        yield batch


def _append_state(state: _State, batch: list[dict[str, Any]]) -> None:
    for row in batch:
        home = str(row.get("home_team_id") or row.get("home_team"))
        away = str(row.get("away_team_id") or row.get("away_team"))
        home_goals, away_goals = float(row["home_goals"]), float(row["away_goals"])
        state.history[(home, "home_scored")].append(home_goals)
        state.history[(home, "home_conceded")].append(away_goals)
        state.history[(away, "away_scored")].append(away_goals)
        state.history[(away, "away_conceded")].append(home_goals)
        state.totals[0] += home_goals
        state.totals[1] += away_goals
        state.totals[2] += 1


def _evaluate_paired_batch(states: list[_State], batch: list[dict[str, Any]],
                          baseline: tuple[float, float] | None, phase: str) -> None:
    """Score every supplied model on the exact same fixtures.

    A row is included only when every model in this comparison can produce a
    prediction. This prevents differences in warm-up/sample availability from
    contaminating model-to-model comparisons.
    """
    if baseline is None or not states:
        return

    league_rates: list[tuple[float, float]] = []
    for state in states:
        count = int(state.totals[2])
        if count < 30:
            for item in states:
                item.warmup_excluded += len(batch)
            return
        if state.baseline_mode == "12m":
            league_rates.append(baseline)
        else:
            league_rates.append((state.totals[0] / count, state.totals[1] / count))

    for row in batch:
        predictions = [
            _calculate_from_state(row, state.history, rates[0], rates[1], state.config)
            for state, rates in zip(states, league_rates)
        ]
        if any(prediction is None for prediction in predictions):
            for state in states:
                state.warmup_excluded += 1
            continue

        actual_home, actual_away = int(row["home_goals"]), int(row["away_goals"])
        baseline_deviance = (
            _poisson_deviance(actual_home, baseline[0])
            + _poisson_deviance(actual_away, baseline[1])
        )
        for state, prediction in zip(states, predictions):
            model_deviance = (
                _poisson_deviance(actual_home, prediction["lambda_home"])
                + _poisson_deviance(actual_away, prediction["lambda_away"])
            )
            if phase == "validation":
                state.validation_model_sum += model_deviance
                state.validation_baseline_sum += baseline_deviance
                state.validation_matches += 1
            else:
                state.test_model_sum += model_deviance
                state.test_baseline_sum += baseline_deviance
                state.test_matches += 1


def _metrics(model_sum: float, baseline_sum: float, count: int) -> dict[str, Any]:
    model = model_sum / count if count else None
    baseline = baseline_sum / count if count else None
    improvement = (
        (baseline - model) / baseline * 100.0
        if model is not None and baseline is not None and baseline > 0 else None
    )
    return {
        "evaluated_matches": count,
        "model_poisson_deviance_per_match": round(model, 6) if model is not None else None,
        "baseline_12m_poisson_deviance_per_match": round(baseline, 6) if baseline is not None else None,
        "improvement_vs_12m_baseline_pct": round(improvement, 3) if improvement is not None else None,
        "metric": "mean_two_sided_poisson_deviance_lower_is_better",
    }


def _choose_state(states: list[_State]) -> tuple[_State, str, list[dict[str, Any]]]:
    candidate_reports = []
    eligible: list[tuple[float, _State]] = []
    active_state = next(state for state in states if state.baseline_mode == "all_history")
    active_deviance = (
        active_state.validation_model_sum / active_state.validation_matches
        if active_state.validation_matches else None
    )
    for state in states:
        metrics = _metrics(
            state.validation_model_sum,
            state.validation_baseline_sum,
            state.validation_matches,
        )
        model_deviance = metrics["model_poisson_deviance_per_match"]
        vs_active = (
            (active_deviance - model_deviance) / active_deviance * 100.0
            if active_deviance and model_deviance is not None else None
        )
        candidate_reports.append({
            "formula_version": state.config.version,
            "window": state.config.window,
            "prior_matches": state.config.prior_matches,
            "league_base": state.baseline_mode,
            "improvement_vs_active_formula_pct": (
                round(vs_active, 3) if vs_active is not None else None
            ),
            **metrics,
        })
        improvement = metrics["improvement_vs_12m_baseline_pct"]
        if (
            state.baseline_mode == "12m"
            and state.validation_matches >= MIN_VALIDATION_MATCHES
            and improvement is not None and improvement > 0
            and vs_active is not None and vs_active > 0
        ):
            eligible.append((vs_active, state))
    if not eligible:
        return active_state, "fallback_active_no_12m_candidate_beats_active_and_baseline", candidate_reports
    eligible.sort(key=lambda item: (item[0], -item[1].config.window), reverse=True)
    return eligible[0][1], "selected_by_previous_season_validation", candidate_reports


def evaluate_season(row_factory: Callable[[int], Iterable[dict[str, Any]]],
                    test_season: int) -> dict[str, Any]:
    """Evaluate one season; validation and training data are strictly earlier."""
    validation_season = test_season - 1
    states = [_State(config, "12m") for config in candidate_configs()]
    # Exact production formula retained as a distinct comparator using its
    # current full-history league base. No active setting is changed here.
    states.append(_State(ACTIVE_CONFIG, "all_history"))
    active_state = states[-1]
    baseline = _Baseline()
    selected_state: _State | None = None
    selection_status = "not_selected"
    candidate_reports: list[dict[str, Any]] = []
    validation_seen = 0
    test_seen = 0
    training_cutoff: str | None = None
    evaluation_start: str | None = None
    evaluation_end: str | None = None

    for batch in _iter_day_batches(row_factory(test_season), test_season):
        season = _season(batch[0])
        day_text = _day(batch[0])
        day = date.fromisoformat(day_text)
        baseline.trim(day)
        baseline_average = baseline.averages()

        if season == validation_season:
            validation_seen += len(batch)
            # Parameter selection uses the complete previous season, so the
            # cutoff must advance through that season, not stop at the season
            # before validation.
            training_cutoff = day_text
            _evaluate_paired_batch(states, batch, baseline_average, "validation")
        elif season == test_season:
            if selected_state is None:
                selected_state, selection_status, candidate_reports = _choose_state(states)
            test_seen += len(batch)
            evaluation_start = evaluation_start or day_text
            evaluation_end = day_text
            comparison_states = (
                [selected_state] if selected_state is active_state
                else [selected_state, active_state]
            )
            _evaluate_paired_batch(comparison_states, batch, baseline_average, "test")
        elif season is not None and season < validation_season:
            training_cutoff = day_text

        for state in states:
            _append_state(state, batch)
        baseline.append(batch, day)

    if test_seen == 0:
        return {
            "season": test_season,
            "validation_season": validation_season,
            "status": "insufficient_test_data",
            "data_leakage": False,
        }
    if selected_state is None:
        selected_state, selection_status, candidate_reports = _choose_state(states)

    validation_metrics = _metrics(
        selected_state.validation_model_sum,
        selected_state.validation_baseline_sum,
        selected_state.validation_matches,
    )
    test_metrics = _metrics(
        selected_state.test_model_sum,
        selected_state.test_baseline_sum,
        selected_state.test_matches,
    )
    return {
        "season": test_season,
        "validation_season": validation_season,
        "status": "evaluated" if selected_state.test_matches else "insufficient_model_history",
        "selection_status": selection_status,
        "training_cutoff": training_cutoff,
        "evaluation_start": evaluation_start,
        "evaluation_end": evaluation_end,
        "selected_parameters": {
            "formula_version": selected_state.config.version,
            "window": selected_state.config.window,
            "prior_matches": selected_state.config.prior_matches,
            "league_base": selected_state.baseline_mode,
        },
        "validation": validation_metrics,
        "test": test_metrics,
        "active_formula_validation": _metrics(
            next(state for state in states if state.baseline_mode == "all_history").validation_model_sum,
            next(state for state in states if state.baseline_mode == "all_history").validation_baseline_sum,
            next(state for state in states if state.baseline_mode == "all_history").validation_matches,
        ),
        "active_formula_test": _metrics(
            active_state.test_model_sum,
            active_state.test_baseline_sum,
            active_state.test_matches,
        ),
        "paired_evaluation": {
            "validation_same_sample": len({state.validation_matches for state in states}) == 1,
            "validation_match_counts": {
                state.config.version: state.validation_matches for state in states
            },
            "test_same_sample": selected_state.test_matches == active_state.test_matches,
            "selected_test_matches": selected_state.test_matches,
            "active_test_matches": active_state.test_matches,
        },
        "candidate_validation": candidate_reports,
        "source_rows_in_validation_season": validation_seen,
        "source_rows_in_test_season": test_seen,
        "warmup_excluded": selected_state.warmup_excluded,
        "baseline_window": "previous_12_calendar_months",
        "baseline_home_away_separate": True,
        "candidate_league_base": "previous_12_calendar_months",
        "active_formula_league_base": "full_available_history",
        "data_leakage": False,
        "active_formula_changed": False,
        "formula_approval_required_before_promotion": True,
    }


def _database_rows(max_season: int):
    connection = connect_lambda_writer()
    try:
        # Configure the transaction before creating a server-side cursor.
        # A named cursor wraps execute() in DECLARE CURSOR, so SET TRANSACTION
        # must not be sent through that cursor.
        connection.set_session(readonly=True)
        with connection.cursor(name=f"lambda_benchmark_{max_season}") as cursor:
            cursor.itersize = 2000
            cursor.execute(
                """
                SELECT fixture_id, season, match_date, home_team_id, home_team_name,
                       away_team_id, away_team_name, home_goals, away_goals
                FROM usa_mls.matches
                WHERE league_id = %s AND status_short = 'FT'
                  AND competition_phase = 'regular_season'
                  AND season <= %s AND match_date IS NOT NULL
                ORDER BY match_date, fixture_id
                """,
                (LEAGUE_ID, max_season),
            )
            batch = cursor.fetchmany(2000)
            if not batch:
                return
            # psycopg2 named cursors may expose description only after the
            # first fetch has caused the server-side cursor to return rows.
            columns = [item[0] for item in cursor.description]
            while batch:
                for values in batch:
                    yield dict(zip(columns, values))
                batch = cursor.fetchmany(2000)
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def run_database_benchmarks(seasons: tuple[int, ...] = TEST_SEASONS) -> dict[str, Any]:
    reports = [evaluate_season(_database_rows, season) for season in seasons]
    writer = connect_lambda_writer()
    try:
        with writer.cursor() as cursor:
            for report in reports:
                if report["status"] != "evaluated":
                    continue
                cursor.execute(
                    """
                    INSERT INTO usa_mls.test_results
                        (season, formula_version, training_cutoff, evaluation_start,
                         evaluation_end, evaluated_matches, model_poisson_deviance,
                         baseline_poisson_deviance, improvement_pct, report)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (season, formula_version, training_cutoff)
                    DO UPDATE SET
                        evaluation_start = EXCLUDED.evaluation_start,
                        evaluation_end = EXCLUDED.evaluation_end,
                        evaluated_matches = EXCLUDED.evaluated_matches,
                        model_poisson_deviance = EXCLUDED.model_poisson_deviance,
                        baseline_poisson_deviance = EXCLUDED.baseline_poisson_deviance,
                        improvement_pct = EXCLUDED.improvement_pct,
                        report = EXCLUDED.report,
                        created_at = clock_timestamp()
                    """,
                    (
                        report["season"], report["selected_parameters"]["formula_version"],
                        report["training_cutoff"], report["evaluation_start"],
                        report["evaluation_end"], report["test"]["evaluated_matches"],
                        report["test"]["model_poisson_deviance_per_match"],
                        report["test"]["baseline_12m_poisson_deviance_per_match"],
                        report["test"]["improvement_vs_12m_baseline_pct"],
                        Json(report),
                    ),
                )
        writer.commit()
    except Exception:
        writer.rollback()
        raise
    finally:
        if not writer.closed:
            writer.close()
    eligible_versions = None
    if reports and all(item.get("status") == "evaluated" for item in reports):
        eligible_sets = []
        for report in reports:
            eligible_sets.append({
                item["formula_version"]
                for item in report.get("candidate_validation", [])
                if item.get("league_base") == "12m"
                and item.get("evaluated_matches", 0) >= MIN_VALIDATION_MATCHES
                and (item.get("improvement_vs_12m_baseline_pct") or 0) > 0
                and (item.get("improvement_vs_active_formula_pct") or 0) > 0
            })
        eligible_versions = sorted(set.intersection(*eligible_sets)) if eligible_sets else []
    else:
        eligible_versions = []
    return {
        "engine_id": "mls-usa-chronological-benchmark",
        "status": "completed" if all(item["status"] == "evaluated" for item in reports) else "partial",
        "test_seasons": list(seasons),
        "eligible_base_candidates_all_validation_seasons": eligible_versions,
        "results": reports,
        "active_formula_changed": False,
    }


def main() -> int:
    report = run_database_benchmarks()
    print(json.dumps(report, ensure_ascii=False, default=str))
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
