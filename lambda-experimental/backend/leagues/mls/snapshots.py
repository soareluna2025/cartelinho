"""Database-backed pre-match Lambda snapshots; only lambda_sync writes them."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from backend.leagues.mls.engine import ACTIVE_CONFIG, calculate_fixture_lambda


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif value:
        normalized = str(value).strip().replace("Z", "+00:00")
        if re.search(r"[+-]\d{2}$", normalized):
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


def _legacy_files(data_dir: str | Path) -> Iterable[Path]:
    base = Path(data_dir)
    root = (base / "scheduled") if base.name == "lambda" else (base / "mls-usa" / "lambda" / "scheduled")
    if root.is_dir():
        yield from sorted(root.glob("*.json"))


def _snapshot_values(payload: dict[str, Any]) -> tuple[Any, ...] | None:
    fixture_id = payload.get("fixture_id")
    kickoff = _parse_datetime(payload.get("match_date"))
    created = _parse_datetime(payload.get("created_at"))
    values = payload.get("lambda")
    if not fixture_id or kickoff is None or created is None or not isinstance(values, dict):
        return None
    if created >= kickoff or payload.get("status", "calculated") != "calculated":
        return None
    try:
        home = float(values["lambda_home"])
        away = float(values["lambda_away"])
        total = float(values.get("lambda_total", home + away))
    except (KeyError, TypeError, ValueError):
        return None
    if min(home, away, total) < 0 or abs((home + away) - total) > 0.00011:
        return None
    return (
        int(fixture_id), kickoff, created, home, away, total,
        str(payload.get("formula_version") or ACTIVE_CONFIG.version),
        json.dumps(values.get("sample") or {}, ensure_ascii=False),
    )


def import_legacy_snapshots(cursor: Any, data_dir: str | Path,
                            now: datetime | None = None) -> dict[str, int]:
    """Import only authentic snapshots created before kickoff; retain created_at."""
    imported = rejected = already_present = 0
    reference = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    for path in _legacy_files(data_dir):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            values = _snapshot_values(payload)
        except (OSError, json.JSONDecodeError):
            rejected += 1
            continue
        if values is None:
            rejected += 1
            continue
        fixture_id, kickoff, created, home, away, total, version, sample = values
        if created >= kickoff or created > reference:
            rejected += 1
            continue
        cursor.execute(
            """
            INSERT INTO usa_mls.lambda_snapshots
                (fixture_id, match_start, calculated_at, lambda_home, lambda_away,
                 lambda_total, formula_version, sample, frozen_at, legacy_import)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,TRUE)
            ON CONFLICT (fixture_id) DO NOTHING
            """,
            (fixture_id, kickoff, created, home, away, total, version, sample, kickoff),
        )
        if cursor.rowcount:
            imported += 1
        else:
            already_present += 1
    return {"imported": imported, "already_present": already_present, "rejected": rejected}


def freeze_due_snapshots(cursor: Any, now: datetime | None = None) -> int:
    """Record the kickoff freeze without changing any stored Lambda value."""
    reference = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cursor.execute(
        """
        UPDATE usa_mls.lambda_snapshots
        SET frozen_at = match_start
        WHERE frozen_at IS NULL AND match_start <= %s
        """,
        (reference,),
    )
    return int(cursor.rowcount)


def persist_database_snapshots(cursor: Any, history_rows: Iterable[dict[str, Any]],
                               fixtures: Iterable[dict[str, Any]],
                               data_dir: str | Path,
                               now: datetime | None = None) -> dict[str, int]:
    """Import legacy JSON and upsert future snapshots through lambda_sync only."""
    reference = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    frozen = freeze_due_snapshots(cursor, reference)
    imported = import_legacy_snapshots(cursor, data_dir, reference)
    history = list(history_rows)
    created = refreshed = skipped = 0
    for fixture in fixtures:
        fixture_id = str(fixture.get("fixture_id") or "")
        kickoff = _parse_datetime(fixture.get("match_date"))
        if not fixture_id or kickoff is None or kickoff <= reference:
            skipped += 1
            continue
        calculated = calculate_fixture_lambda(history, fixture, ACTIVE_CONFIG)
        if calculated is None:
            skipped += 1
            continue
        cursor.execute(
            """
            INSERT INTO usa_mls.lambda_snapshots
                (fixture_id, match_start, calculated_at, lambda_home, lambda_away,
                 lambda_total, formula_version, sample, frozen_at, legacy_import)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,NULL,FALSE)
            ON CONFLICT (fixture_id) DO UPDATE SET
                match_start = EXCLUDED.match_start,
                calculated_at = EXCLUDED.calculated_at,
                lambda_home = EXCLUDED.lambda_home,
                lambda_away = EXCLUDED.lambda_away,
                lambda_total = EXCLUDED.lambda_total,
                formula_version = EXCLUDED.formula_version,
                sample = EXCLUDED.sample
            WHERE (
                usa_mls.lambda_snapshots.frozen_at IS NULL
                AND usa_mls.lambda_snapshots.match_start > clock_timestamp()
            ) OR (
                usa_mls.lambda_snapshots.match_start IS DISTINCT FROM EXCLUDED.match_start
                AND EXCLUDED.match_start > clock_timestamp()
            )
            """,
            (
                int(fixture_id), kickoff, reference,
                calculated["lambda_home"], calculated["lambda_away"],
                calculated["lambda_total"], ACTIVE_CONFIG.version,
                json.dumps(calculated.get("sample") or {}, ensure_ascii=False),
            ),
        )
        if cursor.rowcount:
            created += 1
        else:
            skipped += 1
    return {"created_or_refreshed": created, "frozen_at_kickoff": frozen, "skipped": skipped, **imported}


def read_database_snapshot(cursor: Any, fixture_id: Any, match_start: Any) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT lambda_home, lambda_away, lambda_total, formula_version,
               sample, calculated_at, match_start, frozen_at, legacy_import
        FROM usa_mls.lambda_snapshots
        WHERE fixture_id = %s AND match_start = %s
        """,
        (int(fixture_id), match_start),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return {
        "lambda_home": float(row[0]), "lambda_away": float(row[1]),
        "lambda_total": float(row[2]), "formula_version": row[3],
        "sample": row[4], "calculated_at": row[5], "match_start": row[6],
        "frozen_at": row[7], "legacy_import": bool(row[8]),
    }
