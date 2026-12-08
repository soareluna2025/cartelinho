from datetime import date, datetime, timezone
from decimal import Decimal

from backend.leagues.mls.competition import classify_competition_round
from backend.platform.sync.mls_sync import (
    ASA_SYNC_SEASONS, HISTORY_SQL, MATCH_EVENTS_COLUMNS, MATCH_EVENTS_SQL, STANDINGS_SQL, _asa_xg_rows,
    _assert_history_fixture_ids_match, _history_row,
    _jsonable, _map_match_event_row, _map_match_stats_group, _map_venue_row,
    _match_events_query, _match_stats_query, _raw_values, _schedule_row,
    _standing_row, _sync_match_events, _team_row, _teams_query, main,
)


def test_history_mapping_preserves_fixture_identity_and_nullable_values():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    row = {
        "fixture_id": 101, "league_id": 253, "season": 2026,
        "match_date": None, "status_short": "FT", "home_team_id": 1,
        "home_team_name": "Home", "away_team_id": 2, "away_team_name": "Away",
        "home_goals": 2, "away_goals": 1, "home_ht": 1, "away_ht": 0,
        "referee": "Test Referee", "venue_id": 7,
        "venue_name": "Stadium", "venue_city": "Denver",
        "round": "Regular Season - 1",
    }
    mapped = _history_row(row, retrieved)
    assert mapped[0:5] == (101, 253, 2026, None, "FT")
    assert mapped[5:11] == (1, "Home", 2, "Away", 2, 1)
    assert mapped[11:14] == (1, 0, "Test Referee")
    assert mapped[14:17] == (7, "Stadium", "Denver")
    assert mapped[17:19] == ("Regular Season - 1", "unknown")
    assert mapped[-2:] == ("elefant", retrieved)


def test_schedule_standings_and_team_mappings_keep_source_ids():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    fixture = {
        "fixture_id": 102, "league_id": 253, "season": 2027,
        "match_date": None, "home_team_id": 1, "home_team_name": "Home",
        "away_team_id": 2, "away_team_name": "Away",
        "venue_id": 7, "venue_name": "Stadium", "venue_city": "Denver",
        "status_short": "PST", "status_long": "Match postponed",
        "round": "MLS Cup - Play Offs - Final",
    }
    standing = {
        "league_id": 253, "season": 2026, "group_name": "Western Conference",
        "team_id": 1, "team_name": "Home", "rank": 4,
    }
    team = {"team_id": 1, "team_name": "Home", "logo": "https://example.test/logo.png", "venue_id": 7}
    assert _schedule_row(fixture, retrieved)[0:3] == (102, 253, 2027)
    mapped_schedule = _schedule_row(fixture, retrieved)
    assert mapped_schedule[8:11] == (7, "Stadium", "Denver")
    assert mapped_schedule[11:13] == ("PST", "Match postponed")
    assert mapped_schedule[13:15] == ("MLS Cup - Play Offs - Final", "playoff")
    assert _standing_row(standing, retrieved)[0:6] == (
        253, 2026, "Western Conference", 1, "Home", 4
    )
    no_round = dict(fixture, round=None)
    assert _schedule_row(no_round, retrieved)[14] == "regular_season"
    assert _team_row(team, retrieved) == (
        1, "Home", "https://example.test/logo.png", 7, "elefant", retrieved
    )


def test_raw_records_keep_source_provenance_and_json_safe_payload():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    rows = [{"fixture_id": 101, "season": 2026, "match_date": retrieved,
             "home_goals": Decimal("1.5")}]
    raw = _raw_values("elefant", "fixtures_history", rows, retrieved, "fixture_id")
    assert raw[0][:5] == ("elefant", "fixtures_history", "101", 2026, retrieved)
    assert raw[0][5].adapted["match_date"] == retrieved.isoformat()
    assert raw[0][5].adapted["home_goals"] == 1.5


def test_team_raw_records_use_zero_season_key_without_inventing_a_season():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    raw = _raw_values("elefant", "teams", [{"team_id": 10, "logo": None}],
                      retrieved, "team_id")
    assert raw[0][3] == 0


