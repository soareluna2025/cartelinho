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

From `/opt/lambda-experimental`:

~~~bash
PYTHONPATH=lambda-experimental:lambda-experimental/src .venv/bin/python -m pytest -q lambda-experimental/tests lambda-experimental/backend/tests
~~~

Both foundation and backend registry suites are offline and require no database credentials. The backend recovery output is also checked against the shared canonical registry validator.

The read-only MLS audit router is implemented under `backend/platform/api/`.
It opens no database connection at import/startup; the audit runs only after an
explicit POST request. The router is not mounted into a running application,
and no service has been started or exposed.

The offline suite now includes the shared registry, recovery normalizer and
read-only PostgreSQL audit tests. GitHub Actions runs all foundation and
backend tests when this project directory changes.
