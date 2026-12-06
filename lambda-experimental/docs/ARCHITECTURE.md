# Lambda Experimental — Architecture

**Status:** foundation specification; implementation is partial  
**Deployment target:** Vultr, under /opt/lambda-experimental  
**First selected engine:** mls-usa — Major League Soccer, USA  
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

MLS is the first engine and the MLS Stats API is the initial official-source candidate. Its actual coverage, especially for 2018–2023, must be verified. Regular Season and MLS Cup Playoffs remain separate competition phases.

## API-Football restriction and approved data flow

**Lambda Experimental must never make direct calls to API-Football.** The provider has clarified that its API access is intended for a single user; Lambda must not use that account/API as a data source, create its own API-Football integration, or fan out calls across league engines.

The existing AlohaScan integration already retrieves API-Football data and stores it in the shared PostgreSQL database. Lambda may consume only the specifically approved raw fields already present there, through the dedicated read-only role and SELECT-only access. This is reuse of the existing database archive, not permission for Lambda to call API-Football.

For additional or missing competition data, each engine should investigate the relevant official league, organizer or federation API/feed, subject to its own access terms and technical limits. Do not substitute direct API-Football calls.

The target serving architecture is:

`Existing API-Football ingestion → AlohaScan PostgreSQL → Lambda Experimental engines → Lambda Serving API → AlohaScan consumer`

The Lambda Serving API is a separate publication layer for independently calculated, validated and explicitly approved Lambda outputs. It may be designed before model completion, but only validated/released outputs may be exposed as production results. AlohaScan must not consume it until the user separately approves that integration. No Aloha code, process, configuration or database write is authorized by this design.

Long-term capacity target: up to approximately 200 independent competition engines, added only when the user explicitly selects each competition. This is a roadmap target, not a claim that 200 engines exist or that their models are already validated.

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

The currently verified backend is a minimal FastAPI application with GET /health. No official MLS connector, database adapter, league model, versioned API or dashboard connection has been implemented. The detailed design, data categories, provenance contract, validation lifecycle, repository layout and implementation sequence are specified in [MULTI_LEAGUE_ENGINE_ARCHITECTURE.md](MULTI_LEAGUE_ENGINE_ARCHITECTURE.md).

## Implementation order

1. Verify official-source access and MLS season coverage.
2. Reconcile official MLS records with the approved read-only PostgreSQL archive.
3. Complete the MLS competition-phase and data-quality audit.
4. Define and backtest the independent MLS Lambda model.
5. Implement the MLS source adapter, canonical mapping and engine.
6. Connect the MLS dashboard using real API responses.
7. Add another league only after explicit user selection.
