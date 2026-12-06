# Lambda Experimental — Architecture

**Status:** foundation specification; implementation is partial  
**Deployment target:** Vultr, under /opt/lambda-experimental  
**First selected engine:** ecuador-ligapro — Ecuador LigaPro  
**Second selected engine:** italy-serie-a — Italy Serie A  
**Future leagues:** added only when explicitly selected by the user

## 1. Product boundary

Lambda Experimental is a standalone, multi-league football analysis platform. It is not part of AlohaScan and must not modify, interrupt or depend on AlohaScan's runtime.

The platform has one shared core and a collection of isolated league engines. Each competition engine owns its source integrations, data-quality rules, feature preparation, model parameters, calculations, validation and outputs. The shared core provides common contracts, engine registration, orchestration, monitoring and dashboard delivery.

The user decides which league is processed next. The platform must not automatically select or activate new leagues.

## 2. High-level data flow

For each league, the preferred flow is:

Official competition/federation source → league-specific source adapter → canonical validated match data → league engine → Lambda API → dashboard

Where an approved read-only historical database is available, the engine may also consume its raw historical results and raw match/team statistics:

PostgreSQL (SELECT-only) → read-only database adapter → canonical validated match data

Official sources and database archives are reconciled using stable fixture identifiers where possible, otherwise using carefully validated combinations of competition, season, kickoff, teams and score. Conflicts are recorded with provenance and are not silently overwritten.

**Important boundary:** API-Football is the existing external provider that feeds AlohaScan's database. It is not the Lambda internal API and it is not automatically the official authority for every competition. Lambda's internal API serves the dashboard. Lambda must not change AlohaScan's provider ingestion or database.

## 2A. API-Football access — explicit MLS-only exception

This narrow MLS-only collector exception is a separate research task. It does not select MLS as the first platform engine, does not alter the Ecuador-first delivery sequence, and does not connect MLS data to the Ecuador dashboard.

The default rule is that Lambda Experimental does not call API-Football directly. The user explicitly approved a narrow exception on 2026-12-06:

- A standalone collector may call API-Football **only for MLS**, engine ID `mls-usa`, API-Football league ID `253`.
- No other league or engine may call API-Football unless the user separately approves that competition.
- The collector, code, configuration, logs and data must remain isolated under `/opt/lambda-experimental`. It must not read, copy, modify or depend on AlohaScan's API key, `.env`, code, deployment or runtime.
- Dedicated initial data location: `/opt/lambda-experimental/data/mls-usa/`. Preserve raw source responses, endpoint/parameters, retrieval timestamps and normalized records with provenance.
- Restrict every request to MLS and approved seasons/endpoints. Add quota/rate-limit monitoring, conservative pacing, retry/backoff, pagination, resumability and duplicate protection.
- Never commit credentials to GitHub or expose them to the frontend. Use a separate Lambda-only secret/configuration file.
- This exception does not authorize any AlohaScan change, any write to the shared PostgreSQL database, or any change to PM2, Nginx, firewall or system services.
- Before live requests, verify current subscription status, API terms/allowed usage, rate limits and remaining quota. Last known subscription status was Mega through 2026-11-27; this is expired relative to the 2026-12-06 decision date and must be rechecked. Do not assume it remains active.
- Until current access and credential provisioning are confirmed, build/test only against mock or previously saved responses; do not make live API-Football requests.

The existing AlohaScan-fed PostgreSQL archive remains a separate read-only historical/reconciliation source. The approved MLS collector is a separate acquisition path, not an extension or modification of AlohaScan's ingestion.

Data flow for the approved exception:

`API-Football (MLS only) → isolated MLS raw archive → separate MLS recovery/audit artifacts (not connected to the Ecuador serving API)`

The selected Ecuador serving architecture is:

`AlohaScan PostgreSQL (SELECT-only) → Ecuador LigaPro adapter → independent Ecuador engine → Lambda API → Ecuador dashboard`

Serving API outputs must be independently calculated, documented, validated and explicitly approved before release. AlohaScan must not consume that API until the user separately approves integration. No Aloha code, configuration, process or database change is authorized.

## 3. Official-source-first policy

For every competition, investigate whether its organizer, league or responsible federation publishes an official API, data feed or machine-readable schedule/results service.

Source preference:
1. Official competition/league/federation API or data feed.
2. Official competition website, official match centre, downloadable official records or official media/technical documents.
3. Approved secondary data provider for fields or seasons missing from official sources.
4. Existing PostgreSQL archive, read-only, as an additional historical source and reconciliation target.

