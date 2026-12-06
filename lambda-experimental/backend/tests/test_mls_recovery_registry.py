import unittest

from backend.platform.audit.mls_recovery_registry import build_registry
from lambda_experimental.registry import validate_registry


class MlsRecoveryRegistryTests(unittest.TestCase):
    def setUp(self):
        self.artifact = {
            "run_id": "test-run",
            "generated_at": "2026-12-06T15:00:00+00:00",
            "scope": {"league_id": 253, "season": 2026, "target_matches": 1},
            "sources": {
                "asa_games": {"metadata": {
                    "url": "https://asa.test/games",
                    "collected_at": "2026-12-06T15:00:00Z",
                }},
                "asa_game_xgoals": {"metadata": {
                    "url": "https://asa.test/xgoals",
                    "collected_at": "2026-12-06T15:00:01Z",
                }},
                "mls_official_match_lists": {"metadata": []},
            },
            "matches": [{
                "postgres": {
                    "fixture_id": 123,
                    "match_date": "2026-08-01T22:00:00+00:00",
                    "home_team_name": "Home FC",
                    "away_team_name": "Away FC",
                    "home_goals": 2,
                    "away_goals": 1,
                    "status_short": "FT",
                    "season": 2026,
                },
                "asa": {
                    "status": "matched",
                    "source_id": "asa-123",
                    "match_confidence": 1.0,
                    "orientation": "home_away",
                    "score_match": True,
                    "record": {"game_id": "asa-123", "home_score": 2, "away_score": 1, "home_team_id": "asa-home", "away_team_id": "asa-away"},
                },
                "asa_xgoals": {
                    "status": "matched_by_game_id",
                    "record": {
                        "game_id": "asa-123",
                        "home_goals": 2,
                        "away_goals": 1,
                        "home_team_id": "asa-home",
                        "away_team_id": "asa-away",
                        "home_team_xgoals": 1.7,
                        "away_team_xgoals": 0.8,
                    },
                },
                "mls_official": {
                    "status": "matched",
                    "source_id": "mls-123",
                    "record": {"match_id": "mls-123"},
                },
                "mls_official_detail": None,
            }],
        }

    def test_builds_provenance_preserving_record(self):
        result = build_registry(self.artifact)
        self.assertEqual(result["counts"]["target_matches"], 1)
        self.assertEqual(result["counts"]["asa_score_confirmed"], 1)
        self.assertEqual(result["counts"]["asa_xg_pair_available"], 1)
        self.assertEqual(result["validation_status_counts"]["ASA_SCORE_CONFIRMED_XG_COMPLETE"], 1)
        record = result["matches"][0]
        field = record["fields"]["home_xg"]
        self.assertEqual(field["value"], 1.7)
        self.assertEqual(field["source_id"], "asa-123")
        self.assertEqual(field["raw_field"], "home_team_xgoals")
        self.assertEqual(field["source_url"], "https://asa.test/xgoals")
        self.assertEqual(field["collected_at"], "2026-12-06T15:00:01Z")
        self.assertEqual(record["validation"]["status"], "ASA_SCORE_CONFIRMED_XG_COMPLETE")

    def test_output_passes_shared_canonical_registry_validator(self):
        report = validate_registry(build_registry(self.artifact))
        self.assertTrue(report["validation_passed"], report["invalid_records"])
        self.assertEqual(report["total_matches"], 1)

    def test_score_confirmation_is_independent_of_xg_availability(self):
        self.artifact["matches"][0]["asa_xgoals"] = {
            "status": "not_found_for_matched_game_id"
        }
        record = build_registry(self.artifact)["matches"][0]
        self.assertTrue(record["source_matches"]["asa_score_match"])
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_LINK_MISSING",
        )
        self.assertFalse(record["validation"]["xg_available"])
        self.assertEqual(build_registry(self.artifact)["counts"]["xg_review_required"], 1)

    def test_rejects_xg_record_linked_to_different_game(self):
        self.artifact["matches"][0]["asa_xgoals"]["record"]["game_id"] = "asa-other"
        record = build_registry(self.artifact)["matches"][0]
        self.assertFalse(record["source_matches"]["asa_xgoals_link_valid"])
        self.assertNotIn("home_xg", record["fields"])
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_LINK_MISSING",
        )

    def test_reports_partial_xg_without_claiming_complete_pair(self):
        del self.artifact["matches"][0]["asa_xgoals"]["record"]["away_team_xgoals"]
        result = build_registry(self.artifact)
        record = result["matches"][0]
        self.assertIn("home_xg", record["fields"])
        self.assertNotIn("away_xg", record["fields"])
        self.assertFalse(record["validation"]["xg_available"])
        self.assertEqual(result["counts"]["asa_xg_partial"], 1)

    def test_swaps_xg_sides_when_asa_home_away_orientation_is_reversed(self):
        self.artifact["matches"][0]["asa"]["orientation"] = "reversed"
        record = build_registry(self.artifact)["matches"][0]
        self.assertEqual(record["fields"]["home_xg"]["value"], 0.8)
        self.assertEqual(record["fields"]["home_xg"]["raw_field"], "away_team_xgoals")
        self.assertEqual(record["fields"]["away_xg"]["value"], 1.7)
        self.assertEqual(record["fields"]["away_xg"]["raw_field"], "home_team_xgoals")
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_COMPLETE",
        )

    def test_does_not_promote_xg_when_asa_orientation_is_unknown(self):
        self.artifact["matches"][0]["asa"]["orientation"] = None
        record = build_registry(self.artifact)["matches"][0]
        self.assertNotIn("home_xg", record["fields"])
        self.assertNotIn("away_xg", record["fields"])
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_ORIENTATION_UNRESOLVED",
        )

    def test_rejects_negative_xg_value(self):
        self.artifact["matches"][0]["asa_xgoals"]["record"]["home_team_xgoals"] = -0.2
        record = build_registry(self.artifact)["matches"][0]
        self.assertNotIn("home_xg", record["fields"])
        self.assertIn("away_xg", record["fields"])
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_PARTIAL",
        )

    def test_rejects_boolean_as_numeric_xg(self):
        self.artifact["matches"][0]["asa_xgoals"]["record"]["home_team_xgoals"] = True
        record = build_registry(self.artifact)["matches"][0]
        self.assertNotIn("home_xg", record["fields"])

    def test_rejects_xg_when_xg_record_score_differs_from_asa_game_score(self):
        self.artifact["matches"][0]["asa_xgoals"]["record"]["away_goals"] = 0
        record = build_registry(self.artifact)["matches"][0]
        self.assertFalse(record["source_matches"]["asa_xgoals_score_match"])
        self.assertNotIn("home_xg", record["fields"])
        self.assertNotIn("away_xg", record["fields"])
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_SCORE_MISMATCH",
        )

    def test_rejects_xg_when_team_identity_differs_from_asa_game(self):
        self.artifact["matches"][0]["asa_xgoals"]["record"]["home_team_id"] = "wrong-team"
        record = build_registry(self.artifact)["matches"][0]
        self.assertFalse(record["source_matches"]["asa_xgoals_team_identity_match"])
        self.assertNotIn("home_xg", record["fields"])
        self.assertEqual(
            record["validation"]["status"],
            "ASA_SCORE_CONFIRMED_XG_TEAM_IDENTITY_MISMATCH",
        )

    def test_flags_score_conflict(self):
        self.artifact["matches"][0]["asa"]["score_match"] = False
        result = build_registry(self.artifact)
        self.assertEqual(
            result["matches"][0]["validation"]["status"],
            "REVIEW_SCORE_MISMATCH",
        )
        self.assertEqual(result["counts"]["review_required"], 1)

    def test_detects_duplicate_fixture_ids(self):
        self.artifact["matches"].append(dict(self.artifact["matches"][0]))
        result = build_registry(self.artifact)
        self.assertEqual(result["counts"]["duplicate_fixture_ids"], 1)
        self.assertTrue(result["errors"])

    def test_rejects_target_without_fixture_id(self):
        self.artifact["matches"][0]["postgres"]["fixture_id"] = None
        with self.assertRaisesRegex(ValueError, "fixture_id"):
            build_registry(self.artifact)

    def test_rejects_non_object_match(self):
        self.artifact["matches"].append("invalid")
        with self.assertRaisesRegex(ValueError, "non-object"):
            build_registry(self.artifact)


if __name__ == "__main__":
    unittest.main()
