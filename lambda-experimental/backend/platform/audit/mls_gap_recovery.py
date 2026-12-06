"""Read-only external recovery test for MLS 2026 fixtures missing match_stats.

Reads fixtures_history/match_stats with cartelinho_reader only.
Writes immutable run artifacts under data/mls-usa/external-recovery/.
Never writes to PostgreSQL.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import psycopg2

ROOT = Path(__file__).resolve().parents[3]
OUT_ROOT = ROOT / "data" / "mls-usa" / "external-recovery"
ASA = "https://app.americansocceranalysis.com/api/v1"
MLS = "https://stats-api.mlssoccer.com"
MLS_SEASON_ID = "MLS-SEA-0001KA"
MLS_COMPETITIONS = ("MLS-COM-000001", "MLS-COM-000002")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def json_request(url: str) -> tuple[Any, dict[str, Any]]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Lambda-Experimental-MLS-gap-recovery/1.0",
                 "Accept": "application/json"},
    )
    started = utc_now().isoformat()
    try:
        with urllib.request.urlopen(req, timeout=35) as response:
            raw = response.read()
            payload = json.loads(raw.decode("utf-8"))
            return payload, {
                "url": url, "http_status": response.status,
                "collected_at": utc_now().isoformat(),
                "request_started_at": started, "bytes": len(raw), "error": None,
            }
    except Exception as exc:
        return None, {
            "url": url, "http_status": None,
            "collected_at": utc_now().isoformat(),
            "request_started_at": started, "bytes": 0,
            "error": f"{type(exc).__name__}: {exc}",
        }


def rows_from(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("data", "results", "games", "matches", "items", "content"):
            value = payload.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]
        # Some APIs return a keyed object; don't mistake metadata for rows.
        for value in payload.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
    return []


def pick(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def norm_team(value: Any) -> str:
    text = str(value or "").lower()
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    words = [w for w in text.split() if w not in {
        "fc", "cf", "sc", "club", "de", "the", "united"
    }]
    normalized = " ".join(words)
    # Official MLS long form versus common provider abbreviation.
    aliases = {
        "los angeles football": "los angeles",
    }
    return aliases.get(normalized, normalized)


def parse_date(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None


def team_similarity(a: Any, b: Any) -> float:
    return SequenceMatcher(None, norm_team(a), norm_team(b)).ratio()


def match_candidate(target: dict[str, Any], candidates: list[dict[str, Any]],
                    source: str) -> dict[str, Any] | None:
    target_date = parse_date(target["match_date"])
    target_home = pick(target, "home_team", "home_team_name")
    target_away = pick(target, "away_team", "away_team_name")
    if not target_home or not target_away:
        raise ValueError(f"Target match is missing team names: {target}")
    scored = []
    for row in candidates:
        home = pick(row, "home_team_name", "home_team", "home_name", "home_club_name")
        away = pick(row, "away_team_name", "away_team", "away_name", "away_club_name")
        date = parse_date(pick(row, "date_time_utc", "kickoff_time", "match_date",
                               "planned_kickoff_time", "date"))
        if not home or not away or not date or not target_date:
            continue
        day_gap = abs((date.date() - target_date.date()).days)
        if day_gap > 1:
            continue
        direct = (team_similarity(target_home, home) +
                  team_similarity(target_away, away)) / 2
        reverse = (team_similarity(target_home, away) +
                   team_similarity(target_away, home)) / 2
        orientation = "home_away" if direct >= reverse else "reversed"
        score = max(direct, reverse)
        scored.append((score - day_gap * 0.04, score, day_gap, orientation, row))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return None
    best = scored[0]
    second = scored[1][0] if len(scored) > 1 else -1
    confidence = best[1]
    if confidence < 0.88 or best[0] - second < 0.025:
        return {
            "source": source, "status": "ambiguous",
            "candidate_score": round(confidence, 4),
            "candidate_gap": round(best[0] - second, 4),
            "candidates": [
                {"score": round(x[1], 4), "day_gap": x[2],
                 "home": pick(x[4], "home_team_name", "home_team", "home_name"),
                 "away": pick(x[4], "away_team_name", "away_team", "away_name"),
                 "source_id": pick(x[4], "game_id", "match_id")}
                for x in scored[:3]
            ],
        }
    return {
        "source": source, "status": "matched",
        "match_confidence": round(confidence, 4),
        "day_gap": best[2], "orientation": best[3],
        "source_id": pick(best[4], "game_id", "match_id", "id"),
        "record": best[4],
    }


def asa_team_identity(name: Any, teams: list[dict[str, Any]]) -> dict[str, Any] | None:
    # Explicit, reviewable aliases only; avoid fuzzy collisions such as LA Galaxy vs LAFC.
    aliases = {
        "dc united": "D.C. United",
        "los angeles galaxy": "LA Galaxy",
    }
    lookup_name = aliases.get(str(name or "").strip().lower(), name)
    scored = []
    for team in teams:
        team_id = pick(team, "team_id", "id")
        names = [pick(team, "team_name"), pick(team, "team_short_name"),
                 pick(team, "team_abbreviation")]
        score = max((team_similarity(lookup_name, value) for value in names if value), default=0.0)
        if team_id is not None:
            scored.append((score, team))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return None
    best = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if best[0] < 0.84 or best[0] - second < 0.035:
        return {
            "status": "ambiguous",
            "requested_name": name,
            "best_score": round(best[0], 4),
            "candidate_gap": round(best[0] - second, 4),
            "candidates": [
                {"team_id": pick(x[1], "team_id", "id"),
                 "team_name": pick(x[1], "team_name"),
                 "team_short_name": pick(x[1], "team_short_name"),
                 "score": round(x[0], 4)}
                for x in scored[:3]
            ],
        }
    return {
        "status": "matched",
        "team_id": str(pick(best[1], "team_id", "id")),
        "team_name": pick(best[1], "team_name"),
        "confidence": round(best[0], 4),
    }


def match_asa_candidate(target: dict[str, Any], games: list[dict[str, Any]],
                        teams: list[dict[str, Any]]) -> dict[str, Any] | None:
    home = asa_team_identity(target.get("home_team_name"), teams)
    away = asa_team_identity(target.get("away_team_name"), teams)
    if not home or home.get("status") != "matched" or not away or away.get("status") != "matched":
        return {
            "source": "ASA games",
            "status": "team_identity_unresolved",
            "home_team": home,
            "away_team": away,
        }
    target_date = parse_date(target.get("match_date"))
    candidates = []
    for game in games:
        game_home = str(pick(game, "home_team_id") or "")
        game_away = str(pick(game, "away_team_id") or "")
        if game_home == home["team_id"] and game_away == away["team_id"]:
            orientation = "home_away"
        elif game_home == away["team_id"] and game_away == home["team_id"]:
            orientation = "reversed"
        else:
            continue
        game_date = parse_date(pick(game, "date_time_utc", "date"))
        if not target_date or not game_date:
            continue
        day_gap = abs((game_date.date() - target_date.date()).days)
        if day_gap > 1:
            continue
        asa_home_score = pick(game, "home_score")
        asa_away_score = pick(game, "away_score")
        score_match = (
            asa_home_score is not None and asa_away_score is not None and
            (int(asa_home_score) == int(target["home_goals"]) and
             int(asa_away_score) == int(target["away_goals"]))
        ) if orientation == "home_away" else (
            asa_home_score is not None and asa_away_score is not None and
            (int(asa_home_score) == int(target["away_goals"]) and
             int(asa_away_score) == int(target["home_goals"]))
        )
        candidates.append({
            "game": game, "orientation": orientation, "day_gap": day_gap,
            "score_match": score_match,
            "team_confidence": min(home["confidence"], away["confidence"]),
            "date_time_utc": pick(game, "date_time_utc"),
        })
    if not candidates:
        return {
            "source": "ASA games",
            "status": "no_game_for_resolved_team_ids",
            "home_team": home, "away_team": away,
        }
    candidates.sort(key=lambda x: (not x["score_match"], x["day_gap"]))
    best = candidates[0]
    if len(candidates) > 1 and (
        candidates[1]["score_match"] == best["score_match"] and
        candidates[1]["day_gap"] == best["day_gap"]
    ):
        return {
            "source": "ASA games", "status": "ambiguous",
            "home_team": home, "away_team": away,
            "candidates": [
                {"game_id": pick(x["game"], "game_id"),
                 "date_time_utc": x["date_time_utc"],
                 "score_match": x["score_match"], "day_gap": x["day_gap"]}
                for x in candidates[:3]
            ],
        }
    return {
        "source": "ASA games", "status": "matched",
        "match_confidence": best["team_confidence"],
        "day_gap": best["day_gap"],
        "orientation": best["orientation"],
        "score_match": best["score_match"],
        "source_id": pick(best["game"], "game_id"),
        "record": best["game"],
        "team_identity": {"home": home, "away": away},
    }


def read_targets() -> list[dict[str, Any]]:
    host = os.environ.get("PGHOST")
    passfile = Path(os.environ.get("PGPASSFILE", "/opt/lambda-experimental/.pgpass"))
    if not host or not passfile.is_file():
        raise RuntimeError("PGHOST or protected PGPASSFILE is missing")
    conn = psycopg2.connect(
        host=host, port=int(os.environ.get("PGPORT", "5432")),
        dbname="elefant", user="cartelinho_reader",
        passfile=str(passfile), connect_timeout=8,
        application_name="lambda-mls-external-gap-recovery",
        options="-c default_transaction_read_only=on",
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SHOW transaction_read_only")
            if cur.fetchone()[0] != "on":
                raise RuntimeError("Read-only transaction could not be verified")
            cur.execute("""
                SELECT h.fixture_id, h.match_date, h.home_team_name, h.away_team_name,
                       h.home_goals, h.away_goals, h.status_short, h.season
                FROM public.fixtures_history h
                LEFT JOIN public.match_stats ms ON ms.fixture_id = h.fixture_id
                WHERE h.league_id = 253 AND h.season = 2026
                  AND h.status_short = 'FT'
                  AND h.home_goals IS NOT NULL AND h.away_goals IS NOT NULL
                GROUP BY h.fixture_id, h.match_date, h.home_team_name, h.away_team_name,
                         h.home_goals, h.away_goals, h.status_short, h.season
                HAVING COUNT(ms.fixture_id) = 0
                ORDER BY h.match_date, h.fixture_id
            """)
            names = [d[0] for d in cur.description]
            return [dict(zip(names, row)) for row in cur.fetchall()]
    finally:
        conn.rollback()
        conn.close()


def collect_complete_date_window(fetch_range, start_date: str, end_date: str,
                                  per_page: int = 100, max_depth: int = 12
                                  ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect a date window using documented date filters, splitting full pages.

    The MLS endpoint documents per_page but not a page-number parameter. A full
    page is therefore treated as potentially truncated and split by date until
    every leaf range returns fewer than per_page rows.
    """
    from datetime import date

    all_rows: list[dict[str, Any]] = []
    metadata: list[dict[str, Any]] = []

    def collect(left: date, right: date, depth: int) -> None:
        payload, meta = fetch_range(left.isoformat(), right.isoformat())
        metadata.append({
            **meta,
            "date_start": left.isoformat(),
            "date_end": right.isoformat(),
        })
        status = meta.get("http_status")
        if status is None or not 200 <= int(status) < 300 or meta.get("error"):
            raise RuntimeError(
                f"MLS official date-window request failed ({left}..{right}): {meta}"
            )
        rows = rows_from(payload)
        if len(rows) >= per_page:
            if depth >= max_depth or left >= right:
                raise RuntimeError(
                    f"MLS official result may be truncated for one date/range "
                    f"({left}..{right}); refusing partial archive"
                )
            midpoint = left + (right - left) // 2
            collect(left, midpoint, depth + 1)
            collect(midpoint + timedelta(days=1), right, depth + 1)
            return
        all_rows.extend(rows)

    from datetime import date as _date
    collect(_date.fromisoformat(start_date), _date.fromisoformat(end_date), 0)

    unique: dict[str, dict[str, Any]] = {}
    for row in all_rows:
        match_id = pick(row, "match_id", "id")
        if match_id is None:
            raise RuntimeError("MLS official record has no match_id; refusing incomplete deduplication")
        unique[str(match_id)] = row
    return list(unique.values()), metadata

