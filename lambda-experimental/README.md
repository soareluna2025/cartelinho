# Lambda Experimental

Standalone multi-league football analysis platform inside Cartelinho. The
shared platform foundation is built once and remains stable. The first
independent competition engine is Major League Soccer (MLS), identified as
`mls-usa`. After MLS has passed data, model, backtest and dashboard validation,
the next explicitly selected competition receives its own isolated engine.
The long-term capacity target is up to 200 independent competitions.

## Delivery sequence

1. Complete and validate the MLS engine end to end.
2. Freeze the shared interfaces unless a demonstrated technical defect requires
   a documented, tested change.
3. Add each subsequent competition as an independent engine using the stable
   platform contracts. Never change the first-engine order by rewriting the
   platform foundation.

## Safety boundary

- All project code, tests, documentation and generated project artifacts live
  under this directory.
- Existing AlohaScan PostgreSQL access is read-only and uses only the
  dedicated `cartelinho_reader` role.
- No INSERT, UPDATE, DELETE, DDL, migrations, triggers or database-side
  functions.
- External recovery data is retained as source evidence; it is not imported
  into or written back to AlohaScan.
- No deployment, public exposure, service start, firewall or reverse-proxy
  changes without separate approval.
- Never commit credentials, tokens, private connection strings or raw secrets.
- API-Football direct collection is permitted only for MLS under the separately
  approved exception. Verify current subscription, credential and quota before
  any live request. Until then, use archived evidence and offline fixtures only.

## MLS data and model status

The repository contains an offline MLS external-recovery normalizer. It
preserves source provenance and validates fixture identity, score agreement,
ASA game/xG linkage, home/away orientation, numeric xG values and duplicate
fixture identities. This recovery pipeline is not itself a predictive model.

The API registry now selects MLS first, but the serving engine remains stopped
and its data source status remains unknown until actual source coverage,
historical scope, feature availability and reproducible model validation have
been established. No live metrics or prediction quality are claimed.

## Engine isolation

Every competition owns its source adapters, identity mapping, data-quality
rules, feature preparation, model parameters, Lambda calculations, validation,
backtesting and outputs. The shared platform supplies stable contracts,
registry, read-only data access, orchestration, monitoring and dashboard
delivery. Models and fitted parameters are not pooled across competitions by
default.

## Development and tests

Install dependencies only inside the isolated project environment:

~~~bash
.venv/bin/python -m pip install -r requirements-dev.txt
~~~

Run the complete offline test suite from `/opt/lambda-experimental`:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m pytest -q lambda-experimental/tests lambda-experimental/backend/tests
~~~

The FastAPI entrypoint provides process health, the selected MLS engine
registry, metadata and an honest stopped/unknown status. It opens no database
connection at import or startup. The API is not started or publicly exposed by
this change.