An official API is preferred, not assumed to exist. Before adopting one, document:
- operator/owner and official status;
- base URL and endpoint coverage;
- competitions and seasons available;
- match identifiers and stable team identifiers;
- regular-season, group, cup, playoff and knockout phase metadata;
- scores, extra time and penalty shoot-outs as separate fields;
- team/competition logos and other metadata;
- statistics coverage and historical depth;
- authentication, terms of use, rate limits, pagination and update cadence;
- known gaps, outages and fields not supplied.

Do not bypass authentication, access controls, rate limits or terms. If there is no suitable official API, use the official website or published records where permitted and document a secondary source for the remaining gaps.

### Ecuador LigaPro as the first source integration

Ecuador LigaPro is the first selected engine. Begin with the existing AlohaScan PostgreSQL archive through the dedicated SELECT-only reader role, as already agreed. Inspect the actual available seasons, fixtures, results and match/team statistics without changing tables, permissions, ingestion or AlohaScan code. In parallel, document official Ecuadorian league/federation sources and identify coverage gaps. Lambda must not call API-Football directly for Ecuador unless the user separately authorizes that access. Preserve competition stage/phase and source provenance; do not assume completeness or fabricate missing values.

## 4. Shared platform and isolated league engines

### Shared platform responsibilities

- Engine registry and activation state.
- Common API contracts and canonical data schemas.
- Source-adapter interfaces and source provenance.
- Read-only data access services.
- Validation, deduplication and reconciliation framework.
- Scheduling/orchestration only for engines explicitly activated by the user.
- Health, freshness, error and activity monitoring.
- Dashboard shell, navigation and common components.
- Common evaluation tooling and audit logs.

### Responsibilities owned by each league engine

- League/competition identity, season calendar and competition format.
- Source connectors and field mapping for that competition.
- Rules for regular season, playoffs, groups and knockout stages.
- Team identity mapping and team/league logos.
- League-specific data-quality checks and feature availability.
- Training/calibration windows and model parameters.
- Lambda calculations and match-level outputs.
- Historical backtesting, calibration and performance monitoring.
- Engine-specific dashboard metrics and status.

One engine must not read another engine's model outputs or reuse its fitted parameters by default. Shared utility code is allowed, but each engine must have its own fitted model, validation and configuration. Cross-league pooling or transfer learning is prohibited unless explicitly designed, tested and approved as a separate experiment.

## 5. Canonical data contract and provenance

All source adapters should map source-specific responses into a shared canonical schema while retaining the original source identifiers and provenance.

Minimum entities:
- Competition and season.
- Competition phase, stage, round, group and series.
- Team and team identity aliases.
- Fixture/match and kickoff timestamp.
- Match status and result.
- Regulation-time score, extra-time score and penalty shoot-out result as distinct concepts.
- Team/match statistics, each with its own availability and source.
- Logo and image references, with source and retrieval timestamp.

Every ingested field should retain, where practical:
- source name and official/secondary classification;
- source endpoint or document reference;
- source entity ID;
- retrieval/observation timestamp;
- source event timestamp or last-updated timestamp;
- season and competition scope;
- validation state and any conflict note.

Never infer missing competition phases from dates, teams, fixture sequence or assumed playoff formats when official evidence is available. If classification cannot be established, use an explicit unknown/needs-review state.

Missing data remains null/unknown, not zero. Do not treat unavailable xG, shots or other metrics as zero. Keep actual goals separate from xG and all other model estimates.

## 6. Data categories to investigate for each league

Collect the richest useful dataset that is legally and technically available, while recording coverage rather than assuming completeness.

| Category | Examples | Intended use |
|---|---|---|
| Competition structure | seasons, phases, rounds, groups, playoff series | Correct fixture scope and context |
| Fixtures/results | kickoff, status, regulation score, extra time, penalties | Targets, schedule and validation |
| Teams | IDs, aliases, venue, league/team logos | Identity resolution and dashboard |
| Squad/personnel | players, roster, transfers, coaches | Contextual features when time-valid |
| Match statistics | shots, shots on target, possession, corners, fouls, cards | Candidate explanatory features |
| Chance quality | xG, xGA, big chances, expected threat if available | Candidate performance features |
| Team performance | home/away splits, goals for/against, clean sheets | Features computed without future leakage |
| Availability/context | injuries, suspensions, lineups, rest days, travel | Contextual features if timestamped reliably |
| Market data | odds or market prices, if separately approved | Optional benchmark only; not a substitute for the independent model |

For every category, measure season-by-season and team-by-team coverage, missingness, consistency and source reliability. Prefer features available at prediction time. Do not include post-match or future information in a pre-match prediction.

## 7. Lambda model quality and validation

The goal is the strongest reliable league-specific Lambda estimate supported by evidence, not the largest possible number of input fields and not a promised accuracy level.

