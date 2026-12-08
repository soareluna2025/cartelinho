from backend.leagues.mls.preflight import (
    FIXTURES_COLUMNS, MATCH_STATS_COLUMNS, TEAMS_COLUMNS, _grant_statement,
)


def test_minimum_fixtures_grant_contains_only_missing_required_columns():
    missing = ["fixture_id", "match_date", "home_team_id"]
    assert _grant_statement("fixtures", missing) == (
        "GRANT SELECT (fixture_id, match_date, home_team_id) "
        "ON TABLE public.fixtures TO cartelinho_reader;"
    )


def test_minimum_match_stats_grant_contains_only_xg_source_columns():
    assert _grant_statement("match_stats", ["fixture_id", "team_id", "expected_goals"]) == (
        "GRANT SELECT (fixture_id, team_id, expected_goals) "
        "ON TABLE public.match_stats TO cartelinho_reader;"
    )


def test_minimum_teams_grant_contains_only_logo_and_venue_lookup_columns():
    assert _grant_statement("teams", ["team_id", "logo", "venue_id"]) == (
        "GRANT SELECT (team_id, logo, venue_id) ON TABLE public.teams TO cartelinho_reader;"
    )


def test_minimum_venues_grant_is_column_level_for_detected_source_columns():
    assert _grant_statement("venues", ["id", "name", "latitude"]) == (
        "GRANT SELECT (id, name, latitude) ON TABLE public.venues TO cartelinho_reader;"
    )


def test_no_grant_is_suggested_when_columns_are_readable():
    assert _grant_statement("teams", []) is None
    assert _grant_statement("fixtures", []) is None
    assert _grant_statement("match_stats", []) is None
    assert _grant_statement("venues", []) is None


def test_grant_target_is_allowlisted():
    try:
        _grant_statement("users", ["password"])
    except ValueError:
        pass
    else:
        raise AssertionError("Unexpected GRANT target accepted")


def test_required_fixtures_columns_match_the_read_only_schedule_query():
    assert FIXTURES_COLUMNS == (
        "fixture_id", "league_id", "season", "match_date",
        "home_team_id", "home_team_name", "away_team_id", "away_team_name",
        "venue_id", "venue_name", "venue_city",
    )


def test_required_team_columns_cover_canonical_logo_source():
    assert TEAMS_COLUMNS == ("team_id", "logo", "venue_id")
    assert MATCH_STATS_COLUMNS == (
        "fixture_id", "team_id", "team_name", "expected_goals", "created_at", "goals_prevented",
    )
