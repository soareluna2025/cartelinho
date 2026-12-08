# Lambda Experimental — API Contract

**Version:** v1 draft  
**Status:** foundation endpoints implemented; Lambda calculation and learning endpoints pending  
**First selected engine:** `mls-usa` — Major League Soccer

This API exposes competition-specific Lambda calculation engines and their
continuous-learning process. It is not an API for tips, odds, selections or
match predictions. The frontend consumes this API only.

## 1. Conventions

- Base path: `/api/v1`
- Content type: `application/json`
- Timestamps: ISO 8601 UTC strings.
- Engine identifiers: stable lowercase slugs.
- Missing/unavailable values: `null`, never fabricated zeroes.
- Responses use the `data/meta/error` envelope.
- Every engine-specific payload identifies its engine and competition.
- Every calculated Lambda value identifies its formula/version, observation
  time, input-data snapshot and calculation run.

## 2. First selected engine

| Engine ID | Competition | Country |
|---|---|---|
| `mls-usa` | Major League Soccer | USA |

MLS is the first laboratory. It is not the final purpose of the platform.
Other competitions are added sequentially only after the current engine and
its learning process are validated and the next competition is selected.

## 3. Implemented endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Process health only |
| GET | `/api/v1/mls/sources/asa/status?season=2026` | ASA connectivity and MLS xG coverage |
| GET | `/api/v1/mls/sources/asa/games?season=2026` | ASA MLS games |
| GET | `/api/v1/mls/sources/asa/games/xgoals?season=2026` | ASA match-level xG |
| GET | `/api/v1/mls/sources/asa/teams/xgoals?season=2026` | ASA team-level xG |
| GET | `/api/v1/mls/sources/asa/players/xgoals?season=2026` | ASA player-level xG |
| GET | `/api/v1/mls/sources/asa/games/{game_id}/shots` | ASA shot-level records for one ASA game ID |
| GET | `/api/v1/mls/sources/asa/reconciliation?season=2026&tolerance_minutes=15` | Read-only ASA-to-PostgreSQL match reconciliation plus same-denominator ASA/Elefant xG coverage, overlap, freshness and reconciliation-quality report |
| GET | `/api/v1/engines` | List registered engines |
| GET | `/api/v1/engines/{engine_id}` | Engine metadata |
| GET | `/api/v1/engines/{engine_id}/status` | Engine and source status |

The current MLS engine status remains stopped/not implemented until a real
calculation and learning process exists. Process health does not imply that
an engine has calculated Lambda or learned.

## 4. Planned Lambda and learning endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/engines/{engine_id}/overview` | Current engine state and validated summary |
| GET | `/api/v1/engines/{engine_id}/lambda` | Latest `lambda_home`, `lambda_away`, `lambda_total` calculations |
| GET | `/api/v1/engines/{engine_id}/lambda/history` | Historical Lambda values and calculation versions |
| GET | `/api/v1/engines/{engine_id}/learning/runs` | Daily learning-run history |
| GET | `/api/v1/engines/{engine_id}/learning/runs/{run_id}` | Full learning-run details |
| GET | `/api/v1/engines/{engine_id}/versions` | Active and candidate formula/parameter versions |
| GET | `/api/v1/engines/{engine_id}/experiments` | Experiment definitions and measured outcomes |
| GET | `/api/v1/engines/{engine_id}/activity` | Engine-scoped activity and errors |
| GET | `/api/v1/engines/{engine_id}/sources` | Source freshness, coverage and validation |

These endpoints are planned, not implemented. They must not return invented
or placeholder metrics as if they were real.

## 5. Lambda calculation record

A calculation record must include, at minimum:

- `engine_id` and competition/season scope;
- match or observation identity;
- `lambda_home`, `lambda_away` and `lambda_total`;
- documented units and mathematical meaning;
- formula identifier and version;
- parameter-set identifier and version;
- input-data snapshot identifier and cutoff timestamp;
- calculation timestamp and validation state.

