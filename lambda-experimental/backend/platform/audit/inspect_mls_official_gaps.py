"""Offline diagnostics for MLS official-match coverage gaps.

Reads an archived raw_and_matches.json only. Makes no network or database calls.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from backend.platform.audit.mls_gap_recovery import (
    norm_team, parse_date, pick, team_similarity,
)


def best_candidates(target: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    target_date = parse_date(target.get("match_date"))
    target_home = pick(target, "home_team", "home_team_name")
    target_away = pick(target, "away_team", "away_team_name")
    scored = []
    for row in rows:
        home = pick(row, "home_team_name", "home_team", "home_name", "home_club_name")
        away = pick(row, "away_team_name", "away_team", "away_name", "away_club_name")
        date = parse_date(pick(row, "date_time_utc", "kickoff_time", "match_date",
                               "planned_kickoff_time", "date"))
        if not home or not away or not date or not target_date:
            continue
        day_gap = abs((date.date() - target_date.date()).days)
        direct = (team_similarity(target_home, home) +
                  team_similarity(target_away, away)) / 2
        reverse = (team_similarity(target_home, away) +
                   team_similarity(target_away, home)) / 2
        orientation = "home_away" if direct >= reverse else "reversed"
        similarity = max(direct, reverse)
        scored.append({
            "adjusted_score": round(similarity - day_gap * 0.04, 4),
            "team_similarity": round(similarity, 4),
            "day_gap": day_gap,
            "orientation": orientation,
            "official_match_id": pick(row, "match_id", "id"),
            "official_competition_id": row.get("competition_id"),
            "official_competition": row.get("competition_name"),
            "official_status": row.get("match_status"),
            "official_kickoff": pick(row, "planned_kickoff_time", "date_time_utc",
                                     "kickoff_time", "match_date", "date"),
            "official_home": home,
            "official_away": away,
        })
    return sorted(scored, key=lambda x: x["adjusted_score"], reverse=True)[:5]


def inspect(payload: dict[str, Any]) -> dict[str, Any]:
    matches = payload.get("matches")
    sources = payload.get("sources") or {}
    official = sources.get("mls_official_match_lists") or {}
    rows = official.get("records") or []
    metadata = official.get("metadata") or []
    statuses = Counter(
        ((item.get("mls_official") or {}).get("status") or "missing")
        for item in matches or []
    )
    unmatched = []
    for item in matches or []:
        link = item.get("mls_official") or {}
        if link.get("status") == "matched":
            continue
        target = item.get("postgres") or {}
        unmatched.append({
            "fixture_id": target.get("fixture_id"),
            "kickoff_utc": target.get("match_date"),
            "home_team": target.get("home_team_name"),
            "away_team": target.get("away_team_name"),
            "current_link_status": link.get("status", "missing"),
            "current_candidates": link.get("candidates", []),
            "top_official_candidates": best_candidates(target, rows),
        })
    competition_counts = Counter(str(row.get("competition_id")) for row in rows)
    ids = [str(pick(row, "match_id", "id")) for row in rows
           if pick(row, "match_id", "id") is not None]
    return {
        "run_id": payload.get("run_id"),
        "target_matches": len(matches or []),
        "official_rows": len(rows),
        "official_competition_counts": dict(sorted(competition_counts.items())),
        "official_date_windows": metadata,
        "official_duplicate_match_ids": len(ids) - len(set(ids)),
        "current_link_status_counts": dict(sorted(statuses.items())),
        "unmatched_target_diagnostics": unmatched,
        "note": "Candidate scores are diagnostics only; no links are promoted automatically.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(inspect(payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
