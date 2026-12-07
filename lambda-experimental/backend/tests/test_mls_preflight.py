from backend.leagues.mls.preflight import (
    FIXTURES_COLUMNS, TEAMS_COLUMNS, _grant_statement,
)


def test_minimum_fixtures_grant_contains_only_missing_required_columns():
    missing = ["fixture_id", "match_date", "home_team_id"]
    assert _grant_statement("fixtures", missing) == (
        "GRANT SELECT (fixture_id, match_date, home_team_id) "
        "ON TABLE public.fixtures TO cartelinho_reader;"
    )


def test_minimum_teams_grant_contains_only_logo_lookup_columns():
    assert _grant_statement("teams", ["team_id", "logo"]) == (
        "GRANT SELECT (team_id, logo) ON TABLE public.teams TO cartelinho_reader;"
    )


def test_no_grant_is_suggested_when_columns_are_readable():
    assert _grant_statement("teams", []) is None
    assert _grant_statement("fixtures", []) is None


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
    )


def test_required_team_columns_cover_canonical_logo_source():
    assert TEAMS_COLUMNS == ("team_id", "logo")
