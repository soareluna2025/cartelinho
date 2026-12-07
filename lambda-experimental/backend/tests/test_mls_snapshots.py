from datetime import datetime, timezone

import pytest

from backend.leagues.mls.snapshots import _parse_datetime


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-06 23:30:00+00", datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)),
        ("2026-12-06 23:30:00+01", datetime(2026, 12, 6, 22, 30, tzinfo=timezone.utc)),
        ("2026-12-06T23:30:00+00:00", datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)),
        ("2026-12-06T23:30:00Z", datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)),
    ],
)
def test_parse_datetime_accepts_short_and_standard_offsets(raw, expected):
    assert _parse_datetime(raw) == expected