Each engine should follow this lifecycle:
1. Validate source coverage, identities, chronology, statuses and scores.
2. Build clean historical match targets and time-valid team histories.
3. Define separate home and away scoring expectations (Lambda) and document units/meaning.
4. Build candidate features from information available before kickoff.
5. Establish simple baselines before introducing complex models.
6. Evaluate chronologically with walk-forward or rolling-origin backtests.
7. For simultaneous kickoffs, prevent matches at the same timestamp from informing one another.
8. Compare candidate models using suitable scoring and calibration measures, not hit rate alone.
9. Check calibration, error by season/team/market range, sample size and drift.
10. Retain a model version, training cutoff, feature list, validation report and reproducible configuration for each released engine.
11. Promote a change only when it improves out-of-sample results without creating unacceptable calibration or stability regressions.

Avoid data leakage from future fixtures, final standings, post-match statistics, late lineups or snapshots captured after the prediction cutoff. Any time-sensitive feature must have an auditable timestamp. Missing values must be handled explicitly.

Do not publish an accuracy claim without the metric definition, sample, evaluation period, cutoff policy and reproducible result. A larger dataset or more features do not automatically improve predictions.

## 8. API and dashboard boundary

The frontend consumes only the Lambda internal API. It never connects directly to PostgreSQL or official third-party sources.

The shared API exposes engine registry, metadata, health/status, overview, trends, activity, matches and match detail. League-specific details are represented through stable documented fields or explicit extension objects; frontend code must not depend on private database table names.

Each engine/dashboard must distinguish:
- LIVE: source data is current under its documented freshness threshold;
- STALE: last known data is displayed with its timestamp;
- DEMO: illustrative data only, clearly labeled;
- UNAVAILABLE/ERROR: source or engine cannot provide data;
- NOT VALIDATED: model output exists but has not passed the release validation requirements.

Never substitute demo values for unavailable live data. Unknown values remain null.

## 9. Proposed repository layout

    lambda-experimental/
      docs/
        ARCHITECTURE.md
        MULTI_LEAGUE_ENGINE_ARCHITECTURE.md
        API_CONTRACT.md
        MLS_DASHBOARD_MAPPING.md
      backend/
        platform/
          api/
          registry/
          contracts/
          sources/
          data/
          validation/
        engines/
          ecuador_ligapro/
            source/
            features/
            model/
            validation/
      frontend/
        app/
        components/
        dashboards/
          ecuador_ligapro/
      config/
        engines/
          ecuador_ligapro/
      tests/

This is a target layout, not a claim that all components exist. The currently verified backend has a FastAPI entrypoint with initial Ecuador engine registry/metadata/status endpoints. The SELECT-only PostgreSQL adapter, Ecuador source adapter, Ecuador Lambda model, analytics endpoints and dashboard connection are not implemented yet. The separate MLS recovery artifacts are not the first engine.

## 10. Database, secrets and AlohaScan safety

- Lambda reads the shared PostgreSQL database only through an explicitly read-only role.
- SELECT only. No INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, CREATE, ALTER, DROP, migration, trigger, function, schema or permission changes without the user's explicit approval of the exact change.
- Never use AlohaScan's write-capable database role for Lambda.
- Never write Lambda tables or results into Aloha's database.
- No credentials or tokens in GitHub or frontend code.
- Keep Lambda code and runtime under /opt/lambda-experimental.
- Do not modify /root/scannerv2, Aloha processes/PM2, Nginx, firewall or system services.
- Do not use broad process commands that could affect Aloha.
- No public exposure or proxy/firewall changes without an explicit approved plan.
- User operates Termius; every supplied shell command must be a single line.

## 11. Implementation order

1. Finalize the shared API contract and Ecuador Figma widget-to-field mapping.
2. Complete the shared platform skeleton and SELECT-only PostgreSQL adapter.
3. Audit Ecuador LigaPro source coverage and reconcile historical records without writing to AlohaScan.
4. Implement and validate the independent Ecuador LigaPro engine.
5. Connect the Ecuador LIVE dashboard using real API responses.
6. Implement Italy Serie A as the second independent engine.
7. Add further leagues only after explicit user selection.

The isolated MLS recovery/audit artifacts remain a separate research track and do not supersede this Ecuador-first order.

## 12. Non-goals

- No changes to AlohaScan.
- No writes to the shared Aloha PostgreSQL database.
- No assumption that every league has a usable official API.
- No automatic league selection.
- No mixing of league-specific fitted models by default.
- No fabricated data or unsupported accuracy claims.
- No claim that proposed connectors, endpoints or models are operational before implementation and verification.
