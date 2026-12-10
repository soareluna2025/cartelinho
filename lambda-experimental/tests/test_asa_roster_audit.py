from backend.leagues.mls import asa_source, roster_audit


def test_audit_maps_player_profiles_and_latest_observed_manager():
    report = roster_audit.build_asa_roster_audit(
        2026,
        teams=[{"team_id": "t1", "team_name": "Club One"}],
        players=[{
            "player_id": "p1",
            "player_name": "Player One",
            "nationality": "Canada",
            "primary_broad_position": "Defender",
            "primary_general_position": "CB",
        }],
        participation=[
            {"team_id": "t1", "player_id": "p1", "general_position": "CB", "minutes_played": 900}
        ],
        managers=[{"manager_id": "m1", "manager_name": "Coach One", "nationality": "USA"}],
        games=[
            {
                "date_time_utc": "2026-03-01T00:00:00Z",
                "home_team_id": "t1",
                "home_manager_id": "m-old",
            },
            {
                "date_time_utc": "2026-10-01T00:00:00Z",
                "away_team_id": "t1",
                "away_manager_id": "m1",
            },
        ],
        include_players=True,
    )

    club = report["teams"][0]
    assert club["players_with_season_statistics"] == 1
    assert club["player_profiles_matched"] == 1
    assert club["players"][0]["player_name"] == "Player One"
    assert club["last_manager_observed"]["manager_name"] == "Coach One"
    assert club["last_manager_observed"]["current_manager_confirmed"] is False
    assert report["coverage_interpretation"]["player_list_is_full_current_roster"] is False


def test_audit_does_not_invent_missing_injuries_or_suspensions():
    report = roster_audit.build_asa_roster_audit(
        2026,
        teams=[{"team_id": "t1", "team_name": "Club One"}],
        players=[],
        participation=[],
        managers=[],
        games=[{"home_team_id": "t1", "date_time_utc": "2026-01-01T00:00:00Z"}],
    )
    assert report["teams"][0]["players_with_season_statistics"] == 0
    assert report["coverage_interpretation"]["injuries"].startswith("not_documented")
    assert report["coverage_interpretation"]["suspensions"].startswith("not_documented")
    assert report["coverage_interpretation"]["yellow_card_suspension_risk"].startswith("not_documented")


def test_audit_uses_latest_game_date_for_each_team():
    report = roster_audit.build_asa_roster_audit(
        2026,
        teams=[{"team_id": "t1", "team_name": "Club One"}],
        players=[],
        participation=[],
        managers=[
            {"manager_id": "m1", "manager_name": "Earlier Coach"},
            {"manager_id": "m2", "manager_name": "Later Coach"},
        ],
        games=[
            {"date_time_utc": "2026-02-01T00:00:00Z", "home_team_id": "t1", "home_manager_id": "m1"},
            {"date_time_utc": "2026-11-01T00:00:00Z", "away_team_id": "t1", "away_manager_id": "m2"},
        ],
    )
    assert report["teams"][0]["last_manager_observed"]["manager_name"] == "Later Coach"


def test_active_season_team_count_ignores_historical_directory_entries():
    teams = [{"team_id": f"t{i}", "team_name": f"Club {i}"} for i in range(31)]
    games = [
        {"home_team_id": f"t{i}", "date_time_utc": "2026-10-01T00:00:00Z"}
        for i in range(30)
    ]
    report = roster_audit.build_asa_roster_audit(
        2026, teams, [], [], [], games
    )
    assert report["asa_team_directory_rows_returned"] == 31
    assert report["season_teams_identified_from_games_or_player_statistics"] == 30
    assert report["all_30_teams_present_in_asa"] is True


def test_asa_response_parser_prefers_summary_over_other_nested_lists():
    payload = {
        "summary": [{"player_id": "p1", "team_id": "t1"}],
        "players": [{"unrelated": True}],
    }
    rows = asa_source._rows(payload)
    assert rows == [{"player_id": "p1", "team_id": "t1"}]


def test_player_team_season_uses_documented_asa_endpoint_and_parameters(monkeypatch):
    import json
    from urllib.parse import parse_qs, urlparse

    captured = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size):
            return json.dumps({
                "summary": [{
                    "player_id": "p1",
                    "team_id": "t1",
                    "general_position": "CB",
                    "minutes_played": 900,
                }],
                "actions": [],
            }).encode("utf-8")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(asa_source, "urlopen", fake_urlopen)
    result = asa_source.get_player_team_season(2026)

    parsed = urlparse(captured["url"])
    params = parse_qs(parsed.query)
    assert parsed.path.endswith("/mls/players/goals-added")
    assert params == {
        "season_name": ["2026"],
        "split_by_teams": ["true"],
        "split_by_seasons": ["true"],
    }
    assert result["items"][0]["player_id"] == "p1"
    assert result["items"][0]["team_id"] == "t1"


def test_player_profile_maps_documented_biometric_fields():
    report = roster_audit.build_asa_roster_audit(
        2026,
        teams=[{"team_id": "t1", "team_name": "Club One"}],
        players=[{
            "player_id": "p1",
            "player_name": "Player One",
            "height_ft": 6,
            "height_in": 2,
            "weight_lb": 185,
            "nationality": "Canada",
            "primary_broad_position": "Defender",
            "primary_general_position": "CB",
        }],
        participation=[{
            "team_id": "t1",
            "player_id": "p1",
            "general_position": "CB",
            "minutes_played": 900,
        }],
        managers=[],
        games=[{"home_team_id": "t1", "date_time_utc": "2026-03-01T00:00:00Z"}],
        include_players=True,
    )
    player = report["teams"][0]["players"][0]
    assert (player["height_ft"], player["height_in"], player["weight_lb"]) == (6, 2, 185)
    assert player["nationality"] == "Canada"
