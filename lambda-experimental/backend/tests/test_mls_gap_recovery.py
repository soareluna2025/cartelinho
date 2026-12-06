import unittest

from backend.platform.audit.mls_gap_recovery import (
    collect_complete_date_window,
    match_candidate,
    norm_team,
)


class MlsOfficialRecoveryTests(unittest.TestCase):
    def test_normalizes_official_lafc_long_name_to_provider_name(self):
        self.assertEqual(norm_team("Los Angeles Football Club"), norm_team("Los Angeles FC"))

    def test_matches_lafc_with_official_long_name(self):
        target = {
            "match_date": "2026-08-20T01:30:00+00:00",
            "home_team_name": "Colorado Rapids",
            "away_team_name": "Los Angeles FC",
        }
        official = [{
            "planned_kickoff_time": "2026-08-20T01:30:00Z",
            "home_team_name": "Colorado Rapids",
            "away_team_name": "Los Angeles Football Club",
            "match_id": "MLS-MAT-TEST",
        }]
        result = match_candidate(target, official, "MLS official matches")
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["source_id"], "MLS-MAT-TEST")
        self.assertEqual(result["match_confidence"], 1.0)

    def test_splits_full_date_windows_until_every_response_is_below_limit(self):
        def fetch_range(left, right):
            if left == "2026-08-01" and right == "2026-08-04":
                return ([{"match_id": f"m{i}"} for i in range(100)], {"http_status": 200})
            if left == "2026-08-01":
                return ([{"match_id": f"a{i}"} for i in range(40)], {"http_status": 200})
            return ([{"match_id": f"b{i}"} for i in range(30)], {"http_status": 200})

        rows, metadata = collect_complete_date_window(
            fetch_range, "2026-08-01", "2026-08-04", per_page=100
        )
        self.assertEqual(len(rows), 70)
        self.assertEqual(len(metadata), 3)
        self.assertEqual(
            {(m["date_start"], m["date_end"]) for m in metadata},
            {("2026-08-01", "2026-08-04"), ("2026-08-01", "2026-08-02"),
             ("2026-08-03", "2026-08-04")},
        )

    def test_deduplicates_records_repeated_at_date_boundaries(self):
        def fetch_range(left, right):
            if left == right:
                return ([{"match_id": "same"}], {"http_status": 200})
            return ([{"match_id": f"m{i}"} for i in range(100)], {"http_status": 200})

        rows, _ = collect_complete_date_window(
            fetch_range, "2026-08-01", "2026-08-02", per_page=100
        )
        self.assertEqual(len(rows), 1)

    def test_fails_closed_when_one_day_still_hits_limit(self):
        def fetch_range(left, right):
            return ([{"match_id": str(i)} for i in range(100)], {"http_status": 200})

        with self.assertRaisesRegex(RuntimeError, "may be truncated"):
            collect_complete_date_window(
                fetch_range, "2026-08-01", "2026-08-01", per_page=100
            )

    def test_fails_closed_when_any_date_window_request_fails(self):
        def fetch_range(left, right):
            return (None, {"http_status": 503, "error": "unavailable"})

        with self.assertRaisesRegex(RuntimeError, "request failed"):
            collect_complete_date_window(
                fetch_range, "2026-08-01", "2026-08-02", per_page=100
            )

    def test_fails_closed_when_record_has_no_match_id(self):
        def fetch_range(left, right):
            return ([{"home_team_name": "A"}], {"http_status": 200})

        with self.assertRaisesRegex(RuntimeError, "no match_id"):
            collect_complete_date_window(
                fetch_range, "2026-08-01", "2026-08-01", per_page=100
            )



if __name__ == "__main__":
    unittest.main()
