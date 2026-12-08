# ASA MLS source integration

## Purpose
Connect Lambda MLS to American Soccer Analysis (ASA) as an independent external source for advanced MLS statistics, especially match-level and team-level expected goals (xG).

## Official API contract
Base URL: https://app.americansocceranalysis.com/api/v1/mls

Implemented allow-listed endpoints:
- `GET /games?season_name=YYYY`
- `GET /games/xgoals?season_name=YYYY`

Historical synchronization window: 2018–2026, fetched one season at a time for both `games` and `games/xgoals`. The historical competition phase comes from `games.knockout_game`; a matched game is regular when false and playoff when true. Unmatched Elefant fixtures are provisionally regular only when they occur no later than the final ASA regular-season kickoff and both teams appear in that season's ASA regular-season games. Every season must remain within a 2% regular-match count delta before the existing historical classifications are replaced. Future fixtures use Elefant `round` when present, otherwise regular-season provisionally until ASA reconciliation.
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
- `GET /api/v1/mls/sources/asa/reconciliation?season=YYYY&tolerance_minutes=15`

## Reconciliation rules
- ASA team names are linked to PostgreSQL team names through an explicit 30-team mapping; fuzzy matching is not used.
- ASA and PostgreSQL kickoff values are normalized to UTC before applying the configurable primary time tolerance.
- If the primary tolerance does not match, a secondary window of up to 180 minutes is considered only when exactly one final PostgreSQL record has the identical ASA score; multiple exact-score candidates are marked ambiguous.
- A unique non-final schedule row can be associated within 60 minutes only as a synchronization-lag record; it is never counted as a confirmed score match.
- `fixtures_history` is the primary historical validation source; `fixtures` is reported separately as the current schedule/result view.
- If ASA reports a final match while a PostgreSQL row is still non-final, it is classified as a synchronization/cron lag, not a score mismatch.
- Score conflicts are counted only when both sources report a final status and both scores are present.
- Duplicate history snapshots for one fixture are collapsed, preferring a final record and populated score.
- ASA xG values remain attached to ASA game IDs and are reported only after fixture reconciliation; they are not yet features in the Lambda model.

## Safety and data integrity
- No external calls at import/startup.
- No API key or secret required or stored.
- Requests use a strict endpoint allow-list, 20-second timeout and 20 MiB response cap.
- PostgreSQL connection is the dedicated `cartelinho_reader` role with transaction-level read-only enforcement.
- No writes to PostgreSQL; no AlohaScan access.
- Raw ASA payload and normalized record list remain separately identifiable.
- Missing fields remain missing; no xG values are synthesized.
- ASA game IDs are not assumed to equal PostgreSQL fixture IDs.
- Attribution and CC BY-SA 4.0 license information are retained in API responses.

## Delivery stages
1. **Connected source adapter:** implemented in this branch.
2. **Live response verification:** verify actual payload shape and row counts from the Lambda VPS.
3. **Fixture reconciliation:** implemented as a read-only report; validate full-season match coverage and investigate every unmatched/ambiguous record.
4. **Feature integration:** only after reconciliation is validated, expose selected xG fields to the MLS learning dataset without changing Lambda's definition or relabelling xG as Lambda.
5. **Dashboard completion:** show source freshness, record coverage, reconciliation rate, attribution and errors.

A source being reachable is not evidence that the data has been matched correctly or validated for modelling.
