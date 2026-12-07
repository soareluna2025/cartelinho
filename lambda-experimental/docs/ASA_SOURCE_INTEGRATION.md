# ASA MLS source integration

## Purpose
Connect Lambda MLS to American Soccer Analysis (ASA) as an independent external data source for advanced MLS statistics, especially match-level and team-level expected goals (xG).

## Official API contract
Base URL: https://app.americansocceranalysis.com/api/v1/mls

Implemented allow-listed endpoints:
- `GET /games?season_name=YYYY`
- `GET /games/xgoals?season_name=YYYY`
- `GET /teams/xgoals?season_name=YYYY`
- `GET /players/xgoals?season_name=YYYY`
- `GET /games/shots?game_id=ASA_GAME_ID`

The API requires no key in the published documentation. Data returned by the API is licensed CC BY-SA 4.0. Preserve the source attribution and meet the license requirements for adapted material.

## Lambda API routes
- `GET /api/v1/mls/sources/asa/status?season=YYYY`
- `GET /api/v1/mls/sources/asa/games?season=YYYY`
- `GET /api/v1/mls/sources/asa/games/xgoals?season=YYYY`
- `GET /api/v1/mls/sources/asa/teams/xgoals?season=YYYY`
- `GET /api/v1/mls/sources/asa/players/xgoals?season=YYYY`
- `GET /api/v1/mls/sources/asa/games/{game_id}/shots`

## Safety and data integrity
- No external calls at import/startup.
- No API key or secret required or stored.
- Requests use a strict endpoint allow-list, 20-second timeout and 20 MiB response cap.
- No writes to PostgreSQL; no AlohaScan access.
- Raw ASA payload and normalized record list remain separately identifiable.
- Missing fields remain missing; no xG values are synthesized.
- ASA game IDs are not assumed to equal PostgreSQL fixture IDs.
- The status endpoint reports only overlap between ASA's own games and ASA's own xG records.

## Delivery stages
1. **Connected source adapter:** implemented in this branch.
2. **Live response verification:** call status and data routes on the Lambda VPS; verify actual payload shape and row counts.
3. **Fixture reconciliation:** compare ASA game identity/team names/kickoff against PostgreSQL fixtures/history; report exact, ambiguous and unmatched records.
4. **Feature integration:** only after reconciliation is validated, expose selected xG fields to the MLS learning dataset without changing Lambda's definition or relabelling xG as Lambda.
5. **Dashboard completion:** show source freshness, record coverage, reconciliation rate, attribution and errors.

A source being reachable is not evidence that the data has been matched correctly or validated for modelling.
