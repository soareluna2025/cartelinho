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
