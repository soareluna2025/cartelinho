# Lambda Experimental — Multi-Competition Architecture

**Status:** shared platform foundation retained; independent MLS Lambda engine in development  
**Deployment target:** Vultr, under `/opt/lambda-experimental`  
**First laboratory:** `mls` — Major League Soccer  
**Expansion capacity:** up to 200 competition-specific engines, added sequentially

## 1. Product boundary

Lambda Experimental builds, observes and continuously refines a mathematical Lambda function independently for each football competition.

It is not a betting, tips, odds, selection or match-prediction product. Its core outputs are the competition's Lambda calculations — `lambda_home`, `lambda_away` and `lambda_total` — plus the versioned learning process that refines the function and its parameters.

MLS is the first laboratory, not the final purpose of the platform. Other competitions are added one by one only after the current engine is complete and its learning process is validated.

## 2. Shared platform — build once

The shared platform provides:
- stable API contracts and canonical schemas;
- fixed-identity, read-only database access in `backend/core/`;
- shared validation, deduplication and reconciliation utilities;
- shared scheduling and run orchestration;
- experiment, formula and parameter version history;
- monitoring, activity logs and error reporting;
- reusable frontend dashboard shell.

The shared platform must remain stable. A change to it requires a demonstrated defect, a documented reason and regression tests.

## 3. Independent competition engines

Every competition owns its:
- permitted data sources, source mappings and archived evidence;
- seasons, phases, team identities and competition-specific rules;
- data-quality checks and eligible learning dataset;
- mathematical Lambda definition and units;
- `lambda_home`, `lambda_away` and `lambda_total` calculations;
- formula versions, parameters and experiments;
- learning history, evaluation criteria and dashboard metrics;
- API routes and league-specific presentation queries.

All MLS-specific code is located in `backend/leagues/mls/`. No MLS query, format rule or engine logic belongs in shared platform modules. No competition's data, learned parameters or learning runs are mixed with another competition by default. Shared code is allowed; shared learning is not.

## 4. Data flow and source restrictions

Approved competition data → raw evidence archive → canonical validated records → competition-specific learning dataset → Lambda calculation engine → versioned learning and evaluation runs → API → frontend.

The existing AlohaScan PostgreSQL archive is a historical/reference source accessed strictly through the `cartelinho_reader` role, `/opt/lambda-experimental/.pgpass` and SELECT-only transactions. New data may arrive through Aloha's existing ingestion flow; Lambda must not call API-Football directly or modify Aloha.

The official MLS website, its domains, subdomains, APIs and any data previously obtained from those sources are prohibited. Official-source recovery code, registries and cached payloads must not be used. Additional external sources require explicit approval and provenance review.

## 5. Lambda definition and learning

The mathematical definition of Lambda must be explicit before calculation: meaning, units, inputs, transformations, outputs and version. External xG and other source statistics are distinct fields and are not automatically Lambda.

The engine calculates:
- `lambda_home`: Lambda value for the home side;
- `lambda_away`: Lambda value for the away side;
- `lambda_total`: the documented combination of the two values.

The exact formula and meaning of the combination must be defined in the engine's approved mathematical specification. Do not silently assume a formula or substitute a familiar statistic.

Daily automation:
1. validates newly available data for that competition;
2. checks identity, chronology, provenance and completeness;
3. creates an immutable, timestamped learning-data snapshot;
4. runs the active Lambda version and configured candidate experiments;
5. compares candidates using documented, reproducible criteria;
6. records parameter changes, results, errors and limitations;
7. promotes a candidate only when measured improvement is demonstrated.

A learning run may correctly conclude that no change is justified. The system must not change parameters merely to appear to learn. Candidate versions are kept separate from the active version until validation is complete.

Each run retains its data snapshot, cutoff, code/formula version, parameters, experiment hypothesis, comparison results and promotion/rejection decision. Historical evaluation must respect what information was available at each calculation time and must prevent future-data leakage.

## 6. Data quality and provenance

Canonical records include competition, season/phase, teams and aliases, fixture identity, kickoff, match status, regulation score and timestamped statistics.

Every source field retains source name, source entity ID, retrieval time, source update time, validation state and conflict notes.

Missing values remain null/unknown, never zero by default. Actual goals, external xG, raw statistics and Lambda outputs are distinct data types. Incomplete or conflicting records remain inspectable and are not silently treated as valid learning inputs.

## 7. Backend and frontend

The backend manages source validation, normalization, learning datasets, Lambda calculation, experiment execution, scheduling, versioning and reports.

The frontend consumes the API only; it does not connect directly to PostgreSQL or third-party sources. The browser receives only screen-contract fields, never internal table/column inventories or connection details.

The complete dashboard displays:
- current engine state and latest learning run;
- `lambda_home`, `lambda_away`, `lambda_total` and their evolution;
- active formula/version and parameters;
- candidate-versus-active experiment comparisons;
- source coverage, data quality and provenance;
- daily automation activity, errors and run history.

LIVE, STALE, STOPPED, UNAVAILABLE, ERROR and NOT VALIDATED are distinct states. Process health must never be presented as proof that Lambda has been calculated or that learning has occurred. Demo data must never be represented as live data.

The current screens-only stage exposes no calculated Lambda values or learning routes. Missing Lambda values are shown as `—`.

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

1. Keep the existing shared platform foundation stable.
2. Finish the MLS data contract and mathematical definition.
3. Implement the independent MLS Lambda calculation engine.
4. Implement the daily learning, experiment and version lifecycle.
5. Validate repeatability, temporal integrity and measured refinement.
6. Expose real calculations and learning history through the backend API.
7. Connect and validate the frontend using real API responses.
8. Freeze shared interfaces and add the next selected competition with its own isolated engine.

Mandatory development cycle: **verify → implement → re-analyze → correct → apply**.
