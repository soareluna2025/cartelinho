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



def test_legacy_snapshot_import_values_preserve_creation_time_and_validate_pre_kickoff():
    from backend.leagues.mls.snapshots import _snapshot_values

    payload = {
        "fixture_id": "12345",
        "match_date": "2025-06-01T18:00:00Z",
        "created_at": "2025-06-01T17:15:00Z",
        "status": "calculated",
        "formula_version": "mls-lambda-w20-p8-v1",
        "lambda": {
            "lambda_home": 1.2, "lambda_away": 1.4, "lambda_total": 2.6,
            "sample": {"home_attack": 10},
        },
    }
    values = _snapshot_values(payload)
    assert values is not None
    assert values[0] == 12345
    assert values[2] == datetime(2025, 6, 1, 17, 15, tzinfo=timezone.utc)
    assert values[3:6] == (1.2, 1.4, 2.6)
    assert values[7] == '{"home_attack": 10}'

    payload["created_at"] = "2025-06-01T18:15:00Z"
    assert _snapshot_values(payload) is None


def test_legacy_snapshot_import_rejects_non_calculated_or_invalid_lambda():
    from backend.leagues.mls.snapshots import _snapshot_values

    payload = {
        "fixture_id": "12345", "match_date": "2025-06-01T18:00:00Z",
        "created_at": "2025-06-01T17:00:00Z", "status": "insufficient_history",
        "lambda": {"lambda_home": 1, "lambda_away": 1, "lambda_total": 2},
    }
    assert _snapshot_values(payload) is None
