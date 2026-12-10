from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from backend.platform.api.app import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["data"]["service"] == "lambda"


def test_leagues_returns_only_mls():
    response = client.get("/api/v1/leagues")
    assert response.status_code == 200
    assert response.json()["data"] == [
        {"id": "mls", "name": "Major League Soccer", "country": "USA"}
    ]


def test_overview_has_total_and_single_unified_mls_section(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        (2025,),
        (533, 1.8405, 1.3921),
    ]
    cursor.description = [
        ("fixture_id",), ("match_date",), ("home_team_id",), ("away_team_id",),
        ("lambda_home",), ("lambda_away",), ("lambda_total",),
    ]
    future_rows = [
        (str(800000 + i), "2026-12-10 20:00:00+00", str(100 + i), str(200 + i),
         None, None, None)
        for i in range(20)
    ]
    cursor.fetchall.side_effect = [future_rows, [], []]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    monkeypatch.setattr(screens, "_calendar_data", lambda cursor: {
        "selected_phase": {
            "season_key": "2026",
            "phase_name": "Regular Season",
            "rules": {"standings_mode": "conference"},
        },
        "selection_status": "active",
    })
    monkeypatch.setattr(screens, "_available_group_names", lambda cursor, season: [
        "Western Conference", "Eastern Conference"
    ])
    response = client.get("/api/v1/mls/overview")
    payload = response.json()
    assert payload["data"]["lambda_total"] == "3,23"
    assert payload["data"]["historical_goals_12m"]["matches"] == 533
    assert payload["data"]["historical_goals_12m"]["home_goals_per_match"] == 1.8405
    assert payload["data"]["historical_goals_12m"]["away_goals_per_match"] == 1.3921
    assert payload["data"]["historical_goals_12m"]["total_goals_per_match"] == 3.2326
    assert payload["data"]["forecast_lambda_30d"]["status"] == "no_pre_match_lambda"
    assert payload["data"]["forecast_lambda_30d"]["future_fixtures"] == 20
    assert payload["data"]["forecast_lambda_30d"]["matches_with_lambda"] == 0
    assert payload["data"]["forecast_lambda_30d"]["lambda_total"] is None
    assert [item["id"] for item in payload["data"]["sections"]] == ["all"]
    assert payload["data"]["season"] == 2025
    assert "Cup" not in response.text


def test_overview_database_failure_returns_typed_empty_metric_objects(monkeypatch):
    from backend.leagues.mls import screens

    monkeypatch.setattr(
        screens, "connect_read_only",
        lambda: (_ for _ in ()).throw(RuntimeError("database unavailable")),
    )
    payload = client.get("/api/v1/mls/overview").json()

    assert payload["database"] == "unavailable"
    assert payload["data"]["historical_goals_12m"]["total_goals_per_match"] is None
    assert payload["data"]["forecast_lambda_30d"]["lambda_total"] is None
    assert payload["data"]["forecast_lambda_30d"]["formula_version"] == screens.ACTIVE_CONFIG.version