def query_url(base: str, params: dict[str, str]) -> str:
    return base + "?" + urllib.parse.urlencode(params)


def main() -> int:
    run_id = utc_now().strftime("%Y%m%dT%H%M%SZ")
    run_dir = OUT_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=False)

    targets = read_targets()
    postgres_targets_meta = {
        "source": "public.fixtures_history LEFT JOIN public.match_stats",
        "database": "elefant",
        "access": "SELECT only",
        "transaction_read_only_verified": True,
        "collected_at": utc_now().isoformat(),
    }
    if not targets:
        raise RuntimeError("No missing MLS 2026 matches found; refusing empty run")

    # ASA endpoints support season_name=2026 and expose game-level xG separately.
    asa_games_url = query_url(f"{ASA}/mls/games", {"season_name": "2026"})
    asa_xg_url = query_url(f"{ASA}/mls/games/xgoals", {"season_name": "2026"})
    asa_games, asa_games_meta = json_request(asa_games_url)
    asa_xg, asa_xg_meta = json_request(asa_xg_url)
    asa_teams_url = f"{ASA}/mls/teams"
    asa_teams, asa_teams_meta = json_request(asa_teams_url)

    # MLS official match listing is split by competition to include playoffs.
    dates = [parse_date(x["match_date"]) for x in targets if x.get("match_date")]
    start_date = min(dates).date().isoformat()
    end_date = max(dates).date().isoformat()
    official_rows: list[dict[str, Any]] = []
    official_meta: list[dict[str, Any]] = []
    for competition in MLS_COMPETITIONS:
        def fetch_official_range(left: str, right: str,
                                 competition_id: str = competition):
            url = query_url(
                f"{MLS}/matches/seasons/{MLS_SEASON_ID}",
                {"match_date[gte]": left, "match_date[lte]": right,
                 "competition_id": competition_id, "per_page": "100",
                 "sort": "planned_kickoff_time:asc"},
            )
            return json_request(url)

        competition_rows, competition_windows = collect_complete_date_window(
            fetch_official_range, start_date, end_date, per_page=100
        )
        official_meta.append({
            "competition_id": competition,
            "date_windows": competition_windows,
            "rows": len(competition_rows),
        })
        official_rows.extend(competition_rows)

    asa_game_rows = rows_from(asa_games)
    asa_xg_rows = rows_from(asa_xg)
    asa_team_rows = rows_from(asa_teams)
    xg_by_id = {
        str(pick(x, "game_id", "id")): x for x in asa_xg_rows
        if pick(x, "game_id", "id") is not None
    }

    results = []
    for target in targets:
        asa_match = match_asa_candidate(target, asa_game_rows, asa_team_rows)
        asa_xg_match = None
        if asa_match and asa_match.get("status") == "matched":
            game_id = str(asa_match.get("source_id"))
            xg = xg_by_id.get(game_id)
            if xg:
                asa_xg_match = {"status": "matched_by_game_id", "record": xg}
            else:
                asa_xg_match = {"status": "not_found_for_matched_game_id"}
        official_match = match_candidate(target, official_rows, "MLS official matches")
        official_detail = None
        if official_match and official_match.get("status") == "matched":
            match_id = official_match.get("source_id")
            if match_id:
                detail_url = f"{MLS}/matches/{urllib.parse.quote(str(match_id), safe='')}"
                detail, detail_meta = json_request(detail_url)
                official_detail = {"metadata": detail_meta, "record": detail}
                time.sleep(0.2)
        results.append({
            "postgres": target,
            "asa": asa_match,
            "asa_xgoals": asa_xg_match,
            "mls_official": official_match,
            "mls_official_detail": official_detail,
        })

    raw = {
        "run_id": run_id,
        "generated_at": utc_now().isoformat(),
        "scope": {"league_id": 253, "season": 2026, "target_matches": len(targets),
                  "date_start": start_date, "date_end": end_date},
        "sources": {
            "postgres_targets": {"metadata": postgres_targets_meta},
            "asa_games": {"metadata": asa_games_meta, "payload": asa_games},
            "asa_game_xgoals": {"metadata": asa_xg_meta, "payload": asa_xg},
            "asa_teams": {"metadata": asa_teams_meta, "payload": asa_teams},
            "mls_official_match_lists": {"metadata": official_meta,
                                         "records": official_rows},
        },
        "matches": results,
    }
    raw_path = run_dir / "raw_and_matches.json"
    raw_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2, default=str) + "\n",
                        encoding="utf-8")

    summary = {
        "run_id": run_id, "generated_at": raw["generated_at"],
        "scope": raw["scope"],
        "source_status": {
            "asa_games_http": asa_games_meta["http_status"],
            "asa_xgoals_http": asa_xg_meta["http_status"],
            "asa_teams_http": asa_teams_meta["http_status"],
            "asa_teams_rows": len(asa_team_rows),
            "mls_official_http": [x["http_status"] for x in official_meta],
            "asa_games_rows": len(asa_game_rows),
            "asa_xgoals_rows": len(asa_xg_rows),
            "mls_official_rows": len(official_rows),
        },
        "counts": {
            "asa_matched": sum(1 for x in results if x["asa"] and x["asa"].get("status") == "matched"),
            "asa_ambiguous": sum(1 for x in results if x["asa"] and x["asa"].get("status") in ("ambiguous", "team_identity_unresolved")),
            "asa_team_identity_matched": sum(1 for x in results if x["asa"] and x["asa"].get("status") == "matched"),
            "asa_score_match": sum(1 for x in results if x["asa"] and x["asa"].get("status") == "matched" and x["asa"].get("score_match")),
            "asa_xg_found": sum(1 for x in results if x["asa_xgoals"] and x["asa_xgoals"].get("status") == "matched_by_game_id"),
            "mls_official_matched": sum(1 for x in results if x["mls_official"] and x["mls_official"].get("status") == "matched"),
            "mls_official_detail_ok": sum(1 for x in results if x["mls_official_detail"] and x["mls_official_detail"].get("record") is not None),
        },
        "artifact": str(raw_path),
        "database": {"access": "SELECT only", "transaction_read_only_verified": True,
                     "writes": False},
        "note": "External values are archived for validation only; nothing is imported into PostgreSQL.",
    }
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
