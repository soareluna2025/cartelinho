"""Read-only ASA MLS player/team/manager coverage audit.

This audit deliberately does not claim that season participants are a complete
club roster. It performs HTTP GETs only and never connects to either database.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from backend.leagues.mls import asa_source


EXPECTED_MLS_TEAMS = 30


def _identifier(row: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def _date_key(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def build_asa_roster_audit(
    season: int,
    teams: list[dict[str, Any]],
    players: list[dict[str, Any]],
    participation: list[dict[str, Any]],
    managers: list[dict[str, Any]],
    games: list[dict[str, Any]],
    include_players: bool = False,
) -> dict[str, Any]:
    """Build a transparent coverage report from already retrieved ASA rows."""
    team_by_id: dict[str, dict[str, Any]] = {}
    for row in teams:
        team_id = _identifier(row, "team_id", "id")
        if team_id:
            team_by_id[team_id] = row

    player_by_id = {
        player_id: row
        for row in players
        if (player_id := _identifier(row, "player_id", "id"))
    }
    manager_by_id = {
        manager_id: row
        for row in managers
        if (manager_id := _identifier(row, "manager_id", "id"))
    }

    season_team_ids: set[str] = set()
    for game in games:
        for side in ("home", "away"):
            team_id = _identifier(game, f"{side}_team_id")
            if team_id in team_by_id:
                season_team_ids.add(team_id)

    players_by_team: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in participation:
        team_id = _identifier(row, "team_id")
        player_id = _identifier(row, "player_id")
        if team_id in team_by_id and player_id:
            season_team_ids.add(team_id)
            players_by_team[team_id][player_id] = row

    latest_manager_by_team: dict[str, tuple[str, str]] = {}
    for game in games:
        game_date = _date_key(game.get("date_time_utc") or game.get("date"))
        for side in ("home", "away"):
            team_id = _identifier(game, f"{side}_team_id")
            manager_id = _identifier(game, f"{side}_manager_id")
            if not team_id or team_id not in team_by_id or not manager_id:
                continue
            current = latest_manager_by_team.get(team_id)
            if current is None or game_date > current[0]:
                latest_manager_by_team[team_id] = (game_date, manager_id)

    team_reports = []
    total_participation = 0
    teams_with_participation = 0
    teams_with_manager_observation = 0
    for team_id, team in sorted(
        ((team_id, team_by_id[team_id]) for team_id in season_team_ids),
        key=lambda item: str(item[1].get("team_name") or item[1].get("name") or item[0]).casefold(),
    ):
        team_players = players_by_team.get(team_id, {})
        profile_matches = sum(1 for player_id in team_players if player_id in player_by_id)
        manager_observation = latest_manager_by_team.get(team_id)
        manager_record = manager_by_id.get(manager_observation[1]) if manager_observation else None
        manager_id = manager_observation[1] if manager_observation else None
        if team_players:
            teams_with_participation += 1
        if manager_observation and manager_record:
            teams_with_manager_observation += 1
        total_participation += len(team_players)

        player_rows = []
        for player_id, stats in sorted(team_players.items()):
            profile = player_by_id.get(player_id, {})
            player_rows.append({
                "player_id": player_id,
                "player_name": profile.get("player_name") or stats.get("player_name"),
                "nationality": profile.get("nationality"),
                "birth_date": profile.get("birth_date"),
                "height_ft": profile.get("height_ft"),
                "height_in": profile.get("height_in"),
                "weight_lb": profile.get("weight_lb"),
                "broad_position": profile.get("primary_broad_position"),
                "general_position": stats.get("general_position")
                    or profile.get("primary_general_position"),
                "minutes_played": stats.get("minutes_played"),
                "profile_match": bool(profile),
            })

        team_reports.append({
            "team_id": team_id,
            "team_name": team.get("team_name") or team.get("name"),
            "players_with_season_statistics": len(team_players),
            "player_profiles_matched": profile_matches,
            "player_profiles_missing": len(team_players) - profile_matches,
            "player_sample": player_rows[:5],
            "last_manager_observed": {
                "manager_id": manager_id,
                "manager_name": manager_record.get("manager_name") if manager_record else None,
                "nationality": manager_record.get("nationality") if manager_record else None,
                "last_observed_game_utc": manager_observation[0] if manager_observation else None,
                "current_manager_confirmed": False,
            },
        })
        if include_players:
            team_reports[-1]["players"] = player_rows

    team_count = len(season_team_ids)
    return {
        "source": asa_source.SOURCE_NAME,
        "source_license": asa_source.SOURCE_LICENSE,
        "source_attribution": asa_source.SOURCE_ATTRIBUTION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "season": season,
        "read_only": True,
        "database_connections_opened": False,
        "expected_mls_teams": EXPECTED_MLS_TEAMS,
        "asa_team_directory_rows_returned": len(team_by_id),
        "season_teams_identified_from_2026_games_or_player_statistics": team_count,
        "all_30_teams_present_in_asa": team_count == EXPECTED_MLS_TEAMS,
        "asa_player_profiles_returned": len(player_by_id),
        "asa_player_team_season_rows_returned": len(participation),
        "unique_player_team_participations": total_participation,
        "teams_with_player_participation": teams_with_participation,
        "teams_with_last_manager_observation": teams_with_manager_observation,
        "asa_manager_profiles_returned": len(manager_by_id),
        "coverage_interpretation": {
            "player_list_is_full_current_roster": False,
            "player_list_definition": (
                "Players with season participation/statistics. Players with no qualifying "
                "ASA statistical row may be absent; this is not an official roster."
            ),
            "manager_assignment_is_currently_confirmed": False,
            "manager_assignment_definition": (
                "Manager attached to the latest ASA game found for that club in the "
                "requested season; this may be stale after the club's final match."
            ),
            "injuries": "not_documented_by_the_reviewed_ASA_API_catalogue",
            "suspensions": "not_documented_by_the_reviewed_ASA_API_catalogue",
            "yellow_card_suspension_risk": "not_documented_by_the_reviewed_ASA_API_catalogue",
        },
        "teams": team_reports,
    }


def run_asa_roster_audit(season: int = 2026, include_players: bool = False) -> dict[str, Any]:
    """Fetch ASA reference and season data; no PostgreSQL or filesystem writes."""
    if season < 2013 or season > 2100:
        raise ValueError("ASA MLS season must be between 2013 and 2100")

    teams = asa_source.get_teams()["items"]
    players = asa_source.get_players()["items"]
    participation = asa_source.get_player_team_season(season)["items"]
    managers = asa_source.get_managers()["items"]
    games = asa_source.get_games(season)["items"]

    if not teams:
        raise asa_source.ASASourceError("ASA teams endpoint returned no records")
    if not players:
        raise asa_source.ASASourceError("ASA players endpoint returned no records")
    if not participation:
        raise asa_source.ASASourceError(
            f"ASA players/goals-added returned no team-season rows for {season}"
        )

    return build_asa_roster_audit(
        season, teams, players, participation, managers, games,
        include_players=include_players,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only ASA MLS squad coverage audit")
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--include-players", action="store_true",
                        help="include every ASA player participation row in the JSON report")
    args = parser.parse_args()
    report = run_asa_roster_audit(args.season, include_players=args.include_players)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["all_30_teams_present_in_asa"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
