from datetime import date, datetime, timezone
from decimal import Decimal

from backend.platform.sync.mls_sync import (
    STANDINGS_SQL, _history_row, _jsonable, _map_match_stats_group, _map_venue_row, _raw_values,
    _schedule_row, _standing_row, _team_row,
)


def test_history_mapping_preserves_fixture_identity_and_nullable_values():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    row = {
        "fixture_id": 101, "league_id": 253, "season": 2026,
        "match_date": None, "status_short": "FT", "home_team_id": 1,
        "home_team_name": "Home", "away_team_id": 2, "away_team_name": "Away",
        "home_goals": 2, "away_goals": 1, "venue_id": 7,
        "venue_name": "Stadium", "venue_city": "Denver",
    }
    mapped = _history_row(row, retrieved)
    assert mapped[0:5] == (101, 253, 2026, None, "FT")
    assert mapped[5:11] == (1, "Home", 2, "Away", 2, 1)
    assert mapped[11:14] == (7, "Stadium", "Denver")
    assert mapped[-2:] == ("elefant", retrieved)


def test_schedule_standings_and_team_mappings_keep_source_ids():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    fixture = {
        "fixture_id": 102, "league_id": 253, "season": 2027,
        "match_date": None, "home_team_id": 1, "home_team_name": "Home",
        "away_team_id": 2, "away_team_name": "Away",
        "venue_id": 7, "venue_name": "Stadium", "venue_city": "Denver",
    }
    standing = {
        "league_id": 253, "season": 2026, "group_name": "Western Conference",
        "team_id": 1, "team_name": "Home", "rank": 4,
    }
    team = {"team_id": 1, "team_name": "Home", "logo": "https://example.test/logo.png", "venue_id": 7}
    assert _schedule_row(fixture, retrieved)[0:3] == (102, 253, 2027)
    assert _schedule_row(fixture, retrieved)[8:11] == (7, "Stadium", "Denver")
    assert _standing_row(standing, retrieved)[0:6] == (
        253, 2026, "Western Conference", 1, "Home", 4
    )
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