The exact mathematical definition and inputs of Lambda must be approved and
documented before real calculation values are produced. External statistics
such as xG remain distinct fields and must never be silently relabelled Lambda.

## 6. Learning-run record

Every learning run must record:

- engine and competition scope;
- start/end time and status;
- immutable data snapshot and temporal cutoff;
- previous active version and candidate version;
- formula/code version and parameter changes;
- experiment hypothesis and evaluation method;
- measured comparison, sample size and limitations;
- outcome: promoted, rejected, unchanged or failed;
- explicit reason and reproducibility references.

A run may validly conclude that no improvement is justified. Candidate
versions cannot be promoted merely because a scheduled run completed.

## 7. Status and data rules

Engine status, source status, calculation status and learning status are
separate fields. A healthy API process does not mean sources are connected,
Lambda has been calculated, or learning has occurred.

The frontend distinguishes LIVE, STALE, STOPPED, UNAVAILABLE, ERROR and
NOT VALIDATED. Demo data, if ever used for layout development, must be
explicitly labelled DEMO and never mixed with live values.

## 8. Competition isolation

Every endpoint is scoped to one engine. Each competition owns its data,
Lambda definition, features, parameters, experiments, versions, learning
history and evaluation. Shared code may provide common interfaces and tools,
but fitted parameters and learning datasets are not shared by default.

## 9. Data and operational safety

- PostgreSQL access is SELECT-only through the dedicated
  `cartelinho_reader` role.
- No write to AlohaScan tables or schema.
- The API opens no database connection during import/startup.
- No secrets in repository or frontend.
- No deployment, service start or public exposure without separate approval.


## 10. ASA MLS source adapter

The MLS backend exposes a read-only adapter for the public American Soccer Analysis API. It performs no network request during application startup and requires no API key. Requests are allow-listed, time-limited, and response-size limited.

ASA payloads remain separate from PostgreSQL fixtures and from Lambda values. The adapter returns the original source payload alongside a convenience list of records, source URL, retrieval context, attribution and license. The frontend shows the ASA connection/coverage state and attribution.

**License and attribution:** ASA states that data returned by its API is licensed under CC BY-SA 4.0. Lambda must preserve the ASA attribution and comply with the license's share-alike requirements for adapted material. Source data must not be presented as Lambda's own model output.

The source status endpoint compares ASA game IDs with ASA game-xG IDs only. The separate reconciliation endpoint compares ASA games against `fixtures_history` and `fixtures` using an explicit 30-team name mapping and UTC-normalized kickoff timestamps. It also compares ASA game xG with Elefant `match_stats` xG on the same denominator of completed MLS fixtures, reports complete/partial/missing coverage, duplicate or invalid values, source retrieval timestamps, score-reconciliation quality and cross-source value differences. A source-priority decision remains explicitly undetermined until coverage, freshness, match identity and provider methodology have all been reviewed; no xG fallback or source promotion occurs from this report alone. It first applies the configured kickoff tolerance. Outside that window, it accepts only a unique final PostgreSQL record with an identical ASA score within a 180-minute ceiling; collisions are marked ambiguous. A unique non-final schedule row may be associated within 60 minutes, but is reported only as synchronization lag and never as a confirmed score match. Score conflicts are counted only when both records are final. No external xG is added to the Lambda engine until full-season reconciliation is validated.

Source priority is assigned per data category/field, not globally to one provider. For every overlapping category, compare both providers on the same eligible fixture/player/team denominator and report completeness, partial/missing values, invalid values, duplicates, identity reconciliation, freshness and provenance. Review the providers' metric definitions before treating values as equivalent. Only after that audit is a primary source selected; the secondary source may then fill genuinely missing or invalid primary values under explicit identity and quality checks. Until the decision is recorded, no automatic fallback or source promotion is allowed.

Current implementation scope: source connectivity, source payload retrieval, attribution, an on-dashboard source status card and a read-only PostgreSQL reconciliation report. Persistent ingestion and use of ASA xG as a model feature remain pending validation.
