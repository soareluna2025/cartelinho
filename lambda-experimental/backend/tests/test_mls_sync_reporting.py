from backend.platform.sync.mls_sync import _match_stats_coverage


def test_match_stats_coverage_reports_unmatched_fixture_groups_without_hiding_them():
    report = _match_stats_coverage(matched=160, partial=0, fixture_rows=187)

    assert report["unmatched_fixture_rows"] == 27
    assert report["matched_coverage_pct"] == 85.56
    assert "not all MLS history matches" in report["coverage_denominator"]


def test_match_stats_coverage_handles_one_sided_and_empty_data():
    partial = _match_stats_coverage(matched=8, partial=2, fixture_rows=12)
    empty = _match_stats_coverage(matched=0, partial=0, fixture_rows=0)

    assert partial["unmatched_fixture_rows"] == 2
    assert partial["matched_coverage_pct"] == 66.67
    assert empty["unmatched_fixture_rows"] == 0
    assert empty["matched_coverage_pct"] == 0.0
