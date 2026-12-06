# Lambda Experimental

Separate research and modelling workspace inside Cartelinho. This project does not modify AlohaScan code, services, configuration, or PostgreSQL data.

## Safety boundary
- All project code, tests, documentation, and generated project artifacts live under this directory.
- Existing AlohaScan PostgreSQL access is read-only and must use the dedicated `cartelinho_reader` role.
- No INSERT, UPDATE, DELETE, DDL, migrations, triggers, or database-side functions.
- External recovery data is retained as source evidence with provenance; it is not imported into AlohaScan.
- No deployment, public exposure, service start, firewall, or reverse-proxy changes without separate approval.
- Never commit credentials, tokens, private connection strings, or raw secrets.

## Initial target
MLS 2026 data recovery and validation, followed by an independently validated MLS research engine. Ecuador LigaPro is the next target after the MLS pipeline is stable.

## Data contract
Every normalized match has a stable fixture identity, competition/season, UTC kickoff, teams, final score when known, and field-level provenance. Each sourced field records its source, source record identifier, collection timestamp, and validation status. Conflicts are retained rather than silently overwritten.

## Development
Python standard library only for the foundation. Run tests with:

```bash
python -m unittest discover -s lambda-experimental/tests -v
```

The registry validator consumes normalized JSON. Source-specific adapters are added only after the actual source payload structure has been inspected; no assumptions are made about undocumented payload shapes.
