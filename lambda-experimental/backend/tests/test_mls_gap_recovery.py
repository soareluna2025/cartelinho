import unittest

from backend.platform.audit.mls_gap_recovery import (
    collect_paginated_rows,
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

    def test_collects_all_pages_until_short_page(self):
        responses = {
            1: ([{"match_id": f"m{i}"} for i in range(100)], {"http_status": 200}),
            2: ([{"match_id": f"m{i}"} for i in range(100, 125)], {"http_status": 200}),
        }

        def fetch_page(page):
            return responses[page]

        rows, metadata = collect_paginated_rows(fetch_page, per_page=100, max_pages=3)
        self.assertEqual(len(rows), 125)
        self.assertEqual(len(metadata), 2)
        self.assertEqual(rows[-1]["match_id"], "m124")

    def test_fails_closed_when_any_page_fails(self):
        def fetch_page(page):
            if page == 1:
                return ([{"match_id": "m1"}] * 100, {"http_status": 200})
            return (None, {"http_status": 503, "error": "unavailable"})

        with self.assertRaisesRegex(RuntimeError, "page 2"):
            collect_paginated_rows(fetch_page, per_page=100, max_pages=3)

    def test_fails_closed_when_safety_page_limit_is_exceeded(self):
        def fetch_page(page):
            return ([{"match_id": str(page)}] * 100, {"http_status": 200})

        with self.assertRaisesRegex(RuntimeError, "safety limit"):
            collect_paginated_rows(fetch_page, per_page=100, max_pages=2)


if __name__ == "__main__":
    unittest.main()
