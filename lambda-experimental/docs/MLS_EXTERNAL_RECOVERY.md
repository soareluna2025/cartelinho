# MLS external recovery pipeline

## Purpose

Convert an immutable external-recovery run into a normalized, auditable
registry. The input is the `raw_and_matches.json` artifact created by the
MLS gap collector.

## Run on the Lambda server

Run from `/opt/lambda-experimental` (the Python environment and project
workspace are kept outside AlohaScan):

~~~bash
.venv/bin/python lambda-experimental/backend/platform/audit/mls_recovery_registry.py --input lambda-experimental/data/mls-usa/external-recovery/<RUN_ID>/raw_and_matches.json
~~~

The command creates
`lambda-experimental/data/mls-usa/normalized/<RUN_ID>/` with a canonical `matches` array accepted by the shared `lambda_experimental.registry` validator:

- `registry.json`: one record per target fixture, reference score, ASA
  game/xG linkage, field-level provenance, validation status and retained
  raw source records.
- `summary.json`: counts, source run ID, scope and validation errors.

The destination must not already exist. Existing recovery runs are immutable;
the command refuses to overwrite an existing normalized run.

## Tests

Run the registry tests without opening a database connection:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m pytest -q lambda-experimental/tests lambda-experimental/backend/tests
~~~

## Data authority and validation

- `fixtures_history` is the read-only reference for fixture identity and
  final score. These values are labelled as reference data; they are not
  written back to AlohaScan.
- ASA game linkage and final-score agreement are evaluated independently
  from xG availability.
- xG fields are accepted only when the xG record's game ID equals the
  matched ASA game ID. The ASA home/away orientation is applied so normalized
  home and away xG refer to the target fixture teams, including reversed
  source orientation. Unknown orientation blocks xG promotion.
- Each numeric xG field retains its own source ID, source URL, collection
  timestamp, original source-side field name and orientation mapping.
- Negative, non-finite, boolean and non-numeric xG values are rejected.
- A complete xG pair requires both home and away numeric values. A partial
  pair is reported as partial and is never represented as complete.
- Validation statuses distinguish score conflicts, unmatched ASA games,
  missing xG linkage, missing xG values, partial xG and complete xG.
- The raw source record is retained alongside every normalized match.
- Official MLS linkage is retained as a separate corroborating source; a
  missing official match does not invalidate an otherwise score-confirmed
  ASA link, but remains visible.
- Conflicts and missing values are reported. The registry does not invent,
  interpolate or silently replace data.

## Safety

This script is offline. It does not import data into PostgreSQL, issue network
requests, access credentials, or modify AlohaScan. It writes only a new,
run-specific artifact directory inside the Lambda project.
