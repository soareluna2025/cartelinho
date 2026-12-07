"""Immutable pre-kickoff Lambda snapshots, separate from retroactive history."""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from backend.leagues.mls.engine import ACTIVE_CONFIG, calculate_fixture_lambda


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif value:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def persist_pre_match_snapshots(
    history_rows: Iterable[dict[str, Any]],
    fixtures: Iterable[dict[str, Any]],
    data_dir: str | Path,
    now: datetime | None = None,
) -> dict[str, int]:
    """Create each future fixture snapshot once; never overwrite a frozen file."""
    root = Path(data_dir) / "scheduled"
    root.mkdir(parents=True, exist_ok=True)
    reference = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    created = existing = skipped = 0
    history = list(history_rows)
    for fixture in fixtures:
        fixture_id = str(fixture.get("fixture_id") or "")
        kickoff = _parse_datetime(fixture.get("match_date"))
        if not fixture_id or kickoff is None or kickoff <= reference:
            skipped += 1
            continue
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", fixture_id)
        destination = root / (safe_id + ".json")
        if destination.exists():
            existing += 1
            continue
        calculated = calculate_fixture_lambda(history, fixture, ACTIVE_CONFIG)
        payload = {
            "fixture_id": fixture_id,
            "match_date": kickoff.isoformat(),
            "created_at": reference.isoformat(),
            "snapshot_type": "frozen_pre_match",
            "formula_version": ACTIVE_CONFIG.version,
            "status": "calculated" if calculated else "insufficient_history",
            "lambda": calculated or {
                "lambda_home": "—", "lambda_away": "—", "lambda_total": "—",
                "lambda_home_team": "—", "lambda_away_team": "—",
            },
        }
        encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        fd, temporary = tempfile.mkstemp(prefix=".snapshot-", dir=root)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(temporary, destination)
                created += 1
            except FileExistsError:
                existing += 1
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
    return {"created": created, "existing_immutable": existing, "skipped": skipped}


def read_pre_match_snapshot(data_dir: str | Path, fixture_id: Any) -> dict[str, Any] | None:
    """Read the immutable scheduled snapshot for a fixture, if it exists."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(fixture_id or ""))
    if not safe_id:
        return None
    path = Path(data_dir) / "scheduled" / (safe_id + ".json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
