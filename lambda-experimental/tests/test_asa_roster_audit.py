from backend.leagues.mls import roster_audit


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
        games=[],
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
