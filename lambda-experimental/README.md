# Lambda Experimental

Standalone platform for building and refining independent mathematical Lambda
engines, one football competition at a time.

This is **not** a betting, tips, odds, selections or match-prediction product.
MLS (`mls-usa`) is the first laboratory.

## Current MLS implementation

- Read-only data adapter for completed MLS matches in PostgreSQL
  `elefant.public.fixtures_history`, seasons 2018–2026, status `FT`.
- Dedicated `cartelinho_reader` role; the transaction is verified read-only
  before the historical data query.
- Chronological Lambda v0.1 calculation. Each match is calculated only from
  earlier MLS calendar dates; all fixtures on the same date are calculated
  from the same prior-day history to prevent same-day result leakage. The league
  baseline has a 30-match warm-up and team rates use a rolling window with prior
  shrinkage.
- Outputs `lambda_home`, `lambda_away`, and
  `lambda_total = lambda_home + lambda_away`.
- Three rolling windows (10/20/30) are compared on the latest 20% of unique
  calendar dates using chronological holdout MAE and bias. With at least 10
  evaluated holdout matches, the best candidate is automatically selected for
  that run and recalculated daily; no permanent formula release is implied.
- FastAPI endpoints, persisted latest run, history endpoint, and an HTML
  dashboard served from the same application.
- Daily job entrypoint and isolated systemd service/timer definitions are
  included. The timer is configured for 04:15 host-local time; it is not active
  until the units are installed, enabled and verified on the host.

The first formula is a versioned experimental baseline based on historical
regulation-time goals, not external xG. It is not claimed to be the final
Lambda definition. The dashboard identifies the formula version and shows
the diagnostic nature of the comparison. No future match values or betting
outputs are generated.

## Run locally on the server

From the repository root `/opt/lambda-experimental`:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m pytest -q lambda-experimental/tests lambda-experimental/backend/tests
~~~

Start the dashboard/API in the isolated virtual environment:

~~~bash
cd /opt/lambda-experimental/lambda-experimental
PYTHONPATH=. ../.venv/bin/uvicorn backend.platform.api.app:app --host 127.0.0.1 --port 8765
~~~

The dashboard is served at `/`. The calculation button calls
`POST /api/v1/engines/mls-usa/run`; the latest report is available from
`GET /api/v1/engines/mls-usa/latest`.

Run one scheduled-learning cycle manually:

~~~bash
cd /opt/lambda-experimental/lambda-experimental
PYTHONPATH=. ../.venv/bin/python -m backend.platform.jobs.daily_mls_learning
~~~

The systemd units are in `deploy/systemd/`. After the host prerequisites and
read-only database connection are verified, install the two unit files under
`/etc/systemd/system/`, run `systemctl daemon-reload`, then enable and start
`lambda-mls-learning.timer`. The timer launches only the MLS learning job at
04:15 local time. It writes reports under `lambda-experimental/data/`; the
existing PostgreSQL database remains read-only. Installation has not yet been
performed on the VPS.

## Safety boundary

- All project code, tests, documentation and generated artifacts live under
  this directory.
- Existing AlohaScan PostgreSQL access is read-only and uses only the
  dedicated `cartelinho_reader` role.
- No database writes, schema changes, migrations or permission changes.
- AlohaScan processes and files are not modified.
- No credentials, tokens, private connection strings or raw secrets are
  committed.
- No other competition is included in the MLS calculation or learning data.
- No external API requests are made by the current calculation run.

## Tests

The offline suite covers API contracts, dashboard serving, chronological
calculation, no-future-data leakage, candidate comparison and existing
source-recovery validation.
