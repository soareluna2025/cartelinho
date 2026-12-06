"""Build a provenance-preserving MLS recovery registry from an archived run.

Offline only: reads one JSON artifact and writes JSON files under Lambda.
Never connects to PostgreSQL or external APIs.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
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
    if isinstance(metadata, dict):
        return metadata
    if isinstance(metadata, list):
        for item in metadata:
            if isinstance(item, dict):
                return item
    return {}


def _provenance(
    source: str, source_id: Any, metadata: dict[str, Any],
    raw_field: str, value: Any,
) -> dict[str, Any]:
    return {
        "value": value,
        "source": source,
        "source_record_id": str(source_id) if source_id is not None else None,
        "source_id": str(source_id) if source_id is not None else None,
        "source_url": metadata.get("url"),
        "collected_at": metadata.get("collected_at"),
        "timestamp_basis": metadata.get("timestamp_basis", "source_collection_timestamp"),
        "raw_field": raw_field,
        "validation_status": "source_value_present",
        "validation": "source_value_present",
    }


def _xg_field(record: dict[str, Any], side: str) -> tuple[str | None, Any]:
    return _first(record, (
        f"{side}_team_xgoals", f"{side}_xg", f"{side}_xgoals",
        f"{side}_xgoals_total", f"{side}_expected_goals", f"{side}_xg_total",
    ))


def _valid_xg(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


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
    xg_id = xg_record.get("game_id") or xg_record.get("id")
    official_id = official.get("source_id") or official_record.get("match_id") or official_record.get("id")
    xg_status = xg_match.get("status", "missing")
    xg_link_valid = (
        xg_status == "matched_by_game_id"
        and xg_id is not None
        and asa_id is not None
        and str(xg_id) == str(asa_id)
    )
    asa_orientation = asa.get("orientation")
    xg_orientation_valid = asa_orientation in ("home_away", "reversed")
    xg_score_match = (
        xg_link_valid
        and all(
            xg_record.get(f"{side}_goals") == asa_game.get(f"{side}_score")
            for side in ("home", "away")
        )
    )
    if xg_orientation_valid and asa_game and xg_record:
        # ASA xGoals uses the same home/away orientation as the ASA games record.
        # The separate ASA-to-PostgreSQL orientation is applied only when mapping xG
        # values onto the target fixture.
        expected_xg_teams = (
            asa_game.get("home_team_id"), asa_game.get("away_team_id")
        )
        xg_team_identity_valid = (
            (xg_record.get("home_team_id"), xg_record.get("away_team_id"))
            == expected_xg_teams and all(expected_xg_teams)
        )
    else:
        xg_team_identity_valid = False
    xg_meta = _source_meta(artifact, "asa_game_xgoals")
    postgres_meta = _source_meta(artifact, "postgres_targets")
    if not postgres_meta.get("collected_at"):
        postgres_meta = {
            **postgres_meta,
            "collected_at": artifact.get("generated_at"),
            "timestamp_basis": "artifact_run_timestamp_proxy",
        }
    fields: dict[str, dict[str, Any]] = {}

    for canonical, raw_field in (
        ("lambda_home_goals", "home_goals"),
        ("lambda_away_goals", "away_goals"),
    ):
        value = target.get(raw_field)
        if value is not None:
            fields[canonical] = _provenance(
                "AlohaScan fixtures_history (read-only reference)",
                fixture_id, postgres_meta, raw_field, value,
            )
            fields[canonical]["validation_status"] = "reference_identity_score"
            fields[canonical]["validation"] = "reference_identity_score"

    if (
        xg_link_valid and xg_orientation_valid
        and xg_score_match and xg_team_identity_valid
    ):
        source_sides = (
            {"home": "home", "away": "away"}
            if asa_orientation == "home_away"
            else {"home": "away", "away": "home"}
        )
        for target_side, source_side in source_sides.items():
            raw_field, value = _xg_field(xg_record, source_side)
            if raw_field and _valid_xg(value):
                fields[f"{target_side}_xg"] = _provenance(
                    "American Soccer Analysis /mls/games/xgoals",
                    xg_id, xg_meta, raw_field, value,
                )
                fields[f"{target_side}_xg"]["team_orientation"] = (
                    f"ASA {source_side} mapped to target {target_side}"
                )

    asa_status = asa.get("status", "missing")
    official_status = official.get("status", "missing")
    score_match = asa.get("score_match") is True
    xg_pair_available = "home_xg" in fields and "away_xg" in fields

    if asa_status != "matched":
        validation_status = "UNMATCHED_ASA"
    elif not score_match:
        validation_status = "REVIEW_SCORE_MISMATCH"
    elif not xg_link_valid:
        validation_status = "ASA_SCORE_CONFIRMED_XG_LINK_MISSING"
    elif not xg_orientation_valid:
        validation_status = "ASA_SCORE_CONFIRMED_XG_ORIENTATION_UNRESOLVED"
    elif not xg_team_identity_valid:
        validation_status = "ASA_SCORE_CONFIRMED_XG_TEAM_IDENTITY_MISMATCH"
    elif not xg_score_match:
        validation_status = "ASA_SCORE_CONFIRMED_XG_SCORE_MISMATCH"
    elif xg_pair_available:
        validation_status = "ASA_SCORE_CONFIRMED_XG_COMPLETE"
    elif "home_xg" in fields or "away_xg" in fields:
        validation_status = "ASA_SCORE_CONFIRMED_XG_PARTIAL"
    else:
        validation_status = "ASA_SCORE_CONFIRMED_XG_VALUES_MISSING"

    return {
        "fixture_id": fixture_id,
        "competition_id": "MLS",
        "competition": "MLS",
        "league_id": 253,
        "season": target.get("season", 2026),
        "kickoff_utc": target.get("match_date"),
        "home_team": target.get("home_team_name") or target.get("home_team"),
        "away_team": target.get("away_team_name") or target.get("away_team"),
        "status": target.get("status_short"),
        "score": {
            "home": target.get("home_goals"),
            "away": target.get("away_goals"),
        },
        "final_score": {
            "home": target.get("home_goals"),
            "away": target.get("away_goals"),
            "status": target.get("status_short"),
        },
        "source_matches": {
            "asa_game_id": str(asa_id) if asa_id is not None else None,
            "asa_match_status": asa_status,
            "asa_match_confidence": asa.get("match_confidence"),
            "asa_score_match": score_match if asa_status == "matched" else None,
            "asa_xgoals_status": xg_status,
            "asa_xgoals_link_valid": xg_link_valid,
            "asa_orientation": asa_orientation,
            "asa_xgoals_orientation_valid": xg_orientation_valid,
            "asa_xgoals_score_match": xg_score_match,
            "asa_xgoals_team_identity_match": xg_team_identity_valid,
            "mls_official_match_id": str(official_id) if official_id is not None else None,
            "mls_official_status": official_status,
        },
        "fields": fields,
        "validation": {
            "status": validation_status,
            "identity_source": "fixtures_history",
            "score_reference": "fixtures_history",
            "external_score_crosscheck": (
                "matched" if score_match else
                "mismatch" if asa_status == "matched" else "not_available"
            ),
            "xg_available": xg_pair_available,
        },
        "raw_source_records": {
            "asa_game": asa_game,
            "asa_xgoals": xg_record,
            "mls_official_match": official_record,
            "mls_official_detail": match.get("mls_official_detail"),
        },
    }


def build_registry(artifact: dict[str, Any]) -> dict[str, Any]:
    matches = artifact.get("matches")
    if not isinstance(matches, list):
        raise ValueError("Artifact has no matches array")
    if any(not isinstance(item, dict) for item in matches):
        raise ValueError("Artifact matches array contains a non-object record")

    records = [normalize_match(item, artifact) for item in matches]
    if any(record["fixture_id"] is None for record in records):
        raise ValueError("At least one target match has no fixture_id")

    id_counts = Counter(str(row["fixture_id"]) for row in records)
    duplicate_ids = sorted(item for item, count in id_counts.items() if count > 1)
    counts = {
        "target_matches": len(records),
        "unique_fixture_ids": len(id_counts),
        "duplicate_fixture_ids": len(duplicate_ids),
        "asa_matched": sum(r["source_matches"]["asa_match_status"] == "matched" for r in records),
        "asa_score_confirmed": sum(r["source_matches"]["asa_score_match"] is True for r in records),
        "asa_xg_pair_available": sum(r["validation"]["xg_available"] for r in records),
        "asa_xg_partial": sum(r["validation"]["status"] == "ASA_SCORE_CONFIRMED_XG_PARTIAL" for r in records),
        "official_mls_matched": sum(r["source_matches"]["mls_official_status"] == "matched" for r in records),
        "score_review_required": sum(
            r["validation"]["status"] in ("UNMATCHED_ASA", "REVIEW_SCORE_MISMATCH")
            for r in records
        ),
        "xg_review_required": sum(
            r["validation"]["status"] in (
                "ASA_SCORE_CONFIRMED_XG_LINK_MISSING",
                "ASA_SCORE_CONFIRMED_XG_ORIENTATION_UNRESOLVED",
                "ASA_SCORE_CONFIRMED_XG_TEAM_IDENTITY_MISMATCH",
                "ASA_SCORE_CONFIRMED_XG_SCORE_MISMATCH",
                "ASA_SCORE_CONFIRMED_XG_PARTIAL",
                "ASA_SCORE_CONFIRMED_XG_VALUES_MISSING",
            ) for r in records
        ),
        "review_required": sum(
            r["validation"]["status"] in (
                "UNMATCHED_ASA", "REVIEW_SCORE_MISMATCH",
                "ASA_SCORE_CONFIRMED_XG_LINK_MISSING",
                "ASA_SCORE_CONFIRMED_XG_ORIENTATION_UNRESOLVED",
                "ASA_SCORE_CONFIRMED_XG_TEAM_IDENTITY_MISMATCH",
                "ASA_SCORE_CONFIRMED_XG_SCORE_MISMATCH",
                "ASA_SCORE_CONFIRMED_XG_PARTIAL",
                "ASA_SCORE_CONFIRMED_XG_VALUES_MISSING",
            ) for r in records
        ),
    }
    errors = []
    if duplicate_ids:
        errors.append("Duplicate fixture_id values found")
    if counts["target_matches"] != counts["unique_fixture_ids"]:
        errors.append("Target count differs from unique fixture count")

    return {
        "schema_version": "1.1.0",
        "registry_version": "1.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_run_id": artifact.get("run_id"),
        "scope": artifact.get("scope", {}),
        "source_artifact_generated_at": artifact.get("generated_at"),
        "policy": {
            "database_writes": False,
            "external_requests": False,
            "final_score_authority": "AlohaScan fixtures_history (read-only reference)",
            "external_xg_source": "American Soccer Analysis",
            "raw_source_records_retained": True,
            "unmatched_or_conflicting_values_are_not_silently_promoted": True,
        },
        "counts": counts,
        "errors": errors,
        "validation_status_counts": dict(sorted(Counter(
            row["validation"]["status"] for row in records
        ).items())),
        "matches": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="raw_and_matches.json")
    parser.add_argument(
        "--output-dir", type=Path,
        help="Defaults to data/mls-usa/normalized/<RUN_ID>",
    )
    args = parser.parse_args()
    artifact = json.loads(args.input.read_text(encoding="utf-8"))
    registry = build_registry(artifact)
    run_id = str(registry.get("source_run_id") or args.input.parent.name)
    output_dir = args.output_dir or Path("data/mls-usa/normalized") / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    registry_path = output_dir / "registry.json"
    summary_path = output_dir / "summary.json"
    registry_path.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    summary = {key: value for key, value in registry.items() if key != "matches"}
    summary["artifact"] = str(registry_path)
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if registry["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
