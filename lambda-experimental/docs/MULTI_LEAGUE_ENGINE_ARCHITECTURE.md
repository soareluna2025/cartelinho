# Lambda Experimental — Multi-Competition Architecture

**Status:** shared platform foundation retained; independent MLS Lambda engine in development  
**Deployment target:** Vultr, under `/opt/lambda-experimental`  
**First laboratory:** `mls-usa` — Major League Soccer  
**Expansion capacity:** up to 200 competition-specific engines, added sequentially

## 1. Product boundary

Lambda Experimental builds, observes and continuously refines a mathematical
Lambda function independently for each football competition.

It is not a betting, tips, odds, selection or match-prediction product.
Its core outputs are the competition's Lambda calculations:
`lambda_home`, `lambda_away` and `lambda_total`, plus the versioned
learning process that refines the function and its parameters.

MLS is the first laboratory, not the final purpose of the platform. Other
competitions are added one by one only after the current engine is complete
and its learning process is validated.

## 2. Shared platform — build once

The shared platform provides:
- engine registry and competition isolation;
- stable API contracts and canonical schemas;
- source adapters and field-level provenance;
- read-only database access;
- validation, deduplication and reconciliation;
- daily orchestration and run scheduling;
- experiment, formula and parameter version history;
- monitoring, activity logs and error reporting;
- reusable frontend dashboard shell.

The shared platform must remain stable. A change to it requires a demonstrated
defect, a documented reason and regression tests.

## 3. Independent competition engines

Every competition owns its:
- data sources, source mappings and archived evidence;
- seasons, phases, team identities and competition-specific rules;
- data-quality checks and eligible learning dataset;
- mathematical Lambda definition and units;
- `lambda_home`, `lambda_away` and `lambda_total` calculations;
- formula versions, parameters and experiments;
- learning history, evaluation criteria and dashboard metrics.

No competition's data, learned parameters or learning runs are mixed with
another competition by default. Shared code is allowed; shared learning is
not.

## 4. Data flow

Competition-specific sources → raw evidence archive → canonical validated
records → competition-specific learning dataset → Lambda calculation engine
→ versioned learning and evaluation runs → API → frontend.

The existing AlohaScan PostgreSQL archive is a historical/reference source
accessed strictly through SELECT-only transactions. External data is archived
inside Lambda Experimental. Source disagreements remain visible with
provenance; no conflicting value is silently promoted.

## 5. MLS source boundary

The first engine uses MLS-only information from:
- existing AlohaScan PostgreSQL history, strictly read-only;
- official MLS sources;
- American Soccer Analysis (ASA), with source statistics such as xG retained
  separately from Lambda.

The repository contains offline MLS recovery and validation code. Its current
recovery artifacts prove coverage only for their documented scope; they do
not establish completeness for all MLS seasons or sources.

API-Football direct access is limited to the separately approved MLS-only
collector, provider league ID 253. Verify subscription, credential and quota
before any live request. Last known Mega subscription ended 2026-11-27; do not
assume access is active. Until access is verified, use archived evidence and
offline fixtures only.

## 6. Lambda definition and learning

The mathematical definition of Lambda must be explicit before calculation:
meaning, units, inputs, transformations, outputs and version. External xG
and other source statistics are distinct fields and are not automatically
Lambda.

The engine calculates:
- `lambda_home`: Lambda value for the home side;
- `lambda_away`: Lambda value for the away side;
- `lambda_total`: the documented combination of the two values.

The exact formula and meaning of the combination must be defined in the
engine's approved mathematical specification. Do not silently assume a
formula or substitute a familiar statistic.

Daily automation:
1. collects newly available data for that competition;
2. validates identity, chronology, provenance and completeness;
3. creates an immutable, timestamped learning-data snapshot;
4. runs the active Lambda version and configured candidate experiments;
5. compares candidates using documented, reproducible criteria;
6. records parameter changes, results, errors and limitations;
7. promotes a candidate only when measured improvement is demonstrated.

A learning run may correctly conclude that no change is justified. The system
must not change parameters merely to appear to learn. Candidate versions are
kept separate from the active version until validation is complete.

Each run retains its data snapshot, cutoff, code/formula version, parameters,
experiment hypothesis, comparison results and promotion/rejection decision.
Historical evaluation must respect what information was available at each
calculation time and must prevent future-data leakage.

## 7. Data quality and provenance

Canonical records include competition, season/phase, teams and aliases,
fixture identity, kickoff, match status, regulation score and timestamped
statistics.

Every source field retains source name, source entity ID, retrieval time,
source update time, validation state and conflict notes.

Missing values remain null/unknown, never zero by default. Actual goals,
external xG, raw statistics and Lambda outputs are distinct data types.
Incomplete or conflicting records remain inspectable and are not silently
treated as valid learning inputs.

## 8. Backend and frontend

The backend manages source collection, normalization, learning datasets,
Lambda calculation, experiment execution, scheduling, versioning and reports.

The frontend consumes the API only; it does not connect directly to PostgreSQL
or third-party sources.

The dashboard displays:
- current engine state and latest learning run;
- `lambda_home`, `lambda_away`, `lambda_total` and their evolution;
- active formula/version and parameters;
- candidate-versus-active experiment comparisons;
- source coverage, data quality and provenance;
- daily automation activity, errors and run history.

LIVE, STALE, STOPPED, UNAVAILABLE, ERROR and NOT VALIDATED are distinct
states. Process health must never be presented as proof that Lambda has been
calculated or that learning has occurred. Demo data must never be represented
as live data.

## 9. Safety and operations

- All project files remain under `lambda-experimental/` in Cartelinho.
- PostgreSQL access uses only the dedicated `cartelinho_reader` role and
  SELECT-only transactions.
- No writes, schema changes, migrations, triggers, functions or permission
  changes in the existing AlohaScan database.
- Do not modify `/root/scannerv2`, Aloha PM2 processes, Nginx, firewall or
  system services.
- Never commit secrets or expose credentials to the frontend.
- No service start, deployment or public exposure without explicit approval.
- Termius commands must be single-line commands.

## 10. Delivery sequence

1. Keep the existing shared foundation stable.
2. Finish the MLS data contract and the mathematical definition of Lambda.
3. Implement the independent MLS Lambda calculation engine.
4. Implement the daily learning, experiment and version lifecycle.
5. Validate repeatability, temporal integrity and measured refinement.
6. Expose real calculations and learning history through the backend API.
7. Connect and validate the frontend using real API responses.
8. Freeze shared interfaces and add the next selected competition with its
   own isolated engine.

Mandatory development cycle:
**verify → implement → re-analyze → correct → apply**.
