# Lambda Experimental

Standalone platform for building and continuously refining independent
mathematical Lambda engines, one football competition at a time.

This is **not** a betting, tips, odds, selections or match-prediction product.
The deliverable is each competition's Lambda calculation engine, its
competition-isolated daily learning automation, and a frontend that shows
exactly what the engine calculates, learns, changes and validates.

MLS (`mls-usa`) is the first laboratory. It is not the final purpose of the
platform. The next competition is added only after the current engine and its
learning process are working and validated.

## Core behaviour

- Each competition has its own source data, Lambda definition, parameters,
  experiments, learning history and evaluation.
- Daily automation collects and validates new data, creates a versioned
  learning snapshot, tests configured refinements and records whether a
  candidate is genuinely better.
- No change is required on a day when evidence does not justify one.
- Every run, parameter change, candidate, rejection and promotion is retained.
- The frontend displays real engine activity and learning history; it does
  not fabricate LIVE status or metrics.

The exact mathematical definition of Lambda must be documented before its
calculation is implemented. External xG and other source statistics remain
separate inputs/evidence; they are not automatically treated as Lambda.

## Delivery sequence

1. Define and implement the MLS Lambda engine and its learning lifecycle.
2. Connect the backend API to real source, calculation and learning state.
3. Connect the Figma-based frontend to the API and validate the dashboard.
4. Freeze shared platform interfaces unless a demonstrated defect requires a
   documented and tested change.
5. Add subsequent competitions sequentially as independent engines.

## Safety boundary

- All project code, tests, documentation and generated artifacts live under
  this directory.
- Existing AlohaScan PostgreSQL access is read-only and uses only the
  dedicated `cartelinho_reader` role.
- No database writes, schema changes, migrations or permission changes.
- External recovery data is retained as source evidence; it is not written
  back to AlohaScan.
- No deployment, public exposure, service start, firewall or reverse-proxy
  changes without separate approval.
- Never commit credentials, tokens, private connection strings or raw secrets.
- API-Football direct collection is permitted only for MLS under the
  separately approved exception. Verify current subscription, credential and
  quota before any live request. Until then, use archived evidence and offline
  fixtures only.

## Current implementation state

The repository contains MLS source recovery and validation code, a FastAPI
entrypoint, the MLS engine registry and offline tests. This is not yet a
completed Lambda learning engine. The API's stopped/unknown status must remain
honest until actual calculation, automation and data are connected.

## Development and tests

Install dependencies only inside the isolated project environment:

~~~bash
.venv/bin/python -m pip install -r requirements-dev.txt
~~~

Run the complete offline test suite from `/opt/lambda-experimental`:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m pytest -q lambda-experimental/tests lambda-experimental/backend/tests
~~~
