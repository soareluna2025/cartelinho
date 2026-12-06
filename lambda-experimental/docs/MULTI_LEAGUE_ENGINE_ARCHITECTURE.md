# Lambda Experimental — Architecture

**Status:** shared platform foundation retained; MLS engine implementation in progress  
**Deployment target:** Vultr, under `/opt/lambda-experimental`  
**First selected engine:** `mls-usa` — Major League Soccer  
**Expansion target:** up to 200 independent competition engines, added sequentially

## 1. Product boundary

Lambda Experimental is a standalone multi-league football analysis platform. It
is not part of AlohaScan and must not modify, interrupt or depend on AlohaScan's
runtime.

The platform has one shared core and isolated competition engines. The shared
core is built once: common contracts, engine registry, read-only data access,
validation interfaces, orchestration, monitoring and dashboard delivery.
Each competition engine owns its source integrations, data-quality rules,
feature preparation, model parameters, calculations, validation and outputs.

**Delivery order:** complete MLS end to end first. Only after MLS passes data,
model, chronological backtest and dashboard validation should the next
competition be selected and implemented as its own engine. A change in league
order is a registry/configuration decision, not a reason to reconstruct the
shared foundation.

## 2. Data flow

For each competition:

Official competition/federation source → competition-specific adapter →
canonical validated data → independent engine → Lambda API → dashboard.

Where approved historical data is available:

PostgreSQL (SELECT-only) → read-only adapter → canonical validated data.

Sources are reconciled using stable identifiers where possible, otherwise
carefully validated combinations of competition, season, kickoff, teams and
score. Conflicts retain provenance and are not silently overwritten.

API-Football feeds AlohaScan's existing database; it is not Lambda's internal
API and is not automatically the official authority for every competition.
Lambda must not change AlohaScan's provider ingestion or database.

## 3. MLS-first source and collection policy

The repository contains an offline MLS recovery normalizer. It consumes
previously archived evidence and preserves source provenance; it does not
connect to PostgreSQL or external APIs.

A narrow standalone API-Football collector was separately approved for MLS
only, engine ID `mls-usa`, provider league ID `253`. No other competition may
use direct API-Football collection without separate explicit approval.

- Keep collector code, configuration, logs and data inside
  `/opt/lambda-experimental`; never read or reuse AlohaScan credentials or
  configuration.
- Preserve raw responses, endpoint/parameters, retrieval timestamps and
  normalized records with provenance.
- Restrict requests to MLS and explicitly approved seasons/endpoints.
- Add conservative pacing, quota monitoring, retries/backoff, pagination,
  resumability and duplicate protection before live collection.
- Never commit credentials or expose them to the frontend.
- Verify current subscription, terms, credential and remaining quota before
  any live request. Last known Mega subscription ended 2026-11-27; do not
  assume access is active.
- Until access is verified, use only archived data and offline fixtures.

The existing AlohaScan PostgreSQL archive is a separate read-only historical
and reconciliation source. No AlohaScan write, schema change, ingestion
change, process change or deployment change is authorized.

## 4. Official-source-first policy

For every competition, investigate the organizer, league or federation's
official API, data feed, match centre and published records. Document ownership,
coverage, identifiers, seasons, competition phases, scores, statistics,
authentication, terms, rate limits, update cadence and gaps. If official
coverage is insufficient, use documented secondary sources where permitted.

For MLS, establish the exact seasons and phases represented in the existing
recovery artifacts and historical archive before defining the model dataset.
Do not assume the artifacts are complete or current.

## 5. Shared platform and isolated engines

### Shared platform — build once

- Engine registry and activation state.
- Stable API contracts and canonical schemas.
- Source-adapter interfaces and field-level provenance.
- Read-only database access.
- Validation, deduplication and reconciliation utilities.
- Orchestration only for engines explicitly activated by the user.
- Health, freshness, error and activity monitoring.
- Dashboard shell and reusable components.
- Common evaluation tooling and audit logs.