def test_overview_keeps_single_mls_section_when_optional_metadata_fails(monkeypatch):
    from backend.leagues.mls import screens

    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        (2026,),
        (533, 1.8405, 1.3921),
        (20, 0, None, None, None, None, None),
    ]
    cursor.fetchall.side_effect = RuntimeError("optional telemetry table unavailable")

    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    monkeypatch.setattr(
        screens, "_calendar_data",
        lambda cursor: (_ for _ in ()).throw(RuntimeError("calendar unavailable")),
    )
    monkeypatch.setattr(
        screens, "_available_group_names",
        lambda cursor, season: ["Western Conference", "Eastern Conference"],
    )

    payload = client.get("/api/v1/mls/overview").json()

    assert payload["database"] == "connected_read_only"
    assert payload["data"]["season"] == 2026
    assert [item["id"] for item in payload["data"]["sections"]] == ["all"]
    assert payload["data"]["last_sync_status"] == "never_run"
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_standings_uses_latest_season_rank_and_team_logo(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (2025,)
    cursor.description = [("team_id",), ("team_name",), ("rank",)]
    cursor.fetchall.side_effect = [
        [(101, "West Test FC", 1)],
        [(101, "https://cdn.example/101.png")],
        [],
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    response = client.get("/api/v1/mls/standings/west")
    assert response.status_code == 200
    team = response.json()["data"][0]
    assert team == {
        "id": 101, "name": "West Test FC", "position": 1,
        "team_logo": "https://cdn.example/101.png", "lambda": "—",
    }
    sql_calls = [call.args[0] for call in cursor.execute.call_args_list]
    assert "MAX(season)" in sql_calls[0]
    assert "FROM usa_mls.standings" in sql_calls[1]
    assert "ORDER BY rank ASC" in sql_calls[1]
    assert "season = %s" in sql_calls[1]
    assert cursor.execute.call_args_list[1].args[1] == (253, 2025, "Western Conference")
    assert "FROM usa_mls.teams" in sql_calls[2]
    assert "t.logo" in sql_calls[2]
    assert "s.team_id = t.team_id" in sql_calls[2]
    assert cursor.execute.call_args_list[2].args[1] == (253, 2025)
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_all_mls_standings_are_sorted_by_team_lambda(monkeypatch):
    from backend.leagues.mls import screens

    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (2026,)
    cursor.description = [("team_id",), ("team_name",), ("rank",)]
    cursor.fetchall.side_effect = [
        [(101, "Vancouver", None), (102, "Chicago", None), (103, "Miami", None)],
        [(101, "logo-vancouver"), (102, "logo-chicago"), (103, "logo-miami")],
        [],
    ]
    values = {"101": 2.30, "102": 1.60, "103": 0.90}
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    monkeypatch.setattr(
        screens, "calculate_team_lambda",
        lambda history, team_id: values[str(team_id)],
    )

    response = client.get("/api/v1/mls/standings/all")

    assert response.status_code == 200
    teams = response.json()["data"]
    assert [item["name"] for item in teams] == ["Vancouver", "Chicago", "Miami"]
    assert [item["position"] for item in teams] == [1, 2, 3]
    assert [item["lambda"] for item in teams] == ["2,30", "1,60", "0,90"]
    sql = cursor.execute.call_args_list[1].args[0]
    assert "DISTINCT ON (team_id)" in sql
    assert "group_name" not in sql
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_east_standings_uses_eastern_conference(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (2025,)
    cursor.description = [("team_id",), ("team_name",), ("rank",)]
    cursor.fetchall.side_effect = [
        [(201, "East FC", 1)],
        [(201, "https://cdn.example/east.png")],
        [],
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    response = client.get("/api/v1/mls/standings/east")
    assert response.json()["data"][0]["name"] == "East FC"
    assert cursor.execute.call_args_list[1].args[1] == (253, 2025, "Eastern Conference")


def test_unknown_standings_group_is_explicit(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)
    monkeypatch.setattr(screens, "_latest_season", lambda cursor: 2025)
    monkeypatch.setattr(screens, "_resolve_group_name", lambda cursor, group, season: None)
    response = client.get("/api/v1/mls/standings/north")
    assert response.json()["error"] == "unknown_standings_group"
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_team_screen_reports_generic_fixture_error_as_unavailable(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [(2025,), ("Example FC",)]
    cursor.fetchall.side_effect = [[], [], [], []]
    monkeypatch.setattr(
        screens, "connect_read_only",
        MagicMock(side_effect=[connection, RuntimeError("permission denied")]),
    )
    response = client.get("/api/v1/mls/teams/101")
    payload = response.json()
    assert response.status_code == 200
    assert payload["data"]["name"] == "Example FC"
    assert payload["data"]["next_three"] == []
    assert payload["data"]["schedule_message"] == "Programul nu este disponibil încă"
    assert payload["fixtures_access"] == "unavailable"
    assert payload["database"] == "connected_read_only"
    sql_calls = [call.args[0] for call in connection.cursor.return_value.__enter__.return_value.execute.call_args_list]
    assert "FROM usa_mls.teams" in sql_calls[3]
    assert "standings" not in sql_calls[3]
    assert "FROM usa_mls.teams" in sql_calls[4]
    assert "WHERE team_id = %s" in sql_calls[4]


def test_invalid_team_id_does_not_query_database():
    response = client.get("/api/v1/mls/teams/not-a-number")
    assert response.status_code == 200
    assert response.json()["data"]["last_five"] == []
    assert response.json()["data"]["schedule_message"] == "Programul nu este disponibil încă"


def test_team_screen_reads_completed_matches_only_and_converts_timezone():
    from backend.leagues.mls.screens import _read_completed_history
    cursor = MagicMock()
    _read_completed_history(cursor)
    sql = cursor.execute.call_args.args[0]
    assert "FROM usa_mls.matches" in sql
    assert "status_short IN ('FT', 'AET', 'PEN')" in sql
    assert "home_team_id" in sql and "away_team_id" in sql
    assert "to_char(match_date AT TIME ZONE 'UTC'" in sql
    assert "competition_phase" in sql
    assert "competition_phase = 'regular_season'" not in sql


def test_played_match_date_uses_berlin_timezone():
    from backend.leagues.mls.screens import _parse_match_datetime
    from zoneinfo import ZoneInfo

    instant = _parse_match_datetime("2026-03-29T01:30:00+00:00")
    assert instant.astimezone(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y %H:%M") == "29.03.2026 03:30"



def test_match_detail_returns_only_reconciled_sources_and_berlin_time(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        (9001, "2026-12-07T19:00:00+00:00", "FT",
         101, "Home FC", "https://cdn.example/home.png",
         202, "Away FC", "https://cdn.example/away.png",
         2, 1, 1, 0, "Test Referee", "Example Stadium", "Example City", None),
        (1.25, 0.75),
        (1.10, 0.60),
        (1.3, 0.8, 2.1, "mls-lambda-test-v1",
         datetime(2026, 12, 7, 18, 50, tzinfo=timezone.utc),
         datetime(2026, 12, 7, 18, 55, tzinfo=timezone.utc)),
    ]
    cursor.fetchall.side_effect = [
        [
            ("9001:101", {"fixture_id": 9001, "team_id": 101, "shots_on_goal": 6,
                          "shots_total": 14, "ball_possession": "57%", "corner_kicks": 5}),
            ("9001:202", {"fixture_id": 9001, "team_id": 202, "shots_on_goal": 2,
                          "shots_total": 7, "ball_possession": "43%", "corner_kicks": 2}),
        ],
        [
            (12, None, 101, 501, "Home Scorer", 502, "Home Assist",
             "Goal", "Normal Goal", None),
            (31, None, 202, 601, "Away Player", None, None,
             "Card", "Yellow Card", None),
            (44, None, 101, 505, "Penalty Taker", None, None,
             "Goal", "Penalty", None),
            (58, None, 101, 503, "Outgoing Player", 504, "Incoming Player",
             "subst", "Substitution 1", None),
            (67, None, 202, 602, "Own Goal Player", None, None,
             "Goal", "Own Goal", None),
            (120, None, 202, 601, "Away Penalty", None, None,
             "Goal", "Penalty", "Penalty Shootout"),
        ],
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    response = client.get("/api/v1/mls/matches/9001")
    payload = response.json()

    assert response.status_code == 200
    assert payload["database"] == "connected_read_only"
    assert payload["data"]["date"] == "07.12.2026 20:00"
    assert payload["data"]["date_label"] == "07.12.2026"
    assert payload["data"]["kickoff_time"] == "20:00"
    assert payload["data"]["score"] == {"home": 2, "away": 1}
    assert payload["data"]["half_time"] == {"home": 1, "away": 0}
    assert payload["data"]["referee"] == "Test Referee"
    assert payload["data"]["home"]["logo"].endswith("home.png")
    assert payload["data"]["away"]["logo"].endswith("away.png")
    assert payload["data"]["stadium"] == {"name": "Example Stadium", "city": "Example City"}
    match_sql = cursor.execute.call_args_list[0].args[0]
    assert "COALESCE(m.venue_id, home.venue_id)" in match_sql
    assert "LEFT JOIN usa_mls.venues AS v" in match_sql
    assert payload["data"]["xg"] == {
        "match_stats": {"home": 1.25, "away": 0.75},
        "asa": {"home": 1.1, "away": 0.6},
    }
    assert payload["data"]["lambda"]["total"] == 2.1
    assert payload["data"]["lambda_source"] == "snapshot"
    assert payload["data"]["statistics"]["home"]["shots_on_goal"] == 6
    assert payload["data"]["statistics"]["away"]["ball_possession"] == "43%"
    assert [event["kind"] for event in payload["data"]["events"]] == [
        "goal", "yellow_card", "penalty", "substitution", "own_goal", "shootout"
    ]
    assert [event["side"] for event in payload["data"]["events"]] == [
        "home", "away", "home", "home", "away", "away"
    ]
    assert payload["data"]["events"][0]["assist"] == "Home Assist"
    assert payload["data"]["events"][3]["assist"] == "Incoming Player"
    assert payload["data"]["events"][4]["kind"] == "own_goal"
    assert payload["data"]["events"][5]["kind"] == "shootout"
    assert connection.rollback.call_count == 1
    assert connection.close.call_count == 1


def test_match_detail_omits_missing_xg_lambda_and_stadium(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        (9002, "2026-12-07T19:00:00+00:00", "NS",
         101, "Home FC", None, 202, "Away FC", None,
         None, None, None, None, None, None, None, None),
        None, None, None,
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    payload = client.get("/api/v1/mls/matches/9002").json()

    assert payload["data"]["status"] == "NS"
    assert "score" not in payload["data"]
    assert "stadium" not in payload["data"]
    assert "xg" not in payload["data"]
    assert "lambda" not in payload["data"]


def test_scheduled_match_detail_reads_schedule_and_recent_form(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [
        (9003, "2026-12-10T20:00:00+00:00", "PST",
         101, "Home FC", "https://cdn.example/home.png",
         202, "Away FC", "https://cdn.example/away.png",
         None, None, None, None, None, "Future Stadium", "Future City",
         "Match postponed"),
        None, None, None,
    ]
    cursor.fetchall.side_effect = [
        [
            (101, 9002, "2026-12-01T20:00:00+00:00", 101, "Home FC",
             303, "Opponent FC", 2, 1),
            (202, 8999, "2026-11-28T20:00:00+00:00", 404, "Rival FC",
             202, "Away FC", 0, 2),
        ],
        [("2026-08-01T20:00:00+00:00", "Home FC", "Away FC", 1, 1)],
        [],
        [],
    ]
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    payload = client.get("/api/v1/mls/matches/9003").json()

    assert payload["database"] == "connected_read_only"
    assert payload["data"]["status"] == "PST"
    assert payload["data"]["status_label"] == "AMÂNAT"
    assert payload["data"]["status_detail"] == "Match postponed"
    assert payload["data"]["stadium"] == {"name": "Future Stadium", "city": "Future City"}
    assert payload["data"]["form"]["home_team"][0] == {
        "date": "01.12.2026", "opponent": "Opponent FC",
        "score": "2 : 1", "result": "W",
    }
    assert payload["data"]["form"]["away_team"][0] == {
        "date": "28.11.2026", "opponent": "Rival FC",
        "score": "2 : 0", "result": "W",
    }
    assert payload["data"]["form"]["head_to_head"][0]["score"] == "1 : 1"
    sql = cursor.execute.call_args_list[0].args[0]
    assert "FROM usa_mls.schedule AS s" in sql
    assert "s.status_short" in sql and "s.status_long" in sql
    assert "NOT EXISTS" in sql
    assert connection.rollback.call_count == 1
    assert connection.close.call_count == 1


def test_match_status_labels_distinguish_postponed_and_cancelled():
    from backend.leagues.mls.screens import _match_status_label

    assert _match_status_label("PST") == "AMÂNAT"
    assert _match_status_label("CANC") == "ANULAT"
    assert _match_status_label("SUSP") == "SUSPENDAT"


def test_match_detail_rejects_invalid_id_without_database_access(monkeypatch):
    from backend.leagues.mls import screens
    connect = MagicMock()
    monkeypatch.setattr(screens, "connect_read_only", connect)
    payload = client.get("/api/v1/mls/matches/not-an-id").json()
    assert payload["error"] == "invalid_fixture_id"
    connect.assert_not_called()


def test_match_detail_returns_explicit_not_found(monkeypatch):
    from backend.leagues.mls import screens
    connection = MagicMock()
    connection.closed = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    monkeypatch.setattr(screens, "connect_read_only", lambda: connection)

    payload = client.get("/api/v1/mls/matches/999999").json()

    assert payload["error"] == "match_not_found"
    assert payload["data"] is None
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_frontend_uses_reference_structure_and_real_logo_fields():
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert 'id="splash"' in html
    assert 'class="mark">Λ</span>' in html
    assert "Lambda total MLS" not in html
    assert 'id="countryLambda"' in html
    assert 'class="usa-country"' in html
    assert 'class="country-lambda" id="countryLambda"' in html
    assert 'position:absolute;left:50%;transform:translateX(-50%)' in html
    assert 'class="country-mls"' not in html
    assert '<img class="mls-logo"' not in html
    assert 'id="leagueHistoricalGoals"' not in html
    assert 'id="leagueLambda"' not in html
    assert "Goluri / meci · 12 luni" not in html
    assert "λ mediu · program 30 zile" not in html
    assert "m.lambda_source==='retroactiv'" not in html
    assert "calculat din sezonul regulat" not in html
    assert "m.lambda_total" in html
    assert "d.lambda_reason" in html
    assert 'id="usaCard"' in html
    assert 'id="usaPanel"' in html
    assert 'id="usaToggle" type="button" aria-expanded="false"' in html
    assert '<div class="usa-card-content" id="usaPanel" hidden>' in html
    assert "MLS TOTAL" in html
    assert "30 de echipe · ordonate după Λ" in html
    assert "MLS EST" in html
    assert "MLS VEST" in html
    assert "button.id=section.id==='all'?'openLambda'" in html
    assert "section.id==='west'?'openWest':'openEast'" in html
    assert "section.id==='west'?'openWest'" in html
    assert "const logo=document.createElement('img')" in html
    assert "logo.src=MLS_LOGO_URL" in html
    assert "const MLS_LOGO_URL='https://media.api-sports.io/football/leagues/253.png'" in html
    assert "team_logo" in html
    assert 'id="teamLastMatches"' in html
    assert 'id="teamNextMatches"' in html
    assert 'id="match"' in html
    assert 'id="matchContent"' in html
    assert "openMatch(m.fixture_id)" in html
    assert "api('/mls/matches/'+encodeURIComponent(fixtureId))" in html
    assert "teamScrollY" in html
    assert "xG Aloha" not in html and "xG ASA" not in html
    assert "Λ GAZDE" in html and "Λ TOTAL" in html and "Λ OASPEȚI" in html
    assert "HT:'PAUZĂ'" in html
    assert 'id="teamTabOverview"' in html and ">PREZENTARE</button>" in html
    assert 'id="teamTabEvolution"' in html and ">EVOLUȚIE</button>" in html
    assert "EVOLUȚIA LAMBDA · ULTIMELE MECIURI" in html
    assert 'id="teamLastTitle">ULTIMELE 5</h2>' in html
    assert 'id="teamNextTitle">URMĂTOARELE 3</h2>' in html
    assert "Formula Lambda" not in html
    assert "team-match-side selected" in html
    assert "team-match-total-label" in html
    assert "retroactiv" in html
    assert "lambda_reason" in html
    assert "'PROGRAMAT'" in html or "PROGRAMAT" in html
    assert "CIFRE DE EXEMPLU" not in html
    assert "Nashville SC" not in html
    assert "2,95" not in html


def test_future_fixture_permission_error_is_classified_by_sqlstate(monkeypatch):
    from backend.leagues.mls import screens
    error = RuntimeError("permission denied")
    error.pgcode = "42501"
    monkeypatch.setattr(screens, "connect_read_only", MagicMock(side_effect=error))
    fixtures, access = screens._read_future_fixtures(101)
    assert fixtures == []
    assert access == "permission_denied"




def _regular_lambda_history(count=100):
    rows = []
    first = datetime(2025, 1, 1, 18, tzinfo=timezone.utc)
    for index in range(count):
        day = first + timedelta(days=index)
        home, away = (("10", "20") if index % 2 == 0 else ("20", "10"))
        rows.append({
            "fixture_id": str(700000 + index),
            "match_date": day.isoformat(),
            "match_day": day.date().isoformat(),
            "home_team_id": home,
            "away_team_id": away,
            "home_goals": 1 + (index % 3 == 0),
            "away_goals": 1 if index % 4 else 0,
        })
    return rows


def test_team_screen_calculates_playoff_lambdas_from_prior_regular_season(monkeypatch):
    from backend.leagues.mls import screens

    connections = [MagicMock(), MagicMock()]
    for connection in connections:
        connection.closed = False
    connections[0].cursor.return_value.__enter__.return_value.fetchone.return_value = ("Vancouver",)
    history = _regular_lambda_history()
    played = {
        "fixture_id": "900101",
        "match_date": "2025-04-12T18:00:00+00:00",
        "match_day": "2025-04-12",
        "home_team_id": "10", "home_team_name": "Vancouver",
        "away_team_id": "20", "away_team_name": "San Jose",
        "home_goals": 2, "away_goals": 1, "status_short": "FT",
        "competition_phase": "playoff",
    }
    future = {
        "fixture_id": "900102", "match_date": "2025-04-13T18:00:00+00:00",
        "match_day": "2025-04-13", "local_date": "13.04.2025 20:00",
        "home_team_id": "10", "home_team_name": "Vancouver",
        "home_team_logo": None, "away_team_id": "20",
        "away_team_name": "San Jose", "away_team_logo": None,
        "status_short": "NS", "status_long": None,
    }
    monkeypatch.setattr(screens, "connect_read_only", MagicMock(side_effect=connections))
    monkeypatch.setattr(screens, "_latest_season", lambda cursor: 2026)
    monkeypatch.setattr(screens, "_read_history", lambda cursor: history)
    monkeypatch.setattr(screens, "_read_completed_history", lambda cursor: [played])
    monkeypatch.setattr(screens, "_read_all_logo_map", lambda cursor: {})
    monkeypatch.setattr(screens, "_read_frozen_match_snapshots", lambda cursor, ids: {})
    monkeypatch.setattr(screens, "_read_future_fixtures", lambda team_id: ([future], "available"))
    monkeypatch.setattr(screens, "_read_future_match_snapshots", lambda cursor, ids: {})

    payload = client.get("/api/v1/mls/teams/10").json()
    past = payload["data"]["last_five"][0]
    upcoming = payload["data"]["next_three"][0]

    assert past["lambda_source"] == "retroactiv"
    assert past["lambda_team"] != "—"
    assert past["lambda_opponent"] != "—"
    assert past["lambda_total"] != "—"
    assert past["lambda_reason"] is None
    assert upcoming["lambda_source"] == "calculat"
    assert upcoming["lambda_team"] != "—"
    assert upcoming["lambda_opponent"] != "—"
    assert upcoming["lambda_total"] != "—"
    assert payload["database"] == "connected_read_only"


def test_team_screen_explains_missing_lambda_when_regular_history_is_insufficient(monkeypatch):
    from backend.leagues.mls import screens

    connections = [MagicMock(), MagicMock()]
    for connection in connections:
        connection.closed = False
    connections[0].cursor.return_value.__enter__.return_value.fetchone.return_value = ("Vancouver",)
    history = _regular_lambda_history(20)
    played = {
        "fixture_id": "900201", "match_date": "2025-02-01T18:00:00+00:00",
        "match_day": "2025-02-01", "home_team_id": "10",
        "home_team_name": "Vancouver", "away_team_id": "20",
        "away_team_name": "San Jose", "home_goals": 1, "away_goals": 0,
        "status_short": "FT", "competition_phase": "playoff",
    }
    future = {
        "fixture_id": "900202", "match_date": "2025-02-02T18:00:00+00:00",
        "match_day": "2025-02-02", "local_date": "02.02.2025 20:00",
        "home_team_id": "10", "home_team_name": "Vancouver",
        "home_team_logo": None, "away_team_id": "20",
        "away_team_name": "San Jose", "away_team_logo": None,
        "status_short": "NS", "status_long": None,
    }
    monkeypatch.setattr(screens, "connect_read_only", MagicMock(side_effect=connections))
    monkeypatch.setattr(screens, "_latest_season", lambda cursor: 2026)
    monkeypatch.setattr(screens, "_read_history", lambda cursor: history)
    monkeypatch.setattr(screens, "_read_completed_history", lambda cursor: [played])
    monkeypatch.setattr(screens, "_read_all_logo_map", lambda cursor: {})
    monkeypatch.setattr(screens, "_read_frozen_match_snapshots", lambda cursor, ids: {})
    monkeypatch.setattr(screens, "_read_future_fixtures", lambda team_id: ([future], "available"))
    monkeypatch.setattr(screens, "_read_future_match_snapshots", lambda cursor, ids: {})

    payload = client.get("/api/v1/mls/teams/10").json()

    assert payload["data"]["last_five"][0]["lambda_total"] == "—"
    assert payload["data"]["last_five"][0]["lambda_reason"] == "Istoric insuficient înainte de meci"
    assert payload["data"]["next_three"][0]["lambda_total"] == "—"
    assert payload["data"]["next_three"][0]["lambda_reason"] == "Istoric insuficient înainte de meci"


def test_overview_uses_recent_played_lambda_when_no_fixture_is_scheduled(monkeypatch):
    from backend.leagues.mls import screens

    cursor = MagicMock()
    cursor.fetchone.return_value = (0, 0, None, None, None, None, None)
    cursor.description = [
        ("fixture_id",), ("match_date",), ("match_day",), ("home_team_id",),
        ("away_team_id",), ("home_goals",), ("away_goals",), ("competition_phase",),
        ("lambda_home",), ("lambda_away",), ("lambda_total",),
    ]
    cursor.fetchall.side_effect = [
        [],
        [("900301", "2025-04-12T18:00:00+00:00", "2025-04-12", "10", "20",
          2, 1, "playoff", None, None, None)],
    ]
    connection = MagicMock()
    connection.closed = False
    monkeypatch.setattr(screens, "_read_history", lambda cursor: _regular_lambda_history())
    result = screens._read_forecast_lambda_30d(cursor)

    assert result["source"] == "recent_played_matches_last_30_days"
    assert result["label"] == "ultimele 30 zile"
    assert result["matches_played"] == 1
    assert result["matches_with_lambda"] == 1
    assert result["lambda_total"] is not None
