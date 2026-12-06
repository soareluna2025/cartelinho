"""Build a provenance-preserving MLS recovery registry from an archived run.

Offline only: reads one JSON artifact and writes JSON files under Lambda.
Never connects to PostgreSQL or external APIs.
"""
from __future__ import annotations
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _first(record: dict[str, Any], names: tuple[str, ...]) -> tuple[str | None, Any]:
    for name in names:
        value = record.get(name)
        if value is not None and value != "":
            return name, value
    return None, None


def _source_meta(artifact: dict[str, Any], key: str) -> dict[str, Any]:
    source = artifact.get("sources", {}).get(key, {})
    metadata = source.get("metadata")
    if isinstance(metadata, list):
        metadata = metadata[0] if metadata else {}
    return metadata if isinstance(metadata, dict) else {}


def _provenance(source: str, source_id: Any, metadata: dict[str, Any],
                raw_field: str, value: Any) -> dict[str, Any]:
    return {
        "value": value, "source": source,
        "source_id": str(source_id) if source_id is not None else None,
        "source_url": metadata.get("url"),
        "collected_at": metadata.get("collected_at"),
        "raw_field": raw_field, "validation": "source_value_present",
    }


def _xg_field(record: dict[str, Any], side: str) -> tuple[str | None, Any]:
    return _first(record, (
        f"{side}_xg", f"{side}_xgoals", f"{side}_xgoals_total",
        f"{side}_expected_goals", f"{side}_xg_total",
    ))


def normalize_match(match: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    target = match.get("postgres") or {}
    asa = match.get("asa") or {}
    asa_game = asa.get("record") if isinstance(asa.get("record"), dict) else {}
    xg_match = match.get("asa_xgoals") or {}
    xg_record = xg_match.get("record") if isinstance(xg_match.get("record"), dict) else {}
    official = match.get("mls_official") or {}
    official_record = official.get("record") if isinstance(official.get("record"), dict) else {}
    fixture_id = target.get("fixture_id")
    asa_id = asa.get("source_id") or asa_game.get("game_id") or asa_game.get("id")
    official_id = official.get("source_id") or official_record.get("match_id") or official_record.get("id")
    asa_meta = _source_meta(artifact, "asa_games")
    xg_meta = _source_meta(artifact, "asa_game_xgoals")
    fields: dict[str, dict[str, Any]] = {}

    for canonical, raw_field in (("lambda_home_goals", "home_goals"),
                                 ("lambda_away_goals", "away_goals")):
        value = target.get(raw_field)
        if value is not None:
            fields[canonical] = _provenance(
                "AlohaScan fixtures_history (read-only reference)", fixture_id, {},
                raw_field, value,
            )
            fields[canonical]["validation"] = "reference_identity_score"

    for side in ("home", "away"):
        raw_field, value = _xg_field(xg_record, side)
        if raw_field:
            fields[f"{side}_xg"] = _provenance(
                "American Soccer Analysis /mls/games/xgoals",
                asa_id, xg_meta, raw_field, value,
            )

    asa_status = asa.get("status", "missing")
    xg_status = xg_match.get("status", "missing")
    official_status = official.get("status", "missing")
    score_match = bool(asa.get("score_match"))
    if asa_status == "matched" and not score_match:
        validation_status = "REVIEW_SCORE_MISMATCH"
    elif asa_status != "matched":
        validation_status = "UNMATCHED_ASA"
    elif xg_status != "matched_by_game_id":
        validation_status = "ASA_MATCHED_XG_MISSING"
    else:
        validation_status = "ASA_MATCHED_SCORE_CONFIRMED"

    return {
        "fixture_id": fixture_id, "competition": "MLS", "league_id": 253,
        "season": target.get("season", 2026), "kickoff_utc": target.get("match_date"),
        "home_team": target.get("home_team_name") or target.get("home_team"),
        "away_team": target.get("away_team_name") or target.get("away_team"),
        "final_score": {"home": target.get("home_goals"), "away": target.get("away_goals"),
                        "status": target.get("status_short")},
        "source_matches": {
            "asa_game_id": str(asa_id) if asa_id is not None else None,
            "asa_match_status": asa_status, "asa_match_confidence": asa.get("match_confidence"),
            "asa_orientation": asa.get("orientation"),
            "asa_score_match": score_match if asa_status == "matched" else None,
            "asa_xgoals_status": xg_status,
            "mls_official_match_id": str(official_id) if official_id is not None else None,
            "mls_official_status": official_status,
        },
        "fields": fields,
        "validation": {
            "status": validation_status, "identity_source": "fixtures_history",
            "score_reference": "fixtures_history",
            "external_score_crosscheck": "matched" if score_match else (
                "mismatch" if asa_status == "matched" else "not_available"),
            "xg_available": "home_xg" in fields and "away_xg" in fields,
        },
        "raw_source_records": {
            "asa_game": asa_game, "asa_xgoals": xg_record,
            "mls_official_match": official_record,
            "mls_official_detail": match.get("mls_official_detail"),
        },
    }


def build_registry(artifact: dict[str, Any]) -> dict[str, Any]:
    matches = artifact.get("matches")
    if not isinstance(matches, list):
        raise ValueError("Artifact has no matches array")
    records = [normalize_match(item, artifact) for item in matches if isinstance(item, dict)]
    ids = [str(row["fixture_id"]) for row in records]
    duplicate_ids = sorted({item for item in ids if ids.count(item) > 1})
    counts = {
        "target_matches": len(records), "unique_fixture_ids": len(set(ids)),
        "duplicate_fixture_ids": len(duplicate_ids),
        "asa_matched": sum(r["source_matches"]["asa_match_status"] == "matched" for r in records),
        "asa_score_confirmed": sum(r["source_matches"]["asa_score_match"] is True for r in records),
        "asa_xg_pair_available": sum(r["validation"]["xg_available"] for r in records),
        "official_mls_matched": sum(r["source_matches"]["mls_official_status"] == "matched" for r in records),
        "review_required": sum(r["validation"]["status"] != "ASA_MATCHED_SCORE_CONFIRMED" for r in records),
    }
    errors = []
    if duplicate_ids:
        errors.append("Duplicate fixture_id values found")
    if counts["target_matches"] != counts["unique_fixture_ids"]:
        errors.append("Target count differs from unique fixture count")
    return {
        "schema_version": "1.0.0", "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_run_id": artifact.get("run_id"), "scope": artifact.get("scope", {}),
        "source_artifact_generated_at": artifact.get("generated_at"),
        "policy": {
            "database_writes": False, "external_requests": False,
            "final_score_authority": "AlohaScan fixtures_history (read-only reference)",
            "external_xg_source": "American Soccer Analysis",
            "raw_source_records_retained": True,
            "unmatched_or_conflicting_values_are_not_silently_promoted": True,
        },
        "counts": counts, "errors": errors, "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="raw_and_matches.json")
    parser.add_argument("--output-dir", type=Path,
                        help="Defaults to data/mls-usa/normalized/<RUN_ID>")
    args = parser.parse_args()
    artifact = json.loads(args.input.read_text(encoding="utf-8"))
    registry = build_registry(artifact)
    run_id = str(registry.get("source_run_id") or args.input.parent.name)
    output_dir = args.output_dir or Path("data/mls-usa/normalized") / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    registry_path = output_dir / "registry.json"
    summary_path = output_dir / "summary.json"
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {key: value for key, value in registry.items() if key != "records"}
    summary["artifact"] = str(registry_path)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if registry["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
