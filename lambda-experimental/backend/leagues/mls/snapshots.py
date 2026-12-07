"""Pre-match Lambda snapshots, refreshable before kickoff and immutable afterwards."""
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
        normalized = str(value).strip().replace("Z", "+00:00")
        if re.search(r"[+-]\\d{2}$", normalized):
            normalized += ":00"
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _write_atomic(destination: Path, payload: bytes) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".snapshot-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def persist_pre_match_snapshots(
    history_rows: Iterable[dict[str, Any]],
    fixtures: Iterable[dict[str, Any]],
    data_dir: str | Path,
    now: datetime | None = None,
) -> dict[str, int]:
    """Refresh snapshots while fixtures are future; never write after kickoff."""
    root = Path(data_dir) / "scheduled"
    root.mkdir(parents=True, exist_ok=True)
    reference = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    created = refreshed = skipped = 0
    history = list(history_rows)
    for fixture in fixtures:
        fixture_id = str(fixture.get("fixture_id") or "")
        kickoff = _parse_datetime(fixture.get("match_date"))
        if not fixture_id or kickoff is None or kickoff <= reference:
            skipped += 1
            continue
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", fixture_id)
        destination = root / (safe_id + ".json")
        existed = destination.exists()
        calculated = calculate_fixture_lambda(history, fixture, ACTIVE_CONFIG)
        payload = {
            "fixture_id": fixture_id,
            "match_date": kickoff.isoformat(),
            "created_at": reference.isoformat(),
            "snapshot_type": "pre_match",
            "immutable_after_kickoff": True,
            "formula_version": ACTIVE_CONFIG.version,
            "status": "calculated" if calculated else "insufficient_history",
            "lambda": calculated or {
                "lambda_home": "—", "lambda_away": "—", "lambda_total": "—",
                "lambda_home_team": "—", "lambda_away_team": "—",
            },
        }
        encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        _write_atomic(destination, encoded)
        if existed:
            refreshed += 1
        else:
            created += 1
    return {"created": created, "refreshed_before_kickoff": refreshed, "skipped": skipped}


def read_pre_match_snapshot(data_dir: str | Path, fixture_id: Any) -> dict[str, Any] | None:
    """Read the pre-match snapshot for a fixture, if it exists."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(fixture_id or ""))
    if not safe_id:
        return None
    path = Path(data_dir) / "scheduled" / (safe_id + ".json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
