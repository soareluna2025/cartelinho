from datetime import datetime, timezone

from backend.leagues.mls.screens import _parse_match_datetime


def test_parse_postgres_timestamp_with_short_utc_offset():
    value = _parse_match_datetime("2026-12-06 23:30:00+00")
    assert value == datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def test_parse_iso_timestamp_with_full_offset():
    value = _parse_match_datetime("2026-12-06T23:30:00+00:00")
    assert value == datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def test_parse_iso_timestamp_with_z_suffix():
    value = _parse_match_datetime("2026-12-06T23:30:00Z")
    assert value == datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def test_datetime_input_is_returned_unchanged():
    original = datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)
    assert _parse_match_datetime(original) is original

from backend.leagues.mls.screens import _team_oriented_lambdas, _home_away_score


def test_match_lambdas_are_oriented_to_away_team_and_total_is_sum():
    own, opponent, total = _team_oriented_lambdas(
        {"lambda_home": 1.25, "lambda_away": 0.85, "lambda_total": 2.10}, False
    )
    assert (own, opponent, total) == (0.85, 1.25, 2.10)


def test_match_lambdas_are_oriented_to_home_team():
    own, opponent, total = _team_oriented_lambdas(
        {"lambda_home": 1.25, "lambda_away": 0.85}, True
    )
    assert (own, opponent, total) == (1.25, 0.85, 2.10)


def test_score_stays_in_home_away_order_when_selected_team_is_away():
    assert _home_away_score(1, 3) == "1 : 3"


def test_score_stays_in_home_away_order_when_selected_team_is_home():
    assert _home_away_score(3, 1) == "3 : 1"



def test_conference_format_sections_are_configured_and_data_aware():
    from backend.leagues.mls.screens import _sections_from_phase

    phase = {
        "rules": {
            "standings_mode": "conference",
            "conference_groups": [
                {"id": "west", "name": "MLS Vest", "group_name": "Western Conference"},
                {"id": "east", "name": "MLS Est", "group_name": "Eastern Conference"},
            ],
        }
    }
    sections = _sections_from_phase(phase, ["Western Conference", "Eastern Conference"])
    assert [item["id"] for item in sections] == ["west", "east"]
    assert all(item["available"] for item in sections)


def test_single_table_format_waits_for_confirmed_overall_group_and_division_data():
    from backend.leagues.mls.screens import _sections_from_phase

    phase = {
        "rules": {
            "standings_mode": "single_table",
            "single_table_group_name": None,
            "divisions": [
                {"id": "northeast", "name": "Northeast Division"},
                {"id": "central", "name": "Central Division"},
            ],
        }
    }
    sections = _sections_from_phase(phase, ["Northeast Division"])
    assert sections[0]["id"] == "overall"
    assert sections[0]["available"] is False
    assert sections[1]["available"] is True
    assert sections[2]["available"] is False



def test_lambda_history_uses_only_regulation_time_ft_matches():
    from backend.leagues.mls.screens import _read_history

    class Cursor:
        description = [("fixture_id",), ("status_short",)]

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [(1, "FT")]

    cursor = Cursor()
    rows = _read_history(cursor)

    assert "status_short IN ('FT', 'AET', 'PEN')" in cursor.query
    assert "competition_phase = 'regular_season'" not in cursor.query
    assert [row["status_short"] for row in rows] == ["FT"]


def test_completed_display_history_keeps_ft_aet_and_pen_results():
    from backend.leagues.mls.screens import _read_completed_history

    class Cursor:
        description = [("fixture_id",), ("status_short",)]

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [(1, "FT"), (2, "AET"), (3, "PEN")]

    cursor = Cursor()
    rows = _read_completed_history(cursor)

    assert "status_short IN ('FT', 'AET', 'PEN')" in cursor.query
    assert [row["status_short"] for row in rows] == ["FT", "AET", "PEN"]


