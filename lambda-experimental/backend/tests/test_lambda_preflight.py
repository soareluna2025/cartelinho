from unittest.mock import MagicMock

from backend.platform.db.lambda_preflight import run_lambda_preflight


def _connection(counts, journal, permissions):
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        ("on",), counts, journal, permissions, (True, True, False, False),
    ]
    return connection


def test_lambda_preflight_requires_complete_sync_and_select_only_web_role():
    permissions = (
        True, False, False, False,
        True, False, False, False,
        True, False, False, False,
        True, False, False, False,
        True, False, False, False,
    )
    connection = _connection(
        (120, 25, 30, 30, 10, 8, 6, 6, 5, 2, 25),
        ("completed", "120", "120"),
        permissions,
    )
    report = run_lambda_preflight(lambda: connection)

    assert report["ready"] is True
    assert report["finished_matches"] == 120
    assert report["match_stats_xg_rows"] == 8
    assert report["venues_with_coordinates"] == 6
    assert report["venues_with_altitude"] == 5
    assert report["calendar_phases"] == 2
    assert report["web_permissions"]["season_calendar"]["select"] is True
    assert report["latest_sync"]["source_matches"] == 120
    assert report["web_permissions"]["matches"] == {
        "select": True, "insert": False, "update": False, "delete": False
    }
    assert report["web_permissions"]["match_stats_xg"]["select"] is True
    assert report["web_permissions"]["venues"]["select"] is True
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_lambda_preflight_rejects_mismatched_sync_counts():
    permissions = (
        True, False, False, False,
        True, False, False, False,
        True, False, False, False,
    )
    connection = _connection(
        (120, 25, 30, 30, 10, 8, 6, 6, 5, 25),
        ("completed", "121", "120"),
        permissions,
    )
    report = run_lambda_preflight(lambda: connection)
    assert report["ready"] is False
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_lambda_preflight_rejects_web_write_permissions_on_any_source_table():
    permissions = (
        True, False, False, False,
        True, True, False, False,
        True, False, False, False,
    )
    connection = _connection(
        (120, 25, 30, 30, 10, 8, 6, 6, 5, 25),
        ("completed", "120", "120"),
        permissions,
    )
    report = run_lambda_preflight(lambda: connection)
    assert report["ready"] is False
