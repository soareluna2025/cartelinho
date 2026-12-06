# Lambda Experimental

An isolated football-data and prediction-engine workspace maintained inside
the Cartelinho repository. The first implementation milestone is MLS data
recovery and validation; Ecuador LigaPro is the next league engine.

## Non-negotiable boundaries

- All project code and documentation live under `lambda-experimental/`.
- The AlohaScan PostgreSQL database is a read-only reference. No schema,
  table, row, trigger, index, role or permission changes are permitted.
- External recovery artifacts are immutable and stored in run-specific
  directories under `data/<engine>/`.
- External values are never silently promoted. Every accepted field carries
  its source, source ID, URL, collection timestamp and original field name.
- No production service, public endpoint, reverse proxy or firewall change is
  part of this development stage.

## Current implementation

### MLS recovery registry

The offline registry consumes the archived
`data/mls-usa/external-recovery/<RUN_ID>/raw_and_matches.json` artifact and
creates a normalized, provenance-preserving registry. It does not connect to
PostgreSQL or call external APIs.

It validates independently:

1. ASA game ID linkage to the xG record.
2. ASA final-score agreement with the read-only fixture-history reference.
3. Home/away orientation, including reversed source orientation.
4. Numeric xG values (non-negative, finite numbers only).
5. Complete versus partial xG pairs.
6. Unique target fixture IDs.

Official MLS match linkage is retained as a separate corroborating source.
Missing official linkage does not silently invalidate a score-confirmed ASA
match.

See [MLS external recovery](docs/MLS_EXTERNAL_RECOVERY.md).

## Local test command

From `/opt/lambda-experimental`:

~~~bash
PYTHONPATH=lambda-experimental .venv/bin/python -m pytest -q lambda-experimental/backend/tests
~~~

The test suite is offline and does not require database credentials.

## Next milestones

1. Run the registry against the archived MLS recovery artifact and inspect all
   67 target records without importing anything into PostgreSQL.
2. Freeze the normalized MLS field contract and data-quality report.
3. Generalize the league adapter/configuration boundary.
4. Build the Ecuador LigaPro engine on the same canonical match contract.
5. Add the live dashboard only after the data contract and engine outputs are
   stable.
