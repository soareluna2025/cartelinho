# Lambda Experimental — Architecture

**Product:** independent competition-specific Lambda engines with continuous learning  
**Deployment target:** Vultr, under `/opt/lambda-experimental`  
**First laboratory engine:** `mls-usa` — Major League Soccer  
**Expansion target:** up to 200 independent competition engines, added sequentially

## 1. Product boundary

Lambda Experimental is a standalone research and learning platform. It is
**not** a betting, tips, odds, selection or match-prediction product. Its
deliverable is a competition-specific Lambda calculation engine, the
automated process that evaluates and refines that engine, and a frontend that
makes the process observable.

The shared platform is built once: stable API contracts, engine registry,
source interfaces, read-only database access, validation, experiment
orchestration, version history, monitoring and dashboard delivery. Each
competition owns its data, Lambda definition, features, parameters, learning
history, experiments and evaluation.

MLS is the first laboratory, not the purpose of the platform. Other
competitions are added one by one only after the current engine is complete
and validated.

## 2. Data flow

Competition-specific sources → raw evidence archive → canonical validated
records → competition-specific learning dataset → Lambda engine and
experiments → versioned evaluation reports → API → dashboard.

PostgreSQL (SELECT-only) is a historical/reference source. External data is
stored only inside Lambda Experimental. Source disagreements remain visible
with provenance; no conflicting value is silently promoted.

## 3. Lambda engine and learning lifecycle

The mathematical definition of Lambda must be explicit: meaning, units,
inputs, transformations, outputs and version. It must not be guessed or
silently equated with an external statistic such as xG.

Each engine has:
- its own competition-scoped dataset and data-quality rules;
- its own Lambda function definition and parameter set;
- a reference version and separately evaluated candidate versions;
- immutable learning-run snapshots and experiment reports;
- chronological evaluation that prevents future information leakage;
- promotion and rollback history.

The daily automation collects and validates new competition data, prepares
the new learning snapshot, runs the configured learning/evaluation process,
compares candidates with the active version and records the outcome. It is
valid for a run to conclude that no change is justified. A parameter change
is not automatically an improvement.

A candidate can be promoted only after reproducible evaluation on data not
used to tune it, passing data-quality and stability checks. All versions,
parameters, code identifiers, training cutoffs, datasets and reasons are
retained.

No cross-competition data or fitted parameters are shared by default.

## 4. MLS source boundary

The first engine uses MLS-only information from:
- existing AlohaScan PostgreSQL history, strictly read-only;
- official MLS sources;
- American Soccer Analysis (ASA), with source values such as xG retained
  separately from Lambda.

The repository contains offline MLS recovery and validation code. The latest
recovery registry is evidence for its own scope only; it is not proof that all
MLS seasons or all source records are complete.

API-Football direct access is limited to the separately approved MLS-only
collector, provider league ID 253. Verify subscription, credential and quota
before any live request. Last known Mega subscription ended 2026-11-27; do not
assume access is active. Until access is verified, use archived evidence and
offline fixtures only.

## 5. Shared platform and isolated engines

### Shared platform — build once
- Engine registry and activation state.
- Stable API contracts and canonical schemas.
- Source-adapter interfaces and field-level provenance.
- Read-only database access.
- Validation, deduplication and reconciliation utilities.
- Daily orchestration for explicitly activated engines.
- Experiment/version registry and evaluation reports.
- Health, freshness, error and activity monitoring.
- Dashboard shell and reusable components.

### Each competition engine owns
- Competition identity, season calendar and format.
- Source connectors and field mapping.
- Competition-specific data-quality checks.
- Lambda definition, features, parameters and calculation.
- Learning strategy, experiment settings and evaluation.
- Version history and engine-specific dashboard information.

Shared utility code is permitted. Datasets, fitted parameters, learning runs
and engine outputs remain competition-isolated.

## 6. Canonical data and provenance

Canonical records retain competition, season/phase, teams and aliases,
fixture identity, kickoff, match status, regulation score and timestamped
statistics. Every source field retains source name, source entity ID,
retrieval timestamp, source event/update timestamp, validation state and
conflict notes.

Missing values remain null/unknown, never zero by default. Actual goals,
external xG, raw statistics and Lambda outputs are distinct data types.
Conflicts and incomplete records remain inspectable.

## 7. Learning quality and safeguards

Every learning run must:
1. Record its exact data snapshot and cutoff.
2. Exclude data that would not have been available at the calculation time.
3. Identify the Lambda code/formula version and all parameters.
4. Record the experiment hypothesis and changed variables.
5. Evaluate chronologically against a reference version.
6. Report stability, sensitivity, coverage and measured change.
7. Preserve failed, rejected and unchanged runs as well as successful runs.
8. Promote only a demonstrably better candidate under predefined criteria.

No claim of improvement without the metric definition, evaluation window,
sample size, reference version and reproducible report.

## 8. Backend and frontend

The backend owns source collection, normalization, learning datasets,
calculation, experiment execution, scheduling, versioning and reporting.
The frontend consumes the API only; it does not connect directly to PostgreSQL
or third-party sources.

The dashboard makes visible:
- current engine state and latest learning run;
- Lambda values and their evolution;
- active formula/version and parameters;
- candidate-vs-active comparisons;
- source coverage, data quality and provenance;
- daily automation activity, errors and run history.

LIVE, STALE, STOPPED, UNAVAILABLE, ERROR and NOT VALIDATED are distinct
states. Process health must never be presented as proof that the engine is
learning. Demo data must never be represented as live data.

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

1. Keep the existing shared foundation stable; change it only for a
   demonstrated defect.
2. Finish the MLS Lambda definition and its input/data contract.
3. Implement the independent MLS calculation and daily learning lifecycle.
4. Validate repeatability, chronological integrity and candidate evaluation.
5. Expose real engine state and learning history through the backend API.
6. Connect the Figma-based frontend to real API data and validate the
   dashboard.
7. Freeze the shared foundation and add the next selected competition with
   its own isolated engine.

Mandatory development cycle:
**verify → implement → re-analyze → correct → apply**.
