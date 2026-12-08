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



def test_import_legacy_snapshot_writes_original_created_at_only_when_pre_kickoff(tmp_path):
    import json
    from unittest.mock import MagicMock

    from backend.leagues.mls.snapshots import import_legacy_snapshots

    scheduled = tmp_path / "mls-usa" / "lambda" / "scheduled"
    scheduled.mkdir(parents=True)
    created = "2025-06-01T17:15:00Z"
    (scheduled / "12345.json").write_text(json.dumps({
        "fixture_id": "12345",
        "match_date": "2025-06-01T18:00:00Z",
        "created_at": created,
        "status": "calculated",
        "formula_version": "legacy-v1",
        "lambda": {"lambda_home": 1.2, "lambda_away": 1.4, "lambda_total": 2.6},
    }), encoding="utf-8")
    cursor = MagicMock()
    cursor.rowcount = 1

    report = import_legacy_snapshots(
        cursor, tmp_path, datetime(2026, 12, 8, tzinfo=timezone.utc)
    )

    assert report == {"imported": 1, "already_present": 0, "rejected": 0}
    sql, params = cursor.execute.call_args.args
    assert "legacy_import" in sql
    assert params[0] == 12345
    assert params[2] == datetime(2025, 6, 1, 17, 15, tzinfo=timezone.utc)
    assert params[7] == "{}"
    assert params[8] == datetime(2025, 6, 1, 18, 0, tzinfo=timezone.utc)



def test_persist_rescheduled_fixture_uses_fixture_and_kickoff_as_snapshot_identity(
    tmp_path, monkeypatch
):
    from unittest.mock import MagicMock

    from backend.leagues.mls import snapshots

    monkeypatch.setattr(
        snapshots,
        "calculate_fixture_lambda",
        lambda history, fixture, config: {
            "lambda_home": 1.3,
            "lambda_away": 0.9,
            "lambda_total": 2.2,
            "sample": {"matches": 20},
        },
    )
    cursor = MagicMock()
    cursor.rowcount = 1
    kickoff = datetime(2026, 12, 12, 18, 0, tzinfo=timezone.utc)

    report = snapshots.persist_database_snapshots(
        cursor,
        [],
        [{"fixture_id": 900005, "match_date": kickoff}],
        tmp_path,
        now=datetime(2026, 12, 8, tzinfo=timezone.utc),
    )

    assert report["created_or_refreshed"] == 1
    sql, params = cursor.execute.call_args.args
    assert "ON CONFLICT (fixture_id) DO UPDATE" in sql
    assert "EXCLUDED.match_start" in sql
    assert "EXCLUDED.match_start > clock_timestamp()" in sql
    assert params[0] == 900005
    assert params[1] == kickoff
