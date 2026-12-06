import unittest

from backend.platform.audit.mls_recovery_registry import build_registry


class MlsRecoveryRegistryTests(unittest.TestCase):
    def setUp(self):
        self.artifact = {
            "run_id": "test-run", "generated_at": "2026-12-06T15:00:00+00:00",
            "scope": {"league_id": 253, "season": 2026, "target_matches": 1},
            "sources": {
                "asa_games": {"metadata": {"url": "https://asa.test/games", "collected_at": "2026-12-06T15:00:00Z"}},
                "asa_game_xgoals": {"metadata": {"url": "https://asa.test/xgoals", "collected_at": "2026-12-06T15:00:01Z"}},
                "mls_official_match_lists": {"metadata": []},
            },
            "matches": [{
                "postgres": {"fixture_id": 123, "match_date": "2026-08-01T22:00:00+00:00",
                    "home_team_name": "Home FC", "away_team_name": "Away FC",
                    "home_goals": 2, "away_goals": 1, "status_short": "FT", "season": 2026},
                "asa": {"status": "matched", "source_id": "asa-123", "match_confidence": 1.0,
                    "orientation": "home_away", "score_match": True,
                    "record": {"game_id": "asa-123", "home_score": 2, "away_score": 1}},
                "asa_xgoals": {"status": "matched_by_game_id",
                    "record": {"game_id": "asa-123", "home_xgoals": 1.7, "away_xgoals": 0.8}},
                "mls_official": {"status": "matched", "source_id": "mls-123",
                    "record": {"match_id": "mls-123"}},
                "mls_official_detail": None,
            }],
        }

    def test_builds_provenance_preserving_record(self):
        result = build_registry(self.artifact)
        self.assertEqual(result["counts"]["target_matches"], 1)
        self.assertEqual(result["counts"]["asa_score_confirmed"], 1)
        self.assertEqual(result["counts"]["asa_xg_pair_available"], 1)
        field = result["records"][0]["fields"]["home_xg"]
        self.assertEqual(field["value"], 1.7)
        self.assertEqual(field["source_id"], "asa-123")
        self.assertEqual(field["raw_field"], "home_xgoals")
        self.assertEqual(result["records"][0]["validation"]["status"], "ASA_MATCHED_SCORE_CONFIRMED")

    def test_flags_score_conflict(self):
        self.artifact["matches"][0]["asa"]["score_match"] = False
        result = build_registry(self.artifact)
        self.assertEqual(result["records"][0]["validation"]["status"], "REVIEW_SCORE_MISMATCH")
        self.assertEqual(result["counts"]["review_required"], 1)

    def test_keeps_missing_xg_explicit(self):
        self.artifact["matches"][0]["asa_xgoals"] = {"status": "not_found_for_matched_game_id"}
        result = build_registry(self.artifact)
        self.assertFalse(result["records"][0]["validation"]["xg_available"])
        self.assertEqual(result["counts"]["asa_xg_pair_available"], 0)

    def test_detects_duplicate_fixture_ids(self):
        self.artifact["matches"].append(dict(self.artifact["matches"][0]))
        result = build_registry(self.artifact)
        self.assertEqual(result["counts"]["duplicate_fixture_ids"], 1)
        self.assertTrue(result["errors"])


if __name__ == "__main__":
    unittest.main()
