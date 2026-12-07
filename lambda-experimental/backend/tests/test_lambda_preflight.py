from unittest.mock import MagicMock

from backend.platform.db.lambda_preflight import run_lambda_preflight


def test_lambda_preflight_requires_complete_sync_and_select_only_web_role():
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        ("on",),
        (120, 25, 30, 30, 10, 25),
        ("completed", "120", "120"),
        (True, False, False, False),
        (True, True, False, False),
    ]

    report = run_lambda_preflight(lambda: connection)

    assert report["ready"] is True
    assert report["finished_matches"] == 120
    assert report["latest_sync"]["source_matches"] == 120
    assert report["web_permissions"] == {
        "select": True, "insert": False, "update": False, "delete": False
    }
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_lambda_preflight_rejects_mismatched_sync_counts():
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        ("on",),
        (120, 25, 30, 30, 10, 25),
        ("completed", "121", "120"),
        (True, False, False, False),
        (True, True, False, False),
    ]

    report = run_lambda_preflight(lambda: connection)

    assert report["ready"] is False
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_lambda_preflight_rejects_web_write_permissions():
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        ("on",),
        (120, 25, 30, 30, 10, 25),
        ("completed", "120", "120"),
        (True, True, False, False),
        (True, True, False, False),
    ]

    report = run_lambda_preflight(lambda: connection)

    assert report["ready"] is False
