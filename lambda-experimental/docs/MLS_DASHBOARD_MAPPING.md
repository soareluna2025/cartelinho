# Major League Soccer (MLS) Dashboard — API Mapping

**Engine ID:** `mls-usa`  
**League:** Major League Soccer  
**Country:** USA  
**API contract:** `API_CONTRACT.md`  
**Status:** first selected engine; dashboard endpoints and model outputs pending validation

## Dashboard widget mapping

| Dashboard widget | API endpoint | Fields / behavior |
|---|---|---|
| League header | `GET /api/v1/engines/mls-usa` | `display_name`, `league_id`, country |
| LIVE / STALE / STOPPED indicator | `GET /api/v1/engines/mls-usa/status` | Engine status, source status, last update |
| Matches KPI | `GET /api/v1/engines/mls-usa/overview` | `metrics.matches_tracked.value`, only after definition |
| Lambda KPI | `GET /api/v1/engines/mls-usa/overview` | Home/away/total Lambda, sample size and as-of time after model validation |
| Model status | `GET /api/v1/engines/mls-usa/status` | `status`, `last_updated_at`, `data_source_status`, `last_error` |
| Lambda trend | `GET /api/v1/engines/mls-usa/trend` | Ordered observations with explicit interval/window |
| Match list | `GET /api/v1/engines/mls-usa/matches` | Stable match ID, kickoff, teams, score, Lambda and analysis state |
| Match detail | `GET /api/v1/engines/mls-usa/matches/{match_id}` | Full validated MLS analysis |
| Activity feed | `GET /api/v1/engines/mls-usa/activity` | Timestamped activity scoped to MLS |

Only process health, engine registry, metadata and stopped/unknown status are
currently implemented. The analytics paths above are planned, not operational.

## MLS data audit requirements

Before modelling, establish:
- season and competition phase coverage (regular season/playoffs);
- stable source fixture/team identities;
- kickoff timestamp and timezone semantics;
- match status and final-score availability;
- historical sample size, duplication and missingness;
- xG availability and field-level source provenance;
- source agreement/conflicts and home/away orientation;
- feature availability at each historical prediction cutoff.

Existing recovery validation checks ASA game/xG linkage, final-score agreement
against the read-only fixture-history reference, orientation, numeric finite
non-negative xG values, partial pairs and duplicate target fixture IDs. These
checks do not by themselves establish complete MLS season coverage or a
validated predictive model.

## Required UI states

- **LIVE:** current source and engine data within documented freshness limits.
- **STALE:** last successful data with timestamp and stale marker.
- **STOPPED/UNAVAILABLE:** no active runtime or no source data; never invent metrics.
- **ERROR:** source/engine failure with safe display message.
- **NOT VALIDATED:** model output exists but has not passed release validation.
- **DEMO:** sample data only when explicitly and visibly labelled DEMO.

Missing values remain null. Accuracy remains hidden or marked not validated
until evaluation method, sample and time window are documented.

## Competition isolation

Every response is scoped to `mls-usa`. No other league's fixtures, features,
parameters or model outputs may be mixed into MLS. The next competition will
receive its own engine only after MLS is validated.

## Figma

The existing Figma file contains an Ecuador LigaPro design. It is not to be
relabeled as MLS. Build or adapt the MLS dashboard only in a distinct MLS
design/artifact, preserving the shared component system where appropriate.
