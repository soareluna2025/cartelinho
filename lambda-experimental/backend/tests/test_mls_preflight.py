from backend.leagues.mls.preflight import FIXTURES_COLUMNS, _grant_statement


def test_minimum_fixtures_grant_contains_only_missing_required_columns():
    missing = ["fixture_id", "match_date", "home_team_id"]
    assert _grant_statement(missing) == (
        "GRANT SELECT (fixture_id, match_date, home_team_id) "
        "ON TABLE public.fixtures TO cartelinho_reader;"
    )


def test_no_grant_is_suggested_when_fixtures_columns_are_readable():
    assert _grant_statement([]) is None


def test_required_fixtures_columns_match_the_read_only_schedule_query():
    assert FIXTURES_COLUMNS == (
        "fixture_id", "league_id", "season", "match_date",
        "home_team_id", "home_team_name", "away_team_id", "away_team_name",
    )
