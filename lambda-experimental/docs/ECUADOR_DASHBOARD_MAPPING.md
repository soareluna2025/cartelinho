# Ecuador LigaPro Dashboard — API Mapping

**Design source:** Figma frame `5:54`, “Lambda Dashboard — iPhone”  
**API contract:** `API_CONTRACT.md`  
**Status:** Ecuador is the first selected engine. Initial registry/metadata/status API routes are implemented; match analytics and live dashboard connection remain pending.

This document binds the current mobile dashboard widgets to the shared API. The same field conventions will be reused by future league dashboards.

## Widget-to-API map

| Figma widget | API endpoint | Fields / behavior |
|---|---|---|
| Header league label | `GET /api/v1/engines/ecuador-ligapro` | `display_name`, `league_id` |
| DEMO / LIVE indicator | `GET /api/v1/engines/ecuador-ligapro/status` | Display LIVE only when the engine is running and data freshness is within the agreed threshold; otherwise show degraded, stopped, stale or demo state |
| Matches KPI | `GET /api/v1/engines/ecuador-ligapro/overview` | `metrics.matches_tracked.value` |
| Lambda KPI | `GET /engines/ecuador-ligapro/overview` | `metrics.lambda_average.value`, with sample size and as-of time |
| Model status card | `GET /engines/ecuador-ligapro/status` | `status`, `last_updated_at`, `data_source_status`, `last_error` |
| Lambda trend chart | `GET /api/v1/engines/ecuador-ligapro/trend` | Ordered time-series observations, explicit interval and window |
| Matches list | `GET /api/v1/engines/ecuador-ligapro/matches` | Match identity, kickoff, teams, score, Lambda values and analysis status |
| Activity feed | `GET /api/v1/engines/ecuador-ligapro/activity` | Recent timestamped engine activity |
| Bottom navigation | Frontend routes | Overview, Matches, Model and History are frontend navigation states; no database access from the client |

## Required UI states

Every data-driven widget must support:
- **Loading:** skeleton or progress state while the request is pending.
- **Live:** current data returned by the correct engine.
- **Stale:** last successful data is shown with its timestamp and a visible stale marker.
- **Empty:** no qualifying records exist; show an explicit empty state.
- **Unavailable/error:** show that the data cannot currently be loaded; do not substitute demo numbers.
- **Demo:** sample values are allowed only when visibly labeled DEMO and never presented as live results.

## Data integrity and display rules

- Every request is scoped to `ecuador-ligapro`; the frontend must never mix records from different engines.
- Lambda values are numeric and retain their agreed precision; the final calculation definition and rounding are still open.
- A missing value remains unavailable/null; it must not be rendered as zero.
- Match kickoff and activity timestamps are formatted from ISO 8601 UTC using the user's selected display timezone.
- Accuracy must remain hidden or explicitly “not validated” until a documented validation method, sample and evaluation window exist.
- The demo values currently visible in Figma (including the KPI counts, Lambda values, chart bars and sample fixtures) are placeholders, not observed results.

## Implemented API foundation

The current FastAPI application implements `GET /health`, `GET /api/v1/engines`, `GET /api/v1/engines/ecuador-ligapro` and `GET /api/v1/engines/ecuador-ligapro/status`. The engine is reported as stopped and its data source as unknown until real Ecuador data ingestion and model execution are implemented. The remaining widget endpoints below are planned, not live.

## Backend acceptance checklist

- [ ] Every widget above has a matching endpoint and documented response schema.
- [ ] The API identifies the engine and league on engine-specific responses.
- [ ] Status includes source connectivity and freshness information.
- [ ] Trend points include timestamps and aggregation metadata.
- [ ] Match records expose a stable match ID and distinct match/analysis statuses.
- [ ] Activity messages are safe for display and contain no secrets or raw SQL.
- [ ] Empty, stale and error states can be distinguished from valid zero values.
- [ ] All PostgreSQL access remains SELECT-only.
- [ ] The mobile dashboard is tested against the actual API response, not hand-entered demo values.