def test_team_sync_includes_historical_and_scheduled_mls_teams():
    query = _teams_query()
    assert "FROM public.standings AS s" in query
    assert "FROM public.fixtures_history AS h" in query
    assert "FROM public.fixtures AS f" in query
    assert query.count("league_id = %s") == 5
    assert "LEFT JOIN public.teams AS t" in query
    assert "ORDER BY team_id, source_priority, season DESC NULLS LAST" in query


def test_jsonable_handles_nested_dates_decimals_and_sequences():
    value = {"date": date(2026, 12, 7), "xg": Decimal("1.23"), "items": (1, 2)}
    assert _jsonable(value) == {
        "date": "2026-12-07", "xg": 1.23, "items": [1, 2]
    }



def test_match_stats_xg_mapping_uses_fixture_home_and_away_team_ids():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    group = [
        {"fixture_id": 501, "team_id": 10, "team_name": "Home",
         "expected_goals": Decimal("1.45"), "season": 2025,
         "home_team_id": 10, "away_team_id": 20},
        {"fixture_id": 501, "team_id": 20, "team_name": "Away",
         "expected_goals": Decimal("0.72"), "season": 2025,
         "home_team_id": 10, "away_team_id": 20},
    ]
    canonical, raw, status = _map_match_stats_group(group, retrieved)
    assert status == "matched"
    assert canonical[:7] == (
        501, 2025, 10, 20, Decimal("1.45"), Decimal("0.72"), "matched"
    )
    assert len(raw) == 2
    assert raw[0][2] == "501:10"
    assert raw[1][2] == "501:20"


def test_match_stats_xg_marks_missing_side_as_partial():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    group = [{
        "fixture_id": 502, "team_id": 10, "team_name": "Home",
        "expected_goals": Decimal("1.1"), "season": 2025,
        "home_team_id": 10, "away_team_id": 20,
    }]
    canonical, _, status = _map_match_stats_group(group, retrieved)
    assert status == "partial"
    assert canonical[4] == Decimal("1.1")
    assert canonical[5] is None


def test_match_stats_raw_payload_preserves_all_source_statistics():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    source = {
        "fixture_id": 700, "team_id": 10, "team_name": "Home",
        "season": 2026, "shots_on_goal": 6, "shots_total": 14,
        "ball_possession": "57%", "corner_kicks": 5, "expected_goals": Decimal("1.4"),
        "created_at": retrieved,
    }
    _, raw, status = _map_match_stats_group([
        dict(source, home_team_id=10, away_team_id=20),
        {"fixture_id": 700, "team_id": 20, "team_name": "Away",
         "season": 2026, "shots_on_goal": 2, "expected_goals": Decimal("0.6"),
         "home_team_id": 10, "away_team_id": 20},
    ], retrieved)
    assert status == "matched"
    assert raw[0][2] == "700:10"
    assert raw[0][5].adapted["shots_on_goal"] == 6
    assert raw[0][5].adapted["ball_possession"] == "57%"
    assert raw[0][5].adapted["corner_kicks"] == 5


def test_venue_mapping_preserves_coordinates_altitude_and_raw_payload():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    canonical, raw = _map_venue_row({
        "id": 7, "name": "Stadium", "city": "Denver", "country": "USA",
        "latitude": "39.7392", "longitude": "-104.9903", "altitude": "1609",
    }, "id", retrieved)
    assert canonical[:7] == (
        7, "Stadium", "Denver", "USA", Decimal("39.7392"),
        Decimal("-104.9903"), Decimal("1609"),
    )
    assert raw[0][2] == "7"



def test_standings_sync_preserves_future_division_group_names():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    row = _standing_row({
        "league_id": 253,
        "season": 2027,
        "group_name": "Northeast Division",
        "team_id": 301,
        "team_name": "Future Division FC",
        "rank": 4,
    }, retrieved)
    assert row == (
        253, 2027, "Northeast Division", 301,
        "Future Division FC", 4, retrieved,
    )
    assert "group_name" in STANDINGS_SQL
    assert "ON CONFLICT (league_id, season, group_name, team_id)" in STANDINGS_SQL
    assert "WHERE group_name IN" not in STANDINGS_SQL


