import unittest

from lambda_experimental.registry import validate_record, validate_registry


def valid_match(fixture_id="mls-1001"):
    return {
        "fixture_id": fixture_id,
        "competition_id": "MLS",
        "competition": "MLS",
        "season": 2026,
        "kickoff_utc": "2026-08-01T23:30:00Z",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "status": "FT",
        "score": {"home": 2, "away": 1},
        "fields": {
            "home_xg": {
                "value": 1.42,
                "source": "ASA",
                "source_record_id": "game-1001",
                "collected_at": "2026-12-06T15:05:55Z",
                "validation_status": "matched",
            }
        },
    }


class RegistryValidationTests(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual(validate_record(valid_match()), [])

    def test_missing_provenance_is_rejected(self):
        record = valid_match()
        del record["fields"]["home_xg"]["source_record_id"]
        self.assertIn(
            "missing:fields.home_xg.source_record_id",
            validate_record(record),
        )

    def test_naive_datetime_is_rejected(self):
        record = valid_match()
        record["kickoff_utc"] = "2026-08-01T23:30:00"
        self.assertIn("invalid:kickoff_utc", validate_record(record))

    def test_duplicate_fixture_ids_fail_registry(self):
        report = validate_registry({"matches": [valid_match(), valid_match()]})
        self.assertFalse(report["validation_passed"])
        self.assertEqual(report["duplicate_fixture_ids"], ["mls-1001"])

    def test_empty_registry_fails(self):
        report = validate_registry({"matches": []})
        self.assertFalse(report["validation_passed"])


if __name__ == "__main__":
    unittest.main()
