# Lambda Experimental — API Contract

**Version:** v1 draft  
**Status:** foundation endpoints implemented; MLS analytics endpoints pending  
**First selected engine:** `mls-usa` — Major League Soccer

This contract is the stable integration boundary between the shared platform,
independent competition engines and dashboards. The frontend consumes this API
only; it does not connect directly to PostgreSQL or external providers.

## 1. Conventions

- Base path: `/api/v1`
- Content type: `application/json`
- Timestamps: ISO 8601 UTC strings.
- Engine identifiers: stable lowercase slugs.
- Missing/unavailable values: `null`, never fabricated zeroes.
- All versioned responses use the `data/meta/error` envelope.
- Every engine-specific payload identifies its engine and competition.

## 2. First selected engine

| Engine ID | Competition | Country |
|---|---|---|
| `mls-usa` | Major League Soccer | USA |

MLS is the first engine because the existing project already contains isolated
MLS recovery artifacts and validation code. The shared platform is not being
rebuilt; only the selected engine registration and MLS implementation are
being brought into alignment. No other competition is registered until MLS is
validated and the user selects the next competition.

## 3. Implemented endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Process health only |
| GET | `/api/v1/engines` | List registered engines |
| GET | `/api/v1/engines/{engine_id}` | Engine metadata |
| GET | `/api/v1/engines/{engine_id}/status` | Engine/source status |

Unknown engine IDs return a structured 404. The current MLS engine status is
honestly reported as stopped with unknown source status until real data-source
and runtime monitoring are implemented.

## 4. Planned analytics endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/engines/{engine_id}/overview` | Validated dashboard summary |
| GET | `/api/v1/engines/{engine_id}/trend` | Time-series observations |
| GET | `/api/v1/engines/{engine_id}/activity` | Engine-scoped activity |
| GET | `/api/v1/engines/{engine_id}/matches` | Competition match list |
| GET | `/api/v1/engines/{engine_id}/matches/{match_id}` | Match analysis |
| GET | `/api/v1/engines/{engine_id}/events` | Live update stream |

These endpoints are not represented as implemented until they return real,
validated MLS data. No demo values may be presented as live.

## 5. Data and status rules

Allowed engine states: `starting`, `running`, `degraded`, `stopped`,
`error`. Allowed source states: `connected`, `disconnected`, `degraded`,
`unknown`.

The overview may expose only metrics with documented definitions, units,
sample sizes and observation times. Accuracy remains hidden or explicitly
unvalidated until chronological out-of-sample evaluation is complete.

The frontend must distinguish live, stale, unavailable, error and explicitly
labelled demo data. Missing values remain null.

## 6. Competition isolation

Every endpoint is scoped to one engine. Competition-specific source mapping,
season/phase rules, features, model parameters, Lambda calculations and
validation belong to that engine. The shared API schema remains stable as
additional engines are added. A league-order change must not trigger a shared
foundation rewrite.

## 7. Data safety

- PostgreSQL access is SELECT-only through the dedicated read-only role.
- No write to AlohaScan tables or schema.
- The API opens no database connection during import/startup.
- API-Football direct access is restricted to the separately approved MLS-only
  collector. Live requests require current subscription/credential/quota
  verification.
- No secrets in repository or frontend.
- No deployment, service start or public exposure without separate approval.
