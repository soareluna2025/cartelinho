-- Source-backed, configurable MLS calendar. This is data, not application logic.
-- Non-league corroboration: AP News, CBS Sports, Yahoo Sports and Reuters.
INSERT INTO usa_mls.season_calendar
    (season_key, phase_name, start_date, end_date, rules, source_name, source_url, verified_at)
VALUES
(
    '2027-sprint',
    'MLS Sprint Season 2027',
    DATE '2027-02-19',
    DATE '2027-05-08',
    $json$
    {
      "format_key": "conference_sprint",
      "standings_mode": "conference",
      "regular_season_matches_per_team": 14,
      "conference_opponents_once": true,
      "home_matches": 7,
      "away_matches": 7,
      "regular_season_start": "2027-02-19",
      "regular_season_end": "2027-05-08",
      "playoff_qualifiers_per_conference": 8,
      "playoff_format": "single_elimination",
      "playoff_window": "Memorial Day weekend, May 2027",
      "conference_groups": [
        {"id": "west", "name": "MLS Vest", "group_name": "Western Conference"},
        {"id": "east", "name": "MLS Est", "group_name": "Eastern Conference"}
      ],
      "schedule_status": "regular_season_schedule_announced",
      "source_urls": [
        "https://apnews.com/article/mls-calendar-winter-f056af3063b616efc38cef41dbd14a6a",
        "https://www.cbssports.com/soccer/news/mls-replace-conferences-five-divisions-shrink-playoff-field-in-2027-2028-season/"
      ]
    }
    $json$::jsonb,
    'Associated Press; CBS Sports',
    'https://www.cbssports.com/soccer/news/mls-replace-conferences-five-divisions-shrink-playoff-field-in-2027-2028-season/',
    clock_timestamp()
),
(
    '2027-28',
    'MLS 2027-28 Regular Season',
    NULL,
    NULL,
    $json$
    {
      "format_key": "divisions_single_table",
      "standings_mode": "single_table",
      "regular_season_matches_per_team": 34,
      "division_count": 5,
      "teams_per_division": 6,
      "division_series_matches_per_team": 10,
      "non_division_matches_per_team": 24,
      "division_opponents_played_twice": true,
      "division_home_matches": 5,
      "division_away_matches": 5,
      "non_division_home_matches": 12,
      "non_division_away_matches": 12,
      "division_series_matchdays": 10,
      "division_series_matchdays_before_winter_break": 5,
      "division_series_matchdays_after_winter_break": 5,
      "final_five_regular_season_matchdays_division_only": true,
      "start_window": "mid-to-late July 2027",
      "regular_season_end_window": "April 2028",
      "winter_break": {
        "start_window": "mid-December 2027",
        "end_window": "early February 2028",
        "no_league_matches_in_january": true
      },
      "playoff_qualifiers": 16,
      "automatic_division_winners": 5,
      "remaining_single_table_qualifiers": 11,
      "playoff_format": {
        "first_round": "two_leg_aggregate",
        "quarterfinals": "two_leg_aggregate",
        "semifinals": "single_elimination",
        "final": "single_elimination"
      },
      "single_table_group_name": null,
      "single_table_source_group_status": "pending_source_data",
      "divisions": [
        {"id": "northeast", "name": "Northeast Division"},
        {"id": "southeast", "name": "Southeast Division"},
        {"id": "northwest", "name": "Northwest Division"},
        {"id": "southwest", "name": "Southwest Division"},
        {"id": "central", "name": "Central Division"}
      ],
      "division_teams": {
        "Northeast Division": ["CF Montréal", "New England Revolution", "New York City FC", "Philadelphia Union", "Red Bull New York", "Toronto FC"],
        "Southeast Division": ["Atlanta United", "Charlotte FC", "D.C. United", "Inter Miami CF", "Nashville SC", "Orlando City SC"],
        "Northwest Division": ["Colorado Rapids", "Portland Timbers", "Real Salt Lake", "Seattle Sounders FC", "San Jose Earthquakes", "Vancouver Whitecaps FC"],
        "Southwest Division": ["Austin FC", "FC Dallas", "Houston Dynamo FC", "LAFC", "LA Galaxy", "San Diego FC"],
        "Central Division": ["Chicago Fire FC", "FC Cincinnati", "Columbus Crew", "Sporting Kansas City", "Minnesota United FC", "St. Louis CITY SC"]
      },
      "exact_start_date_status": "not_published",
      "full_fixture_schedule_status": "not_published",
      "single_table_group_name_status": "pending_source_data",
      "source_urls": [
        "https://www.cbssports.com/soccer/news/mls-replace-conferences-five-divisions-shrink-playoff-field-in-2027-2028-season/",
        "https://sports.yahoo.com/soccer/article/mls-announces-new-divisions-playoff-format-beginning-with-2027-28-season-194530273.html",
        "https://www.reuters.com/sports/soccer/mls-moves-season-align-with-europe-playoffs-set-may-2025-11-13/"
      ]
    }
    $json$::jsonb,
    'CBS Sports; Yahoo Sports; Reuters',
    'https://www.cbssports.com/soccer/news/mls-replace-conferences-five-divisions-shrink-playoff-field-in-2027-2028-season/',
    clock_timestamp()
)
ON CONFLICT (season_key) DO NOTHING;
