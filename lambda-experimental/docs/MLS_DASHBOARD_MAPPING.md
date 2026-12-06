# MLS screens — API mapping

Status: presentation-first implementation. No Lambda formula, calculation or learning output is exposed.

| Screen | API | Current behavior |
|---|---|---|
| Competition list | `GET /api/v1/leagues` | MLS card |
| MLS overview | `GET /api/v1/mls/overview` | Total Lambda is `—`; West, East and Cup modules |
| West standings | `GET /api/v1/mls/standings/west` | Empty until real schema/data mapping is verified |
| East standings | `GET /api/v1/mls/standings/east` | Empty until real schema/data mapping is verified |
| MLS Cup | `GET /api/v1/mls/cup` | West – Final – East layout; no invented bracket |
| Team detail | `GET /api/v1/mls/teams/{team_id}` | Team Lambda and last five matches; missing values are `—` |

The API uses the dedicated `cartelinho_reader` role and the protected
`/opt/lambda-experimental/.pgpass` file through the existing read-only
connection helper. Every transaction is read-only. The schema must be inspected
before writing league-specific SQL.

No official MLS website, domain, API or previously collected official-source
data may be used. No direct API-Football requests are made. AlohaScan is
untouched.

The existing MLS engine code may remain in the repository for future work, but
its calculations and values are not part of this screen implementation.