def test_asa_xg_sync_persists_only_unique_exact_final_score_matches():
    retrieved = datetime(2026, 12, 8, tzinfo=timezone.utc)
    xgoals = [
        {"game_id": "asa-good", "home_team_xgoals": 1.4, "away_team_xgoals": 0.8},
        {"game_id": "asa-bad", "home_team_xgoals": 1.1, "away_team_xgoals": 0.9},
        {"game_id": "asa-ambiguous", "home_team_xgoals": 0.7, "away_team_xgoals": 0.6},
        {"game_id": "asa-unmatched", "home_team_xgoals": 0.5, "away_team_xgoals": 0.4},
    ]
    reconciliation = {
        "matched": [
            {"asa_game_id": "asa-good", "fixture_id": 901, "result_check": "score_match"},
            {"asa_game_id": "asa-bad", "fixture_id": 902, "result_check": "final_score_mismatch"},
        ],
        "ambiguous": [{"asa_game_id": "asa-ambiguous"}],
    }

    rows = _asa_xg_rows(xgoals, reconciliation, 2026, retrieved)

    assert [row[0] for row in rows] == [
        "asa-good", "asa-bad", "asa-ambiguous", "asa-unmatched"
    ]
    assert [(row[1], row[7]) for row in rows] == [
        (901, "matched"), (None, "rejected"), (None, "ambiguous"), (None, "unmatched")
    ]
    assert rows[0][2:5] == (2026, 1.4, 0.8)
    assert rows[0][6] == retrieved


def test_asa_xg_sync_accepts_source_id_alias_and_skips_missing_ids():
    retrieved = datetime(2026, 12, 8, tzinfo=timezone.utc)
    rows = _asa_xg_rows(
        [{"id": "asa-alias", "home_team_xgoals": 1.0, "away_team_xgoals": 0.5},
         {"home_team_xgoals": 0.2, "away_team_xgoals": 0.1}],
        {"matched": [{"asa_game_id": "asa-alias", "fixture_id": 903,
                      "result_check": "score_match"}]},
        2025,
        retrieved,
    )

    assert len(rows) == 1
    assert rows[0][0:3] == ("asa-alias", 903, 2025)
    assert rows[0][7] == "matched"


def test_partial_source_coverage_is_successful_sync_execution(monkeypatch, capsys):
    monkeypatch.setattr(
        "backend.platform.sync.mls_sync.sync_mls",
        lambda: {"sync_id": 4, "status": "partial"},
    )

    assert main() == 0
    assert '"status": "partial"' in capsys.readouterr().out


def test_match_stats_query_uses_historical_fixtures_without_current_schedule_join():
    query = _match_stats_query({
        "fixture_id", "team_id", "expected_goals", "shots_total", "created_at"
    })
    assert "FROM public.match_stats ms" in query
    assert "JOIN public.fixtures_history h ON h.fixture_id = ms.fixture_id" in query
    assert "h.league_id = %s AND h.status_short IN ('FT', 'AET', 'PEN')" in query
    assert "h.home_team_id, h.away_team_id" in query
    assert "JOIN public.fixtures f" not in query
    assert "f.league_id" not in query



def test_match_events_query_reads_only_mls_completed_fixtures_and_all_granted_columns():
    query = _match_events_query()
    for column in MATCH_EVENTS_COLUMNS:
        assert f"e.{column}" in query
    assert "JOIN public.fixtures_history AS h ON h.fixture_id = e.fixture_id" in query
    assert "h.league_id = %s AND h.status_short IN ('FT', 'AET', 'PEN')" in query
    assert "md5(jsonb_build_array(" in query
    assert "DISTINCT ON (fixture_id, source_event_key)" in query
    assert "ORDER BY fixture_id, source_event_key" in query


def test_match_event_mapping_preserves_nullable_fields_and_raw_payload():
    retrieved = datetime(2026, 12, 8, tzinfo=timezone.utc)
    row = {
        "fixture_id": 253001,
        "source_event_key": "ab12cd34",
        "season": 2026,
        "elapsed": 73,
        "elapsed_extra": 2,
        "team_id": 10,
        "player_id": 101,
        "player_name": "Example Player",
        "assist_id": None,
        "assist_name": None,
        "event_type": "Goal",
        "detail": "Normal Goal",
        "comments": None,
    }
    mapped = _map_match_event_row(row, retrieved)
    assert mapped[:13] == (
        253001, "ab12cd34", 2026, 73, 2, 10, 101, "Example Player",
        None, None, "Goal", "Normal Goal", None,
    )
    assert mapped[13:15] == ("elefant", retrieved)
    assert mapped[15].adapted["source_event_key"] == "ab12cd34"


