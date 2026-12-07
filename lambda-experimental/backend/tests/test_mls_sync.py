from datetime import date, datetime, timezone
from decimal import Decimal

from backend.platform.sync.mls_sync import (
    _history_row, _jsonable, _raw_values, _schedule_row, _standing_row, _team_row,
)


def test_history_mapping_preserves_fixture_identity_and_nullable_values():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    row = {
        "fixture_id": 101, "league_id": 253, "season": 2026,
        "match_date": None, "status_short": "FT", "home_team_id": 1,
        "home_team_name": "Home", "away_team_id": 2, "away_team_name": "Away",
        "home_goals": 2, "away_goals": 1,
    }
    mapped = _history_row(row, retrieved)
    assert mapped[0:5] == (101, 253, 2026, None, "FT")
    assert mapped[5:11] == (1, "Home", 2, "Away", 2, 1)
    assert mapped[-2:] == ("elefant", retrieved)


def test_schedule_standings_and_team_mappings_keep_source_ids():
    retrieved = datetime(2026, 12, 7, tzinfo=timezone.utc)
    fixture = {
        "fixture_id": 102, "league_id": 253, "season": 2027,
        "match_date": None, "home_team_id": 1, "home_team_name": "Home",
        "away_team_id": 2, "away_team_name": "Away",
    }
    standing = {
        "league_id": 253, "season": 2026, "group_name": "Western Conference",
        "team_id": 1, "team_name": "Home", "rank": 4,
    }
    team = {"team_id": 1, "team_name": "Home", "logo": "https://example.test/logo.png"}
    assert _schedule_row(fixture, retrieved)[0:3] == (102, 253, 2027)
    assert _standing_row(standing, retrieved)[0:6] == (
        253, 2026, "Western Conference", 1, "Home", 4
    )
    assert _team_row(team, retrieved)[:3] == (
        1, "Home", "https://example.test/logo.png"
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