def test_recent_played_lambda_uses_only_active_formula_snapshots(monkeypatch):
    from backend.leagues.mls import screens

    class Cursor:
        description = [("fixture_id",), ("match_date",), ("match_day",),
                       ("home_team_id",), ("away_team_id",), ("home_goals",),
                       ("away_goals",), ("competition_phase",), ("lambda_home",),
                       ("lambda_away",), ("lambda_total",)]
        def __init__(self):
            self.calls = []
        def execute(self, query, params=None):
            self.calls.append((query, params))
        def fetchall(self):
            return []

    cursor = Cursor()
    monkeypatch.setattr(screens, "_read_history", lambda cursor: [])
    screens._read_recent_played_lambda_30d(cursor)

    query, params = cursor.calls[-1]
    assert "s.formula_version = %s" in query
    assert params == (screens.ACTIVE_CONFIG.version, screens.MLS_LEAGUE_ID)


def test_forecast_summary_fills_missing_future_snapshots_with_engine_lambda(monkeypatch):
    from backend.leagues.mls import screens
    from backend.leagues.mls.screens import _read_forecast_lambda_30d

    class Cursor:
        description = [
            ("fixture_id",), ("match_date",), ("home_team_id",), ("away_team_id",),
            ("lambda_home",), ("lambda_away",), ("lambda_total",),
        ]

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [
                ("101", "2026-12-10 20:00:00+00", "1", "2", 1.7, 1.3, 3.0),
                ("102", "2026-12-12 20:00:00+00", "3", "4", None, None, None),
            ]

    cursor = Cursor()
    monkeypatch.setattr(screens, "_read_history", lambda _cursor: [{"fixture_id": "old"}])
    monkeypatch.setattr(
        screens, "calculate_fixture_lambda",
        lambda history, fixture: {
            "lambda_home": 1.6, "lambda_away": 1.4, "lambda_total": 3.0,
        },
    )
    result = _read_forecast_lambda_30d(cursor)

    assert "INTERVAL '30 days'" in cursor.query
    assert "s.calculated_at < s.match_start" in cursor.query
    assert "s.frozen_at IS NULL" in cursor.query
    assert "s.formula_version = %s" in cursor.query
    assert "LEFT JOIN LATERAL" in cursor.query
    assert "ORDER BY snapshot.calculated_at DESC" in cursor.query
    assert cursor.params == (screens.ACTIVE_CONFIG.version, screens.MLS_LEAGUE_ID)
    assert "('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')" in cursor.query
    assert "ORDER BY f.match_date ASC, f.fixture_id ASC" in cursor.query
    assert result["status"] == "available"
    assert result["future_fixtures"] == 2
    assert result["matches_with_snapshot"] == 1
    assert result["matches_with_lambda"] == 2
    assert result["matches_calculated_from_history"] == 1
    assert result["lambda_total"] == 3.0
    assert result["source"] == "future_schedule_snapshots_plus_engine_fallback"


def test_forecast_without_any_snapshots_still_calculates_total_lambda(monkeypatch):
    from backend.leagues.mls import screens

    class Cursor:
        description = [
            ("fixture_id",), ("match_date",), ("home_team_id",), ("away_team_id",),
            ("lambda_home",), ("lambda_away",), ("lambda_total",),
        ]

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [
                ("201", "2026-12-10 20:00:00+00", "1", "2", None, None, None),
                ("202", "2026-12-12 20:00:00+00", "3", "4", None, None, None),
            ]

    cursor = Cursor()
    monkeypatch.setattr(screens, "_read_history", lambda _cursor: [{"fixture_id": "old"}])
    monkeypatch.setattr(
        screens, "calculate_fixture_lambda",
        lambda history, fixture: {
            "lambda_home": 1.5, "lambda_away": 1.25, "lambda_total": 2.75,
        },
    )
    result = screens._read_forecast_lambda_30d(cursor)

    assert result["status"] == "available"
    assert result["matches_with_snapshot"] == 0
    assert result["matches_with_lambda"] == 2
    assert result["lambda_total"] == 2.75
    assert result["source"] == "future_schedule_engine_calculation"