def test_match_event_source_columns_are_exactly_the_read_only_grant_contract():
    assert MATCH_EVENTS_COLUMNS == (
        "fixture_id", "elapsed", "elapsed_extra", "team_id", "player_id",
        "player_name", "assist_id", "assist_name", "type", "detail", "comments",
    )
    assert "ON CONFLICT (fixture_id, event_key)" in MATCH_EVENTS_SQL



def _event_row(fixture_id=253001, event_key="event-a", detail="Normal Goal"):
    return {
        "fixture_id": fixture_id, "source_event_key": event_key, "season": 2026,
        "elapsed": 73, "elapsed_extra": None, "team_id": 10, "player_id": 101,
        "player_name": "Example Player", "assist_id": None, "assist_name": None,
        "event_type": "Goal", "detail": detail, "comments": None,
    }


def test_match_event_sync_replaces_full_fixture_set_in_one_lambda_transaction(monkeypatch):
    from backend.platform.sync import mls_sync

    connection = __import__("unittest.mock", fromlist=["MagicMock"]).MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    rows = [_event_row(event_key="event-a"), _event_row(event_key="event-b", detail="Penalty")]
    monkeypatch.setattr(mls_sync, "_source_columns", lambda *_args, **_kwargs: set(MATCH_EVENTS_COLUMNS))
    monkeypatch.setattr(mls_sync, "_stream_rows", lambda *_args: [rows])
    writes = []
    monkeypatch.setattr(mls_sync, "execute_values",
                        lambda cur, sql, values, **kwargs: writes.append((sql, list(values))))

    report = _sync_match_events(object(), connection)

    assert report == {"status": "available", "source_rows": 2}
    statements = [call.args[0] for call in cursor.execute.call_args_list]
    assert "DELETE FROM usa_mls.match_events" in statements[0]
    assert "DELETE FROM common.raw_source_records" in statements[1]
    assert all("elefant" not in sql.lower() or "delete" in sql.lower()
               for sql in statements)
    assert len(writes) == 2
    assert len(writes[0][1]) == 2
    assert len(writes[1][1]) == 2
    connection.commit.assert_called_once()
    connection.rollback.assert_not_called()


def test_match_event_sync_does_not_delete_fixture_when_source_has_no_events(monkeypatch):
    from backend.platform.sync import mls_sync
    from unittest.mock import MagicMock

    connection = MagicMock()
    monkeypatch.setattr(mls_sync, "_source_columns", lambda *args, **kwargs: set(MATCH_EVENTS_COLUMNS))
    monkeypatch.setattr(mls_sync, "_stream_rows", lambda *_args: [])
    report = _sync_match_events(object(), connection)

    assert report == {"status": "available", "source_rows": 0}
    connection.cursor.assert_not_called()
    connection.commit.assert_not_called()
    connection.rollback.assert_not_called()


def test_match_event_sync_deduplicates_identical_source_rows_before_insert(monkeypatch):
    from backend.platform.sync import mls_sync
    from unittest.mock import MagicMock

    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    duplicate = _event_row()
    monkeypatch.setattr(mls_sync, "_source_columns", lambda *args, **kwargs: set(MATCH_EVENTS_COLUMNS))
    monkeypatch.setattr(mls_sync, "_stream_rows", lambda *_args: [[duplicate, dict(duplicate)]])
    writes = []
    monkeypatch.setattr(mls_sync, "execute_values",
                        lambda cur, sql, values, **kwargs: writes.append((sql, list(values))))

    report = _sync_match_events(object(), connection)

    assert report == {"status": "available", "source_rows": 1}
    assert len(writes[0][1]) == 1
    assert len(writes[1][1]) == 1
    connection.commit.assert_called_once()
    assert "DISTINCT ON (fixture_id, source_event_key)" in _match_events_query()


