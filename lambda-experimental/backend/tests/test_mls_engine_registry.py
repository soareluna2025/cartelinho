"""Offline tests for the independent MLS evidence audit."""
import json

import pytest

from backend.engines.mls_usa.registry import (
    MLSRegistryError,
    audit_registry,
    load_registry,
)


def valid_match(fixture_id=101):
    return {
        "fixture_id": fixture_id,
        "competition_id": "MLS",
        "league_id": 253,
        "season": 2026,
        "kickoff_utc": "2026-03-01T20:00:00Z",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "score": {"home": 2, "away": 1},
        "validation": {
            "status": "ASA_SCORE_CONFIRMED_XG_COMPLETE",
            "external_score_crosscheck": "matched",
        },
        "source_matches": {"mls_official_status": "matched"},
        "fields": {
            "home_xg": {
                "source": "ASA",
                "source_record_id": "g-101",
                "raw_field": "home_xg",
                "value": 1.25,
            },
            "away_xg": {
                "source": "ASA",
                "source_record_id": "g-101",
                "raw_field": "away_xg",
                "value": 0.75,
            },
        },
    }


def test_valid_mls_registry_is_audited_without_claiming_model_is_ready():
    result = audit_registry({
        "registry_version": "1.1.0",
        "source_run_id": "offline-test",
        "matches": [valid_match()],
    })
    assert result["engine_id"] == "mls-usa"
    assert result["total_records"] == 1
    assert result["score_confirmed_records"] == 1
    assert result["official_mls_linked_records"] == 1
    assert result["xg_complete_records"] == 1
    assert result["ready_for_modeling"] is True
    assert result["model_status"] == "not_implemented"


def test_duplicate_fixture_ids_block_model_readiness():
    result = audit_registry({
        "matches": [valid_match(101), valid_match(101)],
    })
    assert result["duplicate_fixture_ids"] == 1
    assert any(item["code"] == "DUPLICATE_FIXTURE_ID" for item in result["issues"])
    assert result["ready_for_modeling"] is False


def test_non_mls_records_are_rejected_from_engine_scope():
    match = valid_match()
    match["competition_id"] = "Ecuador LigaPro"
    result = audit_registry({"matches": [match]})
    assert any(item["code"] == "COMPETITION_SCOPE_MISMATCH" for item in result["issues"])
    assert result["ready_for_modeling"] is False


def test_missing_reference_score_blocks_model_readiness():
    match = valid_match()
    match["score"] = {"home": None, "away": 1}
    result = audit_registry({"matches": [match]})
    assert any(item["code"] == "REFERENCE_SCORE_INVALID" for item in result["issues"])
    assert result["ready_for_modeling"] is False


def test_registry_loader_reads_existing_json(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({"matches": [valid_match()]}), encoding="utf-8")
    assert load_registry(path)["total_records"] == 1


def test_registry_loader_rejects_missing_file(tmp_path):
    with pytest.raises(MLSRegistryError):
        load_registry(tmp_path / "missing.json")


def test_registry_requires_matches_array():
    with pytest.raises(MLSRegistryError):
        audit_registry({"schema_version": "1.1.0"})



def test_invalid_xg_value_blocks_model_readiness():
    match = valid_match()
    match["fields"]["home_xg"]["value"] = -0.2
    result = audit_registry({"matches": [match]})
    assert any(item["code"] == "XG_VALUE_INVALID" for item in result["issues"])
    assert result["ready_for_modeling"] is False



def test_incomplete_match_identity_blocks_model_readiness():
    match = valid_match()
    match["home_team"] = None
    result = audit_registry({"matches": [match]})
    assert any(item["code"] == "MATCH_IDENTITY_INCOMPLETE" for item in result["issues"])
    assert result["ready_for_modeling"] is False
