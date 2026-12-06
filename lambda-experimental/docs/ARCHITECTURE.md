# Lambda Experimental — Architecture

**Status:** foundation specification; implementation is partial  
**Deployment target:** Vultr, under /opt/lambda-experimental  
**First selected engine:** ecuador-ligapro — Ecuador LigaPro  
**Second selected engine:** italy-serie-a — Italy Serie A  
**Future leagues:** added only when explicitly selected by the user

## Purpose

Lambda Experimental is a standalone multi-league football analysis platform. It has one shared platform core and an independent engine for each selected competition.

The user decides which league is processed next. No league is automatically selected or activated.

## Core architecture

Official competition/federation source → league-specific source adapter → canonical validated data → independent league engine → Lambda internal API → dashboard.

Where approved historical data is available, a strictly read-only PostgreSQL adapter may supply raw match results and raw match/team statistics for reconciliation and model training.

### Shared platform

- Engine registry and activation state.
- Common API contracts and canonical data schemas.
- Source-adapter interfaces and source provenance.
- Read-only data access, validation and reconciliation.
- Health, freshness, error and activity monitoring.
- Dashboard shell and common components.

### Independent competition engine

Each engine owns its competition format, source connectors, team identity mapping, data-quality rules, feature preparation, model parameters, Lambda calculations, backtesting, calibration and performance monitoring.

Models and fitted parameters are not shared across leagues by default. Cross-league pooling or transfer learning requires a separately designed and validated experiment.

## Official-source-first rule

For every competition, investigate its official league, organizer or federation API/feed first. Verify access, terms, rate limits, endpoints, season coverage, competition phases, statistics and historical completeness before implementation.

If no suitable official API exists or it has gaps, use official websites and records where permitted, then documented secondary sources for remaining gaps. Preserve provenance and flag conflicts; do not silently overwrite source records.

Ecuador LigaPro is the first selected engine. Source reconnaissance must begin with the existing AlohaScan PostgreSQL archive through the dedicated SELECT-only reader, then document official league/federation sources and any gaps. Lambda must not independently call API-Football for Ecuador unless the user separately authorizes it.

## API-Football access — explicit MLS-only exception

The default rule remains that Lambda Experimental does not call API-Football directly. On 2026-12-06, the user explicitly approved a narrow exception:

- A separate collector may call API-Football **only for MLS**, canonical engine `mls-usa`, API-Football league ID `253`.
- This exception does not authorize API-Football calls for any other competition or engine. Every additional league requires a separate explicit decision.
- The collector must be isolated under `/opt/lambda-experimental`, with its own configuration and credential file. Never read, copy, alter or depend on AlohaScan's `.env`, API key configuration, code or runtime.
- Store MLS responses in a dedicated project-owned location, initially `/opt/lambda-experimental/data/mls-usa/`, retaining raw responses and retrieval timestamps alongside normalized data.
- Scope requests to MLS and explicitly selected seasons/endpoints. Implement rate-limit handling, quota monitoring, retries with backoff, deduplication and resumable collection. Do not fetch other leagues.
- No credentials in GitHub or frontend. The collector's key/configuration must be separate from AlohaScan's configuration.
- This exception does not authorize changes to AlohaScan, its API-Football integration, PM2, files, services, network configuration or PostgreSQL. It does not authorize writes to the shared PostgreSQL database.
- Before any live requests, verify that the user's API-Football subscription is currently active, the permitted usage/terms allow this separate collector, and the remaining quota/rate limits are sufficient. The last known subscription record was Mega through 2026-11-27; current status must be rechecked because that date has passed.
- Until subscription status and credential provisioning are confirmed, implementation may be designed and tested with fixtures/mock responses, but no API-Football requests are made.

The existing AlohaScan integration already stores API-Football data in the shared PostgreSQL database. Lambda may continue to read only specifically approved raw fields through the dedicated read-only role and SELECT-only access. The new MLS collector is an independently authorized, MLS-only data acquisition path; it is not permission to change Aloha's ingestion.

The separate MLS-only API-Football exception is a research/collection track, not the selected first league engine and not part of the Ecuador dashboard. Its data remains isolated in the MLS research archive. The Ecuador serving path is:

`AlohaScan PostgreSQL (SELECT-only) → Ecuador LigaPro adapter → independent Ecuador engine → Lambda API → Ecuador dashboard`

The API-Football MLS exception does not change this Ecuador-first implementation order. The Lambda Serving API publishes only independently calculated, validated and explicitly approved Lambda outputs. AlohaScan must not consume it until the user separately approves that integration. No Aloha code, process, configuration or database write is authorized by this design.

Long-term capacity target: up to approximately 200 independent competition engines, added only when the user explicitly selects each competition. The MLS-only API-Football exception does not extend to those future engines.

## Model-quality rule

The goal is the strongest reliable league-specific Lambda estimate supported by evidence, not the largest number of inputs or a promised accuracy level. Use time-valid pre-match features, chronological walk-forward backtesting, leakage controls, calibration checks and reproducible model versions. Matches with identical kickoff timestamps must not inform one another. Do not publish accuracy claims without a documented metric, sample, evaluation window and reproducible validation.

## Data and safety boundaries

- Frontend consumes only the Lambda internal API; it never queries PostgreSQL or external source APIs directly.
- Shared PostgreSQL access is SELECT-only. No writes or schema/permission changes without explicit approval.
- API-Football is the existing provider feeding AlohaScan's database; it is not Lambda's internal API and is not automatically the official authority for every competition.
- Do not modify /root/scannerv2, Aloha processes/PM2, Nginx, firewall or system services.
- Keep Lambda under /opt/lambda-experimental. No credentials in GitHub or frontend code.
- No public exposure or proxy/firewall changes without an explicit approved plan.
- User operates Termius; every supplied shell command must be a single line.

## Implementation status

The repository now contains a FastAPI application entrypoint with GET /health and initial versioned endpoints for the engine registry, engine metadata and engine status. The MLS audit router is mounted but remains manually triggered; importing the application opens no database connection and starts no background jobs. The engine is honestly reported as stopped with unknown source status until real collectors and model execution are implemented. The full overview, trend, activity, matches and match-detail API, official MLS connector, league model and dashboard connection remain unimplemented. The detailed design, data categories, provenance contract, validation lifecycle, repository layout and implementation sequence are specified in [MULTI_LEAGUE_ENGINE_ARCHITECTURE.md](MULTI_LEAGUE_ENGINE_ARCHITECTURE.md).

## Implementation order

1. Finalize the shared API contract and Ecuador Figma widget-to-field mapping.
2. Complete the shared platform skeleton and SELECT-only PostgreSQL adapter.
3. Audit Ecuador LigaPro source coverage and reconcile available historical records without writing to AlohaScan.
4. Implement and validate the independent Ecuador LigaPro engine.
5. Connect the Ecuador LIVE dashboard using real API responses.
6. Implement Italy Serie A as the second independent engine.
7. Add further leagues only after explicit user selection.

The isolated MLS recovery/audit artifacts remain a separate research track and do not supersede this Ecuador-first order.