def test_match_event_sync_raises_for_missing_source_columns_without_writing(monkeypatch):
    import pytest
    from unittest.mock import MagicMock
    from backend.platform.sync import mls_sync

    source = MagicMock()
    monkeypatch.setattr(
        mls_sync, "_source_columns",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            RuntimeError("Required source columns missing from public.match_events: comments")
        ),
    )
    connection = MagicMock()
    monkeypatch.setattr(
        mls_sync, "_replace_match_event_fixture",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not write")),
    )

    with pytest.raises(RuntimeError, match="Required source columns.*comments"):
        _sync_match_events(source, connection)

    connection.cursor.assert_not_called()
    connection.commit.assert_not_called()
    connection.rollback.assert_not_called()


class _FixtureIdCursor:
    def __init__(self, rows):
        self.rows = rows
        self.query = None
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params):
        self.query = query
        self.params = params

    def fetchall(self):
        return [(value,) for value in self.rows]


class _FixtureIdConnection:
    def __init__(self, rows):
        self.rows = rows
        self.last_cursor = None

    def cursor(self):
        self.last_cursor = _FixtureIdCursor(self.rows)
        return self.last_cursor


def test_history_identity_check_accepts_exact_fixture_id_parity():
    source = _FixtureIdConnection([101, 102, 103])
    target = _FixtureIdConnection([103, 101, 102])

    report = _assert_history_fixture_ids_match(source, target)

    assert report["identity_match"] is True
    assert report["source_match_count"] == 3
    assert report["lambda_match_count"] == 3
    assert report["source_only_fixture_ids_sample"] == []
    assert report["lambda_only_fixture_ids_sample"] == []
    assert "status_short IN ('FT', 'AET', 'PEN')" in source.last_cursor.query
    assert "status_short IN ('FT', 'AET', 'PEN')" in target.last_cursor.query


def test_history_identity_check_rejects_equal_counts_with_different_fixture_ids():
    source = _FixtureIdConnection([101, 102, 103])
    target = _FixtureIdConnection([101, 102, 999])

    import pytest
    with pytest.raises(RuntimeError, match="MLS fixture identity mismatch") as error:
        _assert_history_fixture_ids_match(source, target)

    assert "source_only_sample=[103]" in str(error.value)
    assert "lambda_only_sample=[999]" in str(error.value)


def test_history_identity_check_rejects_duplicate_source_fixture_ids():
    source = _FixtureIdConnection([101, 101, 102])
    target = _FixtureIdConnection([101, 102])

    import pytest
    with pytest.raises(RuntimeError, match="source_duplicates_sample=\\[101\\]"):
        _assert_history_fixture_ids_match(source, target)



def test_competition_round_classification_uses_round_text_not_dates():
    assert classify_competition_round("Regular Season - 1") == "regular_season"
    assert classify_competition_round("MLS Regular Season - 34") == "regular_season"
    assert classify_competition_round("MLS Cup - Play Offs - 1/8-finals") == "playoff"
    assert classify_competition_round("US Open Cup - Quarter-finals") == "cup"
    assert classify_competition_round(None) == "unknown"
    assert classify_competition_round("Friendly") == "unknown"


def test_asa_sync_window_is_bounded_to_2018_through_2026():
    assert ASA_SYNC_SEASONS == tuple(range(2018, 2027))


def test_historical_upsert_does_not_replace_asa_classification_with_round():
    assert "competition_phase = EXCLUDED.competition_phase" not in HISTORY_SQL
    assert "round = EXCLUDED.round" in HISTORY_SQL


def test_source_round_columns_are_optional_for_future_schedule_compatibility():
    from backend.platform.sync.mls_sync import SOURCE_OPTIONAL_COLUMNS, SOURCE_REQUIRED_COLUMNS

    assert "round" not in SOURCE_REQUIRED_COLUMNS["fixtures"]
    assert "round" not in SOURCE_REQUIRED_COLUMNS["fixtures_history"]
    assert "round" in SOURCE_OPTIONAL_COLUMNS["fixtures"]
    assert "round" in SOURCE_OPTIONAL_COLUMNS["fixtures_history"]
