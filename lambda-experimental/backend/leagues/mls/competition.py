"""MLS competition classification: ASA is authoritative for historical fixtures."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any


def classify_competition_round(value: Any) -> str:
    """Classify a scheduled fixture from its explicit round, without date heuristics."""
    if value is None or not str(value).strip():
        return "unknown"
    text = unicodedata.normalize("NFKC", str(value)).strip().casefold()
    text = re.sub(r"\s+", " ", text)
    if re.search(r"play[\s-]*offs?|post[\s-]*season", text):
        return "playoff"
    if re.fullmatch(r"(?:mls\s+)?regular\s+season(?:\s*[-–]\s*\d+)?", text):
        return "regular_season"
    if "cup" in text or "champions league" in text:
        return "cup"
    return "unknown"


def _norm_team(value: Any) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().casefold()
        if char.isalnum()
    )


def _utc_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        if isinstance(value, datetime):
            parsed = value
        else:
            parsed = datetime.fromisoformat(
                str(value).replace(" UTC", "+00:00").replace("Z", "+00:00")
            )
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def classify_asa_historical_fixtures(
    games: list[dict[str, Any]],
    team_names: dict[str, str],
    fixtures: list[tuple],
    matched_games: list[dict[str, Any]],
    asa_to_postgres_team: dict[str, str],
    tolerance_pct: float = 2.0,
) -> tuple[dict[str, Any], list[tuple[int, str]]]:
    """Classify every historical fixture using ASA knockout_game and the specified fallback.

    A matched ASA game is authoritative even when a playoff is played before
    the final regular-season date. Unmatched fixtures are provisionally regular
    only when their kickoff is no later than the final ASA regular-season game
    and both teams participated in at least one ASA regular-season game.
    """
    games_by_id: dict[str, dict[str, Any]] = {}
    regular_games: list[dict[str, Any]] = []
    playoff_games: list[dict[str, Any]] = []
    regular_team_ids: set[str] = set()
    regular_dates: list[datetime] = []
    for game in games:
        game_id = game.get("game_id") or game.get("id")
        if game_id is None:
            raise ValueError("ASA games payload contains a record without game_id")
        knockout = game.get("knockout_game")
        if not isinstance(knockout, bool):
            raise ValueError(f"ASA game {game_id} has no boolean knockout_game value")
        games_by_id[str(game_id)] = game
        if knockout:
            playoff_games.append(game)
        else:
            regular_games.append(game)
            for key in ("home_team_id", "away_team_id"):
                if game.get(key) is not None:
                    regular_team_ids.add(str(game[key]))
            kickoff = _utc_datetime(game.get("date_time_utc"))
            if kickoff is None:
                raise ValueError(f"ASA regular-season game {game_id} has no valid date_time_utc")
            regular_dates.append(kickoff)
    if not regular_games or not regular_dates:
        raise ValueError("ASA returned no classifiable regular-season games for this season")
    last_regular_kickoff = max(regular_dates)

    postgres_to_asa_ids: dict[str, set[str]] = {}
    for asa_id, asa_name in team_names.items():
        canonical_name = asa_to_postgres_team.get(asa_name)
        if canonical_name:
            postgres_to_asa_ids.setdefault(_norm_team(canonical_name), set()).add(str(asa_id))

    fixture_games: dict[int, list[dict[str, Any]]] = {}
    for match in matched_games:
        game = games_by_id.get(str(match.get("asa_game_id")))
        if game is None:
            continue
        fixture_games.setdefault(int(match["fixture_id"]), []).append(game)

    updates: list[tuple[int, str]] = []
    regular = playoff = excluded = unmatched_fixtures = matched_fixtures = 0
    fallback_regular = 0
    for fixture in fixtures:
        fixture_id = int(fixture[0])
        candidates = fixture_games.get(fixture_id, [])
        game = candidates[0] if len(candidates) == 1 else None
        if game is not None:
            phase = "playoff" if game["knockout_game"] else "regular_season"
            matched_fixtures += 1
        else:
            unmatched_fixtures += 1
            kickoff = _utc_datetime(fixture[1])
            home_ids = postgres_to_asa_ids.get(_norm_team(fixture[2]), set())
            away_ids = postgres_to_asa_ids.get(_norm_team(fixture[3]), set())
            home_is_regular = len(home_ids) == 1 and next(iter(home_ids)) in regular_team_ids
            away_is_regular = len(away_ids) == 1 and next(iter(away_ids)) in regular_team_ids
            if kickoff is not None and kickoff <= last_regular_kickoff and home_is_regular and away_is_regular:
                phase = "regular_season"
                fallback_regular += 1
            else:
                phase = "unknown"
                excluded += 1
        if phase == "regular_season":
            regular += 1
        elif phase == "playoff":
            playoff += 1
        updates.append((fixture_id, phase))

    asa_regular = len(regular_games)
    asa_playoff = len(playoff_games)
    delta_pct = abs(regular - asa_regular) / asa_regular * 100.0 if asa_regular else None
    control_ok = delta_pct is not None and delta_pct <= tolerance_pct
    report = {
        "asa_regular": asa_regular,
        "asa_playoff": asa_playoff,
        "asa_games": len(games),
        "regular": regular,
        "playoff": playoff,
        "excluded": excluded,
        "unmatched": unmatched_fixtures,
        "unmatched_asa_games": max(len(games) - len(matched_games), 0),
        "matched_fixtures": matched_fixtures,
        "fallback_regular": fallback_regular,
        "regular_count_delta_pct": round(delta_pct, 4) if delta_pct is not None else None,
        "control_tolerance_pct": tolerance_pct,
        "control_ok": control_ok,
        "last_asa_regular_kickoff_utc": last_regular_kickoff.isoformat(),
    }
    return report, updates
