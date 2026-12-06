# Lambda Experimental

Separate research and modelling workspace inside Cartelinho. The first
implementation milestone is MLS data recovery and validation; Ecuador
LigaPro is the next league engine after the MLS pipeline is stable.

## Safety boundary

- All project code, tests, documentation and generated project artifacts live
  under this directory.
- Existing AlohaScan PostgreSQL access is read-only and uses only the
  dedicated `cartelinho_reader` role.
- No INSERT, UPDATE, DELETE, DDL, migrations, triggers or database-side
  functions.
- External recovery data is retained as source evidence with provenance; it
  is not imported into AlohaScan.
- No deployment, public exposure, service start, firewall or reverse-proxy
  changes without separate approval.
- Never commit credentials, tokens, private connection strings or raw secrets.

## Initial target

MLS 2026 data recovery and validation, followed by an independently validated
MLS research engine. Ecuador LigaPro follows on the same canonical match
contract, but with its own source adapters, data-quality rules and model.

## Current MLS recovery implementation

The archived external-recovery artifact is converted offline into a
normalized registry. The normalizer does not connect to PostgreSQL or call
external APIs.

It validates independently:

1. ASA game ID linkage to the ASA xG record.
2. ASA final-score agreement with the read-only fixture-history reference.
3. Home/away orientation, including reversed ASA source orientation.
4. Numeric xG values (non-negative, finite numbers only; booleans rejected).
5. Complete versus partial xG pairs.
6. Unique target fixture IDs.

Every accepted xG field retains its source ID, source URL, collection
timestamp, raw field name and team-orientation mapping. Missing or conflicting
values remain explicit. Official MLS linkage is retained as a separate
corroborating source.

See [MLS external recovery](docs/MLS_EXTERNAL_RECOVERY.md).

## Data contract

Every normalized match has a stable fixture identity, competition/season,
UTC kickoff, teams, reference final score when known, and field-level
provenance. Conflicts are retained rather than silently overwritten. Missing
values remain null; they are never converted to zero.

## Development and tests

Install dependencies inside the isolated project environment:

~~~bash
.venv/bin/python -m pip install -r requirements-dev.txt
~~~

Run the complete offline test suite from `/opt/lambda-experimental`:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m pytest -q lambda-experimental/tests lambda-experimental/backend/tests
~~~

Start the API manually only when deployment/startup is separately approved:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m uvicorn backend.platform.api.app:app --host 127.0.0.1 --port 8010
~~~

The FastAPI entrypoint provides process health, the selected-engine registry,
engine metadata and an honest stopped/unknown status until a real engine and
source adapter are implemented. It does not fabricate live metrics. The
versioned API envelope includes API version, generation timestamp and request
ID. The manually triggered MLS audit router opens no database connection at
import/startup; a read-only connection is opened only after its explicit POST
request. The service is not started or publicly exposed by this change.

GitHub Actions installs the declared backend/test dependencies and runs all
foundation, API, recovery and read-only PostgreSQL audit tests offline.
