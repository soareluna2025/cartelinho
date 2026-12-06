# Lambda Experimental — Architecture

**Product:** independent competition-specific Lambda engines with continuous learning  
**Deployment target:** Vultr, under `/opt/lambda-experimental`  
**First laboratory engine:** `mls` — Major League Soccer  
**Expansion target:** up to 200 independent competition engines, added sequentially

## 1. Product boundary

Lambda Experimental is a standalone research and learning platform. It is **not** a betting, tips, odds, selection or match-prediction product. Its deliverable is a competition-specific Lambda calculation engine, the automated process that evaluates and refines that engine, and a frontend that makes the process observable.

The shared platform is built once: stable API contracts, read-only database access, validation, experiment orchestration, version history, monitoring and dashboard delivery. Each competition owns its data mapping, Lambda definition, features, parameters, learning history, experiments and evaluation.

MLS is the first laboratory, not the purpose of the platform. Other competitions are added one by one only after the current engine is complete and validated.

## 2. Data flow

Approved competition data → raw evidence archive → canonical validated records → competition-specific learning dataset → Lambda engine and experiments → versioned evaluation reports → API → dashboard.

The current permitted source is the existing PostgreSQL database `elefant`, accessed only through the dedicated `cartelinho_reader` role, the protected `/opt/lambda-experimental/.pgpass` file and read-only transactions. New data may arrive through the existing Aloha ingestion flow; Lambda does not call API-Football directly and does not modify Aloha.

The official MLS website, domains, subdomains, APIs and any data previously obtained from those sources are prohibited. No official-source recovery code, registry or archived payload may be used. Any additional external source requires explicit approval and provenance review before activation.

## 3. Lambda engine and learning lifecycle

The mathematical definition of Lambda must be explicit: meaning, units, inputs, transformations, outputs and version. It must not be guessed or silently equated with an external statistic such as xG.

Each engine has:
- its own competition-scoped dataset and data-quality rules;
- its own Lambda function definition and parameter set;
- a reference version and separately evaluated candidate versions;
- immutable learning-run snapshots and experiment reports;
- chronological evaluation that prevents future information leakage;
- promotion and rollback history.

The daily automation validates newly available data, prepares the new learning snapshot, runs the configured learning/evaluation process, compares candidates with the active version and records the outcome. It is valid for a run to conclude that no change is justified. A parameter change is not automatically an improvement.

A candidate can be promoted only after reproducible evaluation on data not used to tune it, passing data-quality and stability checks. All versions, parameters, code identifiers, training cutoffs, datasets and reasons are retained.

No cross-competition data or fitted parameters are shared by default.

## 4. Shared platform and isolated competition modules

### Shared platform — build once
- Stable API contracts and canonical schemas.
- Fixed-identity, read-only database connection in `backend/core/`.
- Validation, deduplication and reconciliation utilities.
- Shared scheduling and experiment orchestration primitives.
- Experiment/version registry and evaluation reports.
- Health, freshness, error and activity monitoring.
- Dashboard shell and reusable components.

### Each competition owns
- Competition identity, season calendar and format.
- Data mapping and permitted-source adapters.
- Competition-specific data-quality checks.
- Lambda definition, features, parameters and calculation.
- Learning strategy, experiment settings and evaluation.
- Version history and engine-specific dashboard information.
- Competition API routes and presentation queries.

All MLS-specific code belongs under `backend/leagues/mls/`. Shared infrastructure must not contain league-specific queries or business rules. Shared utility code is permitted. Datasets, fitted parameters, learning runs and engine outputs remain competition-isolated.

## 5. Canonical data and provenance

Canonical records retain competition, season/phase, teams and aliases, fixture identity, kickoff, match status, regulation score and timestamped statistics. Every source field retains source name, source entity ID, retrieval timestamp, source event/update timestamp, validation state and conflict notes.

Missing values remain null/unknown, never zero by default. Actual goals, external xG, raw statistics and Lambda outputs are distinct data types. Conflicts and incomplete records remain inspectable.

The browser receives only the fields required by the screen contract. Internal database table/column inventories, connection details and credentials are never returned by public API responses.

## 6. Learning quality and safeguards

Every learning run must:
1. Record its exact data snapshot and cutoff.
2. Exclude data that would not have been available at the calculation time.
3. Identify the Lambda code/formula version and all parameters.
4. Record the experiment hypothesis and changed variables.
5. Evaluate chronologically against a reference version.
6. Report stability, sensitivity, coverage and measured change.
7. Preserve failed, rejected and unchanged runs as well as successful runs.
8. Promote only a demonstrably better candidate under predefined criteria.

No claim of improvement without the metric definition, evaluation window, sample size, reference version and reproducible report.

## 7. Backend and frontend

The backend owns source validation, normalization, learning datasets, calculation, experiment execution, scheduling, versioning and reporting. The frontend consumes the API only; it does not connect directly to PostgreSQL or third-party sources.

The complete engine dashboard makes visible the current engine state and latest learning run; Lambda values and evolution; active formula/version and parameters; candidate-vs-active comparisons; source coverage, data quality and provenance; and daily automation activity, errors and run history.

LIVE, STALE, STOPPED, UNAVAILABLE, ERROR and NOT VALIDATED are distinct states. Process health must never be presented as proof that Lambda is learning. Demo data must never be represented as live data.

The current screens-only stage is deliberately read-only: Lambda values remain `—`, and the screens API does not expose learning routes or database schema metadata.

## 8. Safety and operations

- All project files remain under `lambda-experimental/` in Cartelinho.
- PostgreSQL access uses only `cartelinho_reader` via `/opt/lambda-experimental/.pgpass` and SELECT-only transactions.
- Never inspect or use `POSTGRES_URL`, PM2 credentials or AlohaScan connection strings.
- No writes, schema changes, migrations, triggers, functions or permission changes in the existing AlohaScan database.
- Do not modify `/root/scannerv2`, Aloha PM2 processes, Nginx, firewall or system services.
- Never commit secrets or expose credentials to the frontend.
- No service start, deployment or public exposure without explicit approval.
- Termius commands must be single-line commands.

## 9. Delivery sequence

1. Keep the existing shared foundation stable.
2. Finish the MLS data contract and the mathematical definition of Lambda.
3. Implement the independent MLS Lambda calculation engine.
4. Implement the daily learning, experiment and version lifecycle.
5. Validate repeatability, temporal integrity and measured refinement.
6. Expose real calculations and learning history through the backend API.
7. Connect and validate the frontend using real API responses.
8. Freeze shared interfaces and add the next selected competition with its own isolated engine.

Mandatory development cycle: **verify → implement → re-analyze → correct → apply**.
