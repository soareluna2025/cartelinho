from unittest.mock import MagicMock

from backend.leagues.mls import screens


def test_match_stats_status_exposes_partial_coverage_and_keeps_source_separate(monkeypatch):
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (187, 160, 0, 27)
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    report = screens.match_stats_source_status()

    assert report == {
        "source": "match_stats",
        "status": "partial",
        "database": "lambda_read_only",
        "fixture_groups": 187,
        "matched_fixture_groups": 160,
        "partial_fixture_groups": 0,
        "unmatched_fixture_groups": 27,
        "missing_xg_fixture_groups": 27,
        "matched_coverage_pct": 85.56,
        "coverage_denominator": (
            "fixture groups present in usa_mls.match_stats_xg; "
            "not all MLS history matches"
        ),
        "coverage_note": (
            "unmatched means both expected_goals values are missing; "
            "the fixture/team ID mapping can still be valid"
        ),
    }
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_match_stats_status_reports_not_synced_without_rows(monkeypatch):
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (0, 0, 0, 0)
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    report = screens.match_stats_source_status()

    assert report["status"] == "not_synced"
    assert report["missing_xg_fixture_groups"] == 0
    assert report["matched_coverage_pct"] == 0.0