### Each competition engine owns

- Competition identity, season calendar and format.
- Source connectors and field mapping.
- Regular-season, playoff, group and knockout rules.
- Team identity mapping.
- League-specific data-quality checks.
- Feature preparation and training/calibration windows.
- Independent model parameters and Lambda calculations.
- Backtesting, calibration and performance monitoring.
- Engine-specific dashboard metrics and outputs.

Shared utility code is permitted. Fitted model parameters and model outputs are
not shared across competitions by default. Cross-league pooling or transfer
learning requires a separate designed, tested and approved experiment.

## 6. Canonical data and provenance

Canonical entities include competition/season/phase, teams and aliases,
fixtures, kickoff, match status, regulation score, extra-time score,
penalty-shootout result and timestamped match/team statistics.

Every source field should retain source name/classification, endpoint or
document reference, source entity ID, retrieval timestamp, source event/update
timestamp, competition scope, validation state and conflict notes.

Missing values remain null/unknown, never zero. Actual goals remain separate
from xG and model estimates. Do not infer competition phases or identities
when evidence is insufficient.

## 7. Model quality and validation

The goal is the strongest reliable competition-specific estimate supported by
evidence, not a promised accuracy level.

Each engine must:
1. Validate source coverage, identities, chronology, statuses and scores.
2. Establish eligible historical targets and time-valid team histories.
3. Define home and away Lambda precisely, including units and meaning.
4. Build features available at the prediction cutoff.
5. Establish simple baselines before complex models.
6. Use chronological walk-forward/rolling-origin evaluation.
7. Prevent same-kickoff matches from informing one another.
8. Compare scoring and calibration, not hit rate alone.
9. Check performance by season, team, probability range and sample size.
10. retain model version, training cutoff, features and reproducible reports.
11. promote only changes with demonstrated out-of-sample benefit.

No accuracy claim without metric definition, sample, evaluation window,
prediction cutoff policy and reproducible result. No future leakage from
post-match statistics, final standings, late lineups or future fixtures.

## 8. API and dashboard boundary

The frontend consumes only the Lambda API; it never queries PostgreSQL or
third-party sources directly. Every request and event is engine-scoped.

Dashboard states distinguish LIVE, STALE, DEMO, UNAVAILABLE/ERROR and
NOT VALIDATED. Demo values must never be shown as live. Missing values remain
null.

The API registry now selects MLS first. Process health and registry metadata
are implemented; engine runtime remains stopped/unknown until real source and
model operations exist. Analytics endpoints are not claimed as implemented.

## 9. Data and operational safety

- PostgreSQL access is SELECT-only through the dedicated
  `cartelinho_reader` role.
- No INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, DDL, migrations, triggers,
  functions, schema or permission changes.
- Never write Lambda data into AlohaScan tables.
- Never use AlohaScan's write-capable role or credentials.
- No secrets in GitHub or frontend code.
- Do not modify `/root/scannerv2`, Aloha PM2 processes, Nginx, firewall or
  system services.
- No service start, deployment or public exposure without explicit approval.
- All project files remain under `lambda-experimental/` in Cartelinho.
- Termius commands must be single-line commands.

## 10. Implementation sequence

1. Stabilize the shared foundation and API contract; change it only for a
   demonstrated technical defect with tests.
2. Audit MLS source artifacts and read-only historical coverage.
3. Build the independent MLS data-quality and feature pipeline.
4. Define and implement MLS Lambda calculations and baselines.
5. Run chronological leakage-safe backtests and calibration.
6. Expose validated MLS results through the stable API.
7. Connect and validate the MLS dashboard using real API responses.
8. Freeze the shared foundation and add the next user-selected competition
   with its own isolated engine.
9. Repeat sequentially toward the 200-competition capacity target.

The project cycle for every change is mandatory:
**verify → implement → re-analyze → correct → apply**.
