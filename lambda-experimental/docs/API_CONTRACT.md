# Lambda Experimental — API Contract

**Version:** v1 draft  
**Status:** proposed interface; not yet implemented  
**Audience:** backend and frontend

This contract is the integration boundary between the shared platform, independent league engines and the LIVE dashboards. The frontend consumes this API only; it does not connect directly to PostgreSQL.

## 1. Conventions

- Base path: `/api/v1`
- Content type: `application/json`
- Timestamps: ISO 8601 UTC strings.
- Identifiers: stable lowercase slugs.
- Missing or unavailable values: `null`, never fabricated zeroes.
- All responses include a predictable envelope.
- The API must identify the engine and league for every engine-specific payload.

### Response envelope

```json
{
  "data": {},
  "meta": {
    "api_version": "v1",
    "generated_at": "2026-01-01T12:00:00Z",
    "request_id": "request-id"
  },
  "error": null
}
```

For errors, `data` is null and `error` contains a stable `code` and human-readable `message`.

## 2. Engine identity

Canonical engine identifiers:

| Engine ID | League ID | Display name |
|---|---|---|
| `ecuador-ligapro` | `ecuador-ligapro` | Ecuador LigaPro |
| `italy-serie-a` | `italy-serie-a` | Italy Serie A |

Future engines are registered with new identifiers; existing identifiers must not be repurposed.

## 3. Initial endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/engines` | List registered engines and their availability |
| GET | `/engines/{engine_id}` | Engine metadata and configuration identity |
| GET | `/engines/{engine_id}/status` | LIVE status, last update and health |
| GET | `/engines/{engine_id}/overview` | Dashboard summary metrics |
| GET | `/engines/{engine_id}/trend` | Time-series data for the Lambda trend chart |
| GET | `/engines/{engine_id}/activity` | Recent engine activity feed |
| GET | `/engines/{engine_id}/matches` | Match list and analysis state |
| GET | `/engines/{engine_id}/matches/{match_id}` | Full analysis payload for one match |
| GET | `/engines/{engine_id}/events` | Live update stream; transport to be selected |

All endpoints are read-only HTTP GET operations in the initial dashboard contract. Any future operational control endpoint requires a separate design and explicit approval.

## 4. Engine status model

Allowed status values:
- `starting`
- `running`
- `degraded`
- `stopped`
- `error`

Example:

```json
{
  "engine_id": "ecuador-ligapro",
  "league_id": "ecuador-ligapro",
  "status": "running",
  "last_started_at": "2026-01-01T10:00:00Z",
  "last_updated_at": "2026-01-01T12:00:00Z",
  "data_source_status": "connected",
  "last_error": null
}
```

Allowed `data_source_status` values: `connected`, `disconnected`, `degraded`, `unknown`.

## 5. Overview model

The overview returns only metrics that the engine can calculate and substantiate. Every metric includes a value and, where relevant, a measurement timestamp or sample size.

Proposed shape:

```json
{
  "engine_id": "ecuador-ligapro",
  "league_id": "ecuador-ligapro",
  "metrics": {
    "matches_tracked": { "value": null, "as_of": null },
    "matches_analyzed": { "value": null, "as_of": null },
    "lambda_average": { "value": null, "sample_size": 0, "as_of": null }
  }
}
```

The metric list is provisional. Final metric definitions, units, rounding and calculation windows must be agreed before frontend implementation. Do not display placeholder nulls as live statistics.

## 6. Match model

Minimum shared fields:

```json
{
  "match_id": "source-or-platform-match-id",
  "engine_id": "ecuador-ligapro",
  "league_id": "ecuador-ligapro",
  "kickoff_at": "2026-01-01T18:00:00Z",
  "status": "scheduled",
  "home_team": { "id": "home-id", "name": "Home team" },
  "away_team": { "id": "away-id", "name": "Away team" },
  "score": { "home": null, "away": null },
  "lambda": {
    "home": null,
    "away": null,
    "total": null
  },
  "analysis_status": "pending",
  "updated_at": "2026-01-01T12:00:00Z"
}
```

Match status and analysis status are separate concepts. Initial match status values: `scheduled`, `live`, `halftime`, `finished`, `postponed`, `cancelled`, `unknown`. Initial analysis status values: `pending`, `processing`, `complete`, `unavailable`, `error`.

The exact source IDs, kickoff semantics, score availability and Lambda definitions must be validated against the existing data before implementation.

## 7. Trend and activity models

The trend endpoint returns timestamped, ordered observations for the chart. The aggregation interval and historical window must be explicit in the response; the frontend must not infer them.

The activity endpoint returns recent, engine-scoped events suitable for the dashboard activity panel. Each item includes a stable event ID, timestamp, severity/category and display-safe message. It must not expose secrets, SQL statements or internal credentials.

## 8. Live events

The event stream should use a transport that works with the Vultr deployment and the frontend. Server-Sent Events (SSE) is the initial candidate for one-way dashboard updates; confirm operational constraints before choosing it.

Every event should include:
- `event_id`
- `engine_id`
- `event_type`
- `occurred_at`
- `payload`

Events must be scoped to one engine so dashboards cannot accidentally mix leagues.

## 9. Frontend mapping requirement

Before building a dashboard widget, record:
1. the Figma component/widget name;
2. the API endpoint;
3. the exact JSON field;
4. its unit and formatting;
5. loading, empty, stale and error states.

The frontend must visibly distinguish live data, stale data, unavailable data and demo/sample data.

## 10. Compatibility rules

- Additive optional fields may be introduced without breaking existing clients.
- Do not silently rename or change the meaning of existing fields.
- Breaking changes require a new API version.
- Every engine must satisfy the same shared response contract.
- League-specific details belong in a documented engine-specific extension, not by changing common field meanings.

## 11. Open decisions before implementation

- Backend language and framework, selected after inspecting the current server and repository.
- Exact Lambda definitions and metric set for each league.
- PostgreSQL source tables and columns, verified using read-only inspection.
- Live event transport and refresh cadence.
- Authentication and external exposure requirements for the dashboard API.
- Exact Figma widget-to-field mapping.