def test_future_fixtures_exclude_terminal_and_cancelled_statuses(monkeypatch):
    from backend.leagues.mls import screens

    class Cursor:
        description = [("fixture_id",)]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return []

    class Connection:
        closed = False

        def __init__(self):
            self.cursor_instance = Cursor()

        def cursor(self):
            return self.cursor_instance

        def rollback(self):
            pass

        def close(self):
            self.closed = True

    connection = Connection()
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    fixtures, state = screens._read_future_fixtures(123)

    assert fixtures == []
    assert state == "available"
    assert "UPPER(BTRIM(COALESCE(f.status_short, 'NS'))) NOT IN" in connection.cursor_instance.query
    assert "('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO', 'PST', 'SUSP', 'INT', 'TBD')" in connection.cursor_instance.query
    assert "competition_phase" not in connection.cursor_instance.query
    assert connection.cursor_instance.params == (screens.MLS_LEAGUE_ID, 123, 123)



def test_calculation_history_queries_include_all_completed_mls_phases():
    from backend.leagues.mls.screens import _read_history, _read_historical_goals_12m, _read_forecast_lambda_30d

    class Cursor:
        description = [("fixture_id",)]
        def __init__(self):
            self.queries = []
        def execute(self, query, params=None):
            self.queries.append(query)
        def fetchall(self):
            return []
        def fetchone(self):
            return (0, None, None, None, None, None, None)

    cursor = Cursor()
    _read_history(cursor)
    _read_historical_goals_12m(cursor)
    _read_forecast_lambda_30d(cursor)
    assert "competition_phase = 'regular_season'" not in cursor.queries[0]
    assert "competition_phase = 'regular_season'" not in cursor.queries[1]
    assert "status_short IN ('FT', 'AET', 'PEN')" in cursor.queries[0]
    assert "status_short IN ('FT', 'AET', 'PEN')" in cursor.queries[1]
    assert "competition_phase = 'regular_season'" not in cursor.queries[2]
    assert "FROM usa_mls.matches" in cursor.queries[-1]
    assert "competition_phase = 'regular_season'" not in cursor.queries[-1]



def test_historical_team_snapshots_require_pre_kickoff_calculation_and_freeze():
    from backend.leagues.mls.screens import _read_frozen_match_snapshots

    class Cursor:
        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [(101, 1.4, 0.9, 2.3, "v1",
                     datetime(2026, 1, 1, tzinfo=timezone.utc),
                     datetime(2026, 1, 2, tzinfo=timezone.utc), False)]

    cursor = Cursor()
    _read_frozen_match_snapshots(cursor, [101, 102])

    assert "s.calculated_at < s.match_start" in cursor.query
    assert "s.frozen_at IS NOT NULL" in cursor.query
    assert cursor.params == ([101, 102],)


def test_future_team_snapshots_match_overview_eligibility():
    from backend.leagues.mls import screens
    from backend.leagues.mls.screens import _read_future_match_snapshots

    class Cursor:
        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [(201, 1.6, 1.1, 2.7, screens.ACTIVE_CONFIG.version,
                     None, None, False)]

    cursor = Cursor()
    _read_future_match_snapshots(cursor, [201, 202])

    assert "s.calculated_at < s.match_start" in cursor.query
    assert "s.frozen_at IS NULL" in cursor.query
    assert "s.formula_version = %s" in cursor.query
    assert "f.competition_phase" not in cursor.query
    assert cursor.params == (screens.ACTIVE_CONFIG.version, [201, 202])


def test_missing_historical_snapshot_does_not_create_retrospective_lambda():
    from backend.leagues.mls.screens import _team_oriented_lambdas

    assert _team_oriented_lambdas(None, True) == (None, None, None)
