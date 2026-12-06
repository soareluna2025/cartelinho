# Major League Soccer (MLS) Dashboard — API Mapping

**Engine ID:** `mls-usa`  
**League ID:** `mls`  
**Country:** USA  
**API contract:** `API_CONTRACT.md`  
**Status:** separate MLS research mapping only; MLS is not the first selected engine and has no active dashboard implementation.

This document records a possible future mapping for isolated MLS research. It does not alter the approved implementation order: Ecuador LigaPro first, then its LIVE dashboard, then Italy Serie A. It does not claim that any metric, fixture, model output or live service is currently available.

## Dashboard widget mapping

| Dashboard widget | API endpoint | Fields / behavior |
|---|---|---|
| League header | `GET /api/v1/engines/mls-usa` | `display_name`, `league_id`, country |
| LIVE / DEMO / STALE indicator | `GET /api/v1/engines/mls-usa/status` | Engine status, source status, last update and agreed freshness threshold |
| Matches KPI | `GET /api/v1/engines/mls-usa/overview` | `metrics.matches_tracked.value`, only after definition |
| Lambda KPI | `GET /api/v1/engines/mls-usa/overview` | `metrics.lambda_average.value`, sample size and as-of time, only after Lambda definition is approved |
| Model status | `GET /api/v1/engines/mls-usa/status` | `status`, `last_updated_at`, `data_source_status`, `last_error` |
| Lambda trend | `GET /api/v1/engines/mls-usa/trend` | Ordered observations with explicit aggregation interval and historical window |
| Match list | `GET /api/v1/engines/mls-usa/matches` | Stable match ID, kickoff, teams, score, Lambda outputs and analysis status |
| Match detail | `GET /api/v1/engines/mls-usa/matches/{match_id}` | Full verified analysis for one MLS match |
| Activity feed | `GET /api/v1/engines/mls-usa/activity` | Recent timestamped activity scoped to MLS |

The paths above are the planned versioned API paths. They are not yet implemented except for the separate unversioned `GET /health` foundation check.

## MLS-specific decisions required

Before implementing match ingestion or calculations, establish from actual available data:
- which MLS season(s) are in scope;
- regular season versus playoffs and other competition inclusion rules;
- stable source fixture/team identifiers;
- timezone and kickoff timestamp semantics;
- match status and final-score availability;
- historical sample size and data completeness;
- the exact definition, units, precision and validation method for each Lambda value.

Do not infer these from Figma placeholders or assume all competitions are interchangeable.

## Required UI states

Every data-driven widget must support:
- **Loading:** skeleton or progress state while the request is pending.
- **Live:** current data returned by the MLS engine and within the agreed freshness threshold.
- **Stale:** last successful data shown with its timestamp and a visible stale marker.
- **Empty:** no qualifying records exist; show an explicit empty state.
- **Unavailable/error:** data cannot currently be loaded; do not substitute demo numbers.
- **Demo:** sample values are allowed only when visibly labeled DEMO and never presented as live results.

## Data integrity and display rules

- Every request is scoped to `mls-usa`; no other league's records may be mixed into MLS responses.
- Missing values remain null and are not rendered as zero.
- Lambda precision, units, aggregation windows and sample sizes must be documented before display.
- Accuracy remains hidden or marked “not validated” until its evaluation method, sample and time window are documented.
- Dashboard data must come from the Lambda API; the frontend must never connect directly to PostgreSQL.
- No fabricated fixtures, scores, model outputs or activity events may be shown as live.

## Figma status

The existing Figma file and mobile frame are for Ecuador LigaPro. Do not relabel or repurpose them as an MLS dashboard.
