# Lambda API — implemented contract

**Version:** v1  
**Scope:** standalone MLS Lambda application  
**Status:** the routes below are mounted by `backend.platform.api.app` on the current application branch. This document distinguishes implemented routes from code that exists but is not mounted.

## 1. Conventions

- JSON responses; timestamps are UTC ISO 8601 unless a field explicitly says local time.
- Missing or unavailable values are represented as `null` or an explicit status, never as fabricated zeroes.
- A healthy `/health` response proves only that the HTTP process responds. It does not prove database connectivity, source freshness, completed Lambda calculations, or successful learning.
- The web API uses the isolated Lambda database through the read-only `lambda_web` role.
- ASA data views are read-only. They return data already synchronized to the isolated database, except the reconciliation endpoint, which makes read-only requests to ASA and compares the returned records with the isolated database.

## 2. Implemented routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | HTTP process health only |
| GET | `/api/v1/leagues` | Registered league list |
| GET | `/api/v1/mls/calendar` | Verified MLS season calendar and selected phase |
| GET | `/api/v1/mls/overview` | Current season, format, standings sections, 12-month historical goals, 30-day pre-match snapshot summary and job telemetry |
| GET | `/api/v1/mls/standings/{group}` | Standings for a configured MLS conference, table or division |
| GET | `/api/v1/mls/teams/{team_id}` | Team Lambda, next fixtures and completed-match history |
| GET | `/api/v1/mls/sources/match-stats/status` | Elefant match-stats xG reconciliation coverage |
| GET | `/api/v1/mls/sources/asa/status?season=2026` | Synchronized ASA teams, games and xG counts for a season |
| GET | `/api/v1/mls/sources/asa/games?season=2026` | Synchronized ASA MLS game records |
| GET | `/api/v1/mls/sources/asa/games/xgoals?season=2026` | Synchronized ASA match-level xG records |
| GET | `/api/v1/mls/sources/asa/teams/xgoals?season=2026` | Synchronized ASA team-level xG records |
| GET | `/api/v1/mls/sources/asa/players/xgoals?season=2026` | Synchronized ASA player-level xG records |
| GET | `/api/v1/mls/sources/asa/games/{game_id}/shots` | Explicit `not_synced` response; shot-level records are not persisted |
| GET | `/api/v1/mls/sources/asa/reconciliation?season=2026&tolerance_minutes=15` | Read-only ASA-to-Elefant fixture reconciliation, xG coverage, overlap, freshness and quality report |

## 3. Lambda semantics

- The active MLS calculation version is `mls-lambda-w20-p8-v1`.
- Active Lambda inputs are regulation-time FT goals and team IDs. ASA xG and Elefant match-stats xG remain separate experimental sources and are not active formula inputs.
- `lambda_home`, `lambda_away` and `lambda_total` are expected-goal rates, with `lambda_total = lambda_home + lambda_away`.
- The overview field `historical_goals_12m` is descriptive: average actual goals per match over the previous 12 calendar months.
- The legacy overview field `lambda_total` remains a compatibility alias for `historical_goals_12m.total_goals_per_match`; it is not a forecast.
- `forecast_lambda_30d` summarizes valid active-version, pre-kickoff snapshots for scheduled fixtures in the next 30 days. It distinguishes `no_upcoming_fixtures`, `no_pre_match_snapshots`, `available` and `unavailable`.
- Missing snapshots are not replaced with historical goals or fabricated Lambda values.

See `MLS-LAMBDA-LOGIC-CONTRACT.md` for the observed formula, time boundary, sample requirements and assumptions still requiring statistical validation.

## 4. Source provenance and coverage

ASA and Elefant match-stats xG are separate fields and separate reports. Coverage denominators must be explicit; coverage among records present in a provider table must not be presented as coverage of all MLS history.

The ASA reconciliation endpoint reports the provider data against completed MLS fixture records. It does not silently promote one provider over the other or feed external xG into the active Lambda formula.

A source-priority/fallback rule is applied only after the same eligible records have been compared for completeness, partial/missing/invalid values, duplicates, identity reconciliation, freshness, provenance and metric-definition compatibility. Values from different providers must not be silently overwritten or relabelled.

## 5. Code present but not mounted as HTTP routes

The following code is not exposed by the current FastAPI application because its router is not included in `backend.platform.api.app`:

- `backend.leagues.mls.audit_api.router` — the manual MLS audit POST and latest-report GET routes.
- `backend.leagues.mls.learning_api` — learning/schedule support functions.
- The engine registry endpoints previously described as `/api/v1/engines...`.

Do not treat these as live HTTP endpoints until the router is mounted and the routes are covered by integration tests.

## 6. Operational safety

- The source Elefant database is read through the dedicated `cartelinho_reader` role; the application must not write source rows.
- The web process uses the isolated Lambda database read-only role.
- The sync/learning jobs use separate writer identities for the isolated Lambda database only.
- No write to AlohaScan tables or schema.
- No API or database connection is opened at application import/startup.
- No secrets are committed or exposed to the frontend.
- No production deployment or formula promotion occurs without separate approval.
