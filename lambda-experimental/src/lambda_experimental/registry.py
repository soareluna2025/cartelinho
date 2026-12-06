"""Provenance-aware normalized match registry.

The registry is deliberately independent of PostgreSQL and external services.
It validates normalized JSON records and never writes to AlohaScan.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REQUIRED_MATCH_FIELDS = (
    "fixture_id",
    "competition_id",
    "competition",
    "season",
    "kickoff_utc",
    "home_team",
    "away_team",
    "status",
)
REQUIRED_PROVENANCE_FIELDS = (
    "source",
    "source_record_id",
    "collected_at",
    "validation_status",
)


def _parse_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except ValueError:
        return False


def _finite_nonnegative(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and value >= 0
    )


def validate_record(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in REQUIRED_MATCH_FIELDS:
        if record.get(field) in (None, ""):
            errors.append(f"missing:{field}")

    if record.get("fixture_id") is not None and not str(record["fixture_id"]).strip():
        errors.append("invalid:fixture_id")
    if record.get("home_team") == record.get("away_team") and record.get("home_team"):
        errors.append("invalid:identical_teams")
    if record.get("kickoff_utc") and not _parse_datetime(record["kickoff_utc"]):
        errors.append("invalid:kickoff_utc")

    score = record.get("score")
    if score is not None:
        if not isinstance(score, dict):
            errors.append("invalid:score")
        else:
            for side in ("home", "away"):
                goals = score.get(side)
                if not isinstance(goals, int) or isinstance(goals, bool) or goals < 0:
                    errors.append(f"invalid:score.{side}")

    fields = record.get("fields", {})
    if not isinstance(fields, dict):
        errors.append("invalid:fields")
        fields = {}
    for field_name, field_data in fields.items():
        if not isinstance(field_data, dict):
            errors.append(f"invalid:fields.{field_name}")
            continue
        for key in REQUIRED_PROVENANCE_FIELDS:
            if field_data.get(key) in (None, ""):
                errors.append(f"missing:fields.{field_name}.{key}")
        if field_data.get("collected_at") and not _parse_datetime(field_data["collected_at"]):
            errors.append(f"invalid:fields.{field_name}.collected_at")
        if "value" not in field_data:
            errors.append(f"missing:fields.{field_name}.value")

    return errors


def validate_registry(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        raise ValueError("Input must be an object containing a 'matches' array")

    matches = payload["matches"]
    seen: set[str] = set()
    duplicate_ids: list[str] = []
    invalid: list[dict[str, Any]] = []
    source_counts: Counter[str] = Counter()

    for index, record in enumerate(matches):
        if not isinstance(record, dict):
            invalid.append({"index": index, "errors": ["invalid:record_type"]})
            continue
        fixture_id = str(record.get("fixture_id", "")).strip()
        if fixture_id:
            if fixture_id in seen:
                duplicate_ids.append(fixture_id)
            seen.add(fixture_id)
        for field_data in record.get("fields", {}).values() if isinstance(record.get("fields"), dict) else []:
            if isinstance(field_data, dict) and field_data.get("source"):
                source_counts[str(field_data["source"])] += 1
        errors = validate_record(record)
        if errors:
            invalid.append({"index": index, "fixture_id": fixture_id or None, "errors": errors})

    return {
        "registry_version": payload.get("registry_version", "1.0"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_matches": len(matches),
        "unique_fixture_ids": len(seen),
        "duplicate_fixture_ids": sorted(set(duplicate_ids)),
        "invalid_records": invalid,
        "valid_records": len(matches) - len(invalid),
        "source_field_counts": dict(sorted(source_counts.items())),
        "validation_passed": not invalid and not duplicate_ids and bool(matches),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a normalized Lambda match registry")
    parser.add_argument("--input", required=True, help="Path to normalized registry JSON")
    parser.add_argument("--output", help="Optional path for validation report JSON")
    args = parser.parse_args()

    source = Path(args.input)
    payload = json.loads(source.read_text(encoding="utf-8"))
    report = validate_registry(payload)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"

    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["validation_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
