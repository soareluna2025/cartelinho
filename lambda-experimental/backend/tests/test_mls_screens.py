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



def test_read_history_includes_all_completed_match_result_types():
    from backend.leagues.mls.screens import _read_history

    class Cursor:
        description = [("fixture_id",), ("status_short",)]

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return [(1, "FT"), (2, "AET"), (3, "PEN")]

    cursor = Cursor()
    rows = _read_history(cursor)

    assert "status_short IN ('FT', 'AET', 'PEN')" in cursor.query
    assert [row["status_short"] for row in rows] == ["FT", "AET", "PEN"]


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
    assert "('FT', 'AET', 'PEN', 'CANC', 'ABD', 'AWD', 'WO')" in connection.cursor_instance.query
    assert connection.cursor_instance.params == (screens.MLS_LEAGUE_ID, 123, 123)
