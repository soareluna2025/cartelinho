# MLS screens — API mapping

Status: presentation-first implementation. No Lambda formula, calculation or learning output is exposed.

| Screen | API | Current behavior |
|---|---|---|
| Entry | — | Λ LAMBDA |
| Competition list | GET /api/v1/leagues | One MLS card |
| MLS overview | GET /api/v1/mls/overview | Total Lambda is —; only West and East modules |
| West standings | GET /api/v1/mls/standings/west | 2026 MLS rows for Western Conference, latest row per team, ordered by rank |
| East standings | GET /api/v1/mls/standings/east | 2026 MLS rows for Eastern Conference, latest row per team, ordered by rank |
| Team detail | GET /api/v1/mls/teams/{team_id} | Team Lambda, last five completed fixtures and total Lambda placeholder |

The standings query is scoped to league_id=253 and season=2026. It partitions duplicate team rows by team_id, chooses the newest updated_at, and returns team_id, name, and position ordered by rank.

The team query reads only fixtures_history for league_id=253, includes completed statuses FT/AET/PEN, and returns at most five latest matches. Dates are formatted zz.ll.aaaa; venue is Acasă/Deplasare. Missing scores remain visibly unavailable.

The API uses the shared backend.core.read_only_db.connect_read_only helper, the dedicated cartelinho_reader role and the protected /opt/lambda-experimental/.pgpass file. Every transaction is read-only. League-specific queries and routes live under backend/leagues/mls/. The browser receives only screen-contract fields, never database column metadata.

No official MLS website, domain, API or previously collected official-source data may be used. No direct API-Football requests are made. AlohaScan is untouched.

The existing MLS engine code may remain in the repository for future work, but its calculations and values are not part of this screen implementation.
