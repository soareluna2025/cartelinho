"""Read-only validation and coverage audit for normalized MLS registries.

This module establishes data integrity and score-label eligibility. It does not
claim that a predictive model is ready or validated.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from datetime import datetime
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


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _valid_xg(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def audit_registry(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic audit; never modifies the supplied payload."""
    if not isinstance(payload, dict):
        raise MLSRegistryError("Registry root must be an object")
    matches = payload.get("matches")
    if not isinstance(matches, list):
        raise MLSRegistryError("Registry must contain a matches array")

    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    ids: list[str] = []
    seasons: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    xg_complete = 0
    xg_partial = 0
    score_confirmed = 0
    official_linked = 0
    score_eligible = 0

    for index, match in enumerate(matches):
        if not isinstance(match, dict):
            issues.append({"index": index, "code": "MATCH_NOT_OBJECT"})
            continue

        fixture_id = match.get("fixture_id")
        missing = [field for field in REQUIRED_MATCH_FIELDS if field not in match]
        if missing:
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "REQUIRED_FIELDS_MISSING",
                "fields": missing,
            })

        if fixture_id is None or not str(fixture_id).strip():
            issues.append({"index": index, "code": "FIXTURE_ID_MISSING"})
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
        if (
            provider_league_id is not None
            and str(provider_league_id) != str(EXPECTED_PROVIDER_LEAGUE_ID)
        ):
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "PROVIDER_LEAGUE_ID_MISMATCH",
                "value": provider_league_id,
            })

        season = match.get("season")
        if season is None or str(season).strip() == "":
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "SEASON_MISSING",
            })
        else:
            seasons[str(season)] += 1

        identity_missing = [
            field for field in ("kickoff_utc", "home_team", "away_team")
            if match.get(field) is None or str(match.get(field)).strip() == ""
        ]
        if identity_missing:
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "MATCH_IDENTITY_INCOMPLETE",
                "fields": identity_missing,
            })
        elif match.get("home_team") == match.get("away_team"):
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "IDENTICAL_HOME_AWAY_TEAMS",
            })

        if match.get("kickoff_utc") and not _valid_timestamp(match["kickoff_utc"]):
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "KICKOFF_TIMESTAMP_INVALID",
            })

        validation = match.get("validation")
        if not isinstance(validation, dict) or not validation.get("status"):
            validation_status = "UNKNOWN"
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "VALIDATION_STATUS_MISSING",
            })
        else:
            validation_status = str(validation["status"])
        statuses[validation_status] += 1

        source_matches_for_xg = match.get("source_matches")
        if (
            isinstance(source_matches_for_xg, dict)
            and source_matches_for_xg.get("asa_xgoals_score_match") is False
        ):
            warnings.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "XG_SCORE_MISMATCH_QUARANTINED",
                "message": "ASA xG values are retained in raw evidence but excluded from usable fields because their embedded score conflicts with the ASA game record.",
            })
        elif validation_status == "ASA_SCORE_CONFIRMED_XG_SCORE_MISMATCH":
            warnings.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "XG_SCORE_MISMATCH_QUARANTINED",
                "message": "xG values are quarantined because their embedded score conflicts with the ASA game record.",
            })

        external_score = (
            validation.get("external_score_crosscheck")
            if isinstance(validation, dict)
            else None
        )
        if external_score == "matched":
            score_confirmed += 1
            score_eligible += 1
        else:
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "EXTERNAL_SCORE_NOT_CONFIRMED",
                "value": external_score or "not_available",
            })

        source_matches = match.get("source_matches")
        if (
            isinstance(source_matches, dict)
            and source_matches.get("mls_official_status") == "matched"
        ):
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
        if fields is None:
            fields = {}
        if not isinstance(fields, dict):
            issues.append({
                "index": index,
                "fixture_id": fixture_id,
                "code": "FIELDS_NOT_OBJECT",
            })
            fields = {}

        xg_present = []
        xg_valid = []
        for field_name in ("home_xg", "away_xg"):
            field = fields.get(field_name)
            if field is None:
                continue
            xg_present.append(field_name)
            if not isinstance(field, dict):
                warnings.append({
                    "index": index,
                    "fixture_id": fixture_id,
                    "code": "XG_FIELD_NOT_OBJECT",
                    "field": field_name,
                })
                continue
            missing_provenance = [
                key for key in ("source", "source_record_id", "raw_field")
                if field.get(key) in (None, "")
            ]
            if missing_provenance:
                warnings.append({
                    "index": index,
                    "fixture_id": fixture_id,
                    "code": "XG_PROVENANCE_INCOMPLETE",
                    "field": field_name,
                    "missing": missing_provenance,
                })
                continue
            if not _valid_xg(field.get("value")):
                warnings.append({
                    "index": index,
                    "fixture_id": fixture_id,
                    "code": "XG_VALUE_INVALID",
                    "field": field_name,
                })
                continue
            xg_valid.append(field_name)

        if len(xg_valid) == 2:
            xg_complete += 1
        elif xg_present:
            xg_partial += 1

    duplicate_ids = sorted(
        fixture_id for fixture_id, count in Counter(ids).items() if count > 1
    )
    for fixture_id in duplicate_ids:
        issues.append({
            "fixture_id": fixture_id,
            "code": "DUPLICATE_FIXTURE_ID",
        })

    unique_ids = len(set(ids))
    integrity_passed = bool(matches) and not issues
    score_labels_confirmed = bool(matches) and score_eligible == len(matches)
    return {
        "engine_id": "mls-usa",
        "competition": EXPECTED_COMPETITION,
        "provider_league_id": EXPECTED_PROVIDER_LEAGUE_ID,
        "registry_version": payload.get("registry_version") or payload.get("schema_version"),
        "source_run_id": payload.get("source_run_id"),
        "total_records": len(matches),
        "unique_fixture_ids": unique_ids,
        "duplicate_fixture_ids": len(duplicate_ids),
        "season_coverage": dict(sorted(seasons.items())),
        "validation_status_counts": dict(sorted(statuses.items())),
        "score_confirmed_records": score_confirmed,
        "score_label_eligible_records": score_eligible,
        "official_mls_linked_records": official_linked,
        "xg_complete_records": xg_complete,
        "xg_partial_records": xg_partial,
        "xg_quarantined_records": sum(
            item["code"] == "XG_SCORE_MISMATCH_QUARANTINED"
            for item in warnings
        ),
        "integrity_passed": integrity_passed,
        "score_labels_confirmed": score_labels_confirmed,
        "ready_for_modeling": False,
        "model_status": "not_implemented",
        "issues": issues,
        "warnings": warnings,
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
