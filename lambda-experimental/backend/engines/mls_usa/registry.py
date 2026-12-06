"""Read-only validation and coverage audit for normalized MLS registries.

This module deliberately does not calculate predictive Lambda values. It first
establishes that the MLS match evidence is structurally safe to model.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any


EXPECTED_COMPETITION = "MLS"
EXPECTED_PROVIDER_LEAGUE_ID = 253
REQUIRED_MATCH_FIELDS = (
    "fixture_id",
    "season",
    "kickoff_utc",
    "home_team",
    "away_team",
    "score",
    "validation",
)


class MLSRegistryError(ValueError):
    """Raised when an input is not a valid MLS normalized registry."""


def audit_registry(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic quality/coverage audit without modifying input."""
    if not isinstance(payload, dict):
        raise MLSRegistryError("Registry root must be an object")
    matches = payload.get("matches")
    if not isinstance(matches, list):
        raise MLSRegistryError("Registry must contain a matches array")

    issues: list[dict[str, Any]] = []
    ids: list[str] = []
    seasons: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    xg_complete = 0
    xg_partial = 0
    score_confirmed = 0
    official_linked = 0

    for index, match in enumerate(matches):
        if not isinstance(match, dict):
            issues.append({"index": index, "code": "MATCH_NOT_OBJECT"})
            continue

        missing = [field for field in REQUIRED_MATCH_FIELDS if field not in match]
        if missing:
            issues.append({
                "index": index,
                "fixture_id": match.get("fixture_id"),
                "code": "REQUIRED_FIELDS_MISSING",
                "fields": missing,
            })
        else:
            empty_identity = [
                field for field in ("season", "kickoff_utc", "home_team", "away_team")
                if match.get(field) is None or str(match.get(field)).strip() == ""
            ]
            if empty_identity:
                issues.append({
                    "index": index,
                    "fixture_id": match.get("fixture_id"),
                    "code": "MATCH_IDENTITY_INCOMPLETE",
                    "fields": empty_identity,
                })

        fixture_id = match.get("fixture_id")
        if fixture_id is None or str(fixture_id).strip() == "":
            issues.append({
                "index": index,
                "code": "FIXTURE_ID_MISSING",
            })
        else:
            ids.append(str(fixture_id))

        competition = match.get("competition_id") or match.get("competition")
        if competition not in (EXPECTED_COMPETITION, "Major League Soccer"):
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "COMPETITION_SCOPE_MISMATCH",
                "value": competition,
            })

        provider_league_id = match.get("league_id")
        if provider_league_id is not None and provider_league_id != EXPECTED_PROVIDER_LEAGUE_ID:
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "PROVIDER_LEAGUE_ID_MISMATCH",
                "value": provider_league_id,
            })

        season = match.get("season")
        if season is not None:
            seasons[str(season)] += 1

        validation = match.get("validation")
        validation_status = (
            validation.get("status", "UNKNOWN")
            if isinstance(validation, dict)
            else "UNKNOWN"
        )
        statuses[str(validation_status)] += 1
        if validation_status == "ASA_SCORE_CONFIRMED_XG_COMPLETE":
            xg_complete += 1
        elif validation_status == "ASA_SCORE_CONFIRMED_XG_PARTIAL":
            xg_partial += 1
        if isinstance(validation, dict) and validation.get("external_score_crosscheck") == "matched":
            score_confirmed += 1

        source_matches = match.get("source_matches")
        if isinstance(source_matches, dict) and source_matches.get("mls_official_status") == "matched":
            official_linked += 1

        score = match.get("score")
        score_valid = isinstance(score, dict)
        if score_valid:
            for side in ("home", "away"):
                goals = score.get(side)
                if (
                    not isinstance(goals, int)
                    or isinstance(goals, bool)
                    or goals < 0
                ):
                    score_valid = False
        if not score_valid:
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "REFERENCE_SCORE_INVALID",
            })

        fields = match.get("fields")
        if isinstance(fields, dict):
            for field_name in ("home_xg", "away_xg"):
                field = fields.get(field_name)
                if field is not None:
                    if (
                        not isinstance(field, dict)
                        or field.get("source") is None
                        or field.get("source_record_id") is None
                        or field.get("raw_field") is None
                    ):
                        issues.append({
                            "index": index,
                            "fixture_id": fixture_id,
                            "code": "XG_PROVENANCE_INCOMPLETE",
                            "field": field_name,
                        })
                    value = field.get("value") if isinstance(field, dict) else None
                    if (
                        not isinstance(value, (int, float))
                        or isinstance(value, bool)
                        or not math.isfinite(value)
                        or value < 0
                    ):
                        issues.append({
                            "index": index,
                            "fixture_id": fixture_id,
                            "code": "XG_VALUE_INVALID",
                            "field": field_name,
                        })

    duplicate_ids = sorted(
        fixture_id for fixture_id, count in Counter(ids).items() if count > 1
    )
    for fixture_id in duplicate_ids:
        issues.append({
            "fixture_id": fixture_id,
            "code": "DUPLICATE_FIXTURE_ID",
        })

    return {
        "engine_id": "mls-usa",
        "competition": EXPECTED_COMPETITION,
        "provider_league_id": EXPECTED_PROVIDER_LEAGUE_ID,
        "registry_version": payload.get("registry_version") or payload.get("schema_version"),
        "source_run_id": payload.get("source_run_id"),
        "total_records": len(matches),
        "unique_fixture_ids": len(set(ids)),
        "duplicate_fixture_ids": len(duplicate_ids),
        "season_coverage": dict(sorted(seasons.items())),
        "validation_status_counts": dict(sorted(statuses.items())),
        "score_confirmed_records": score_confirmed,
        "official_mls_linked_records": official_linked,
        "xg_complete_records": xg_complete,
        "xg_partial_records": xg_partial,
        "issues": issues,
        "ready_for_modeling": bool(matches) and not issues,
        "model_status": "not_implemented",
    }


def load_registry(path: str | Path) -> dict[str, Any]:
    """Load and audit an existing normalized MLS registry; never writes files."""
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MLSRegistryError(f"Cannot read MLS registry: {exc}") from exc
    if not isinstance(payload, dict):
        raise MLSRegistryError("Registry root must be an object")
    return audit_registry(payload)
