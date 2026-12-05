# Lambda Experimental — Architecture

**Status:** foundation specification (initial draft)  
**Repository:** `soareluna2025/cartelinho`  
**Deployment target:** Vultr, under `/opt`  
**First selected league:** Major League Soccer (MLS), USA  
**Figma:** the existing Ecuador file is a legacy visual reference only; MLS dashboard design is pending.

## 1. Product boundary

Lambda Experimental is a standalone, multi-league platform. It is not part of the AlohaScan runtime and must not modify AlohaScan.

The first engine selected by the user is:
- `mls-usa` — Major League Soccer, USA.

No other league is currently selected or assigned an implementation order. The user will explicitly decide which league is added next and when.

Each engine owns its league-specific calculations, configuration, analysis lifecycle and match outputs. A shared platform layer provides routing, API conventions, health/status reporting, common presentation types and frontend integration.

## 2. Architectural layers

1. **Presentation layer** — central application shell and a dedicated LIVE dashboard view for each selected league engine.
2. **API layer** — versioned, stable contract consumed by the frontend. The frontend must not query PostgreSQL directly.
3. **Platform services** — engine registry, configuration loading, health/status aggregation and event delivery.
4. **Engine modules** — isolated league-specific calculation and analysis modules. One engine must not depend on another engine's internal state.
5. **Read-only data adapter** — a narrowly scoped PostgreSQL access layer. All database operations are SELECT-only.

## 3. Proposed repository layout

```text
lambda-experimental/
  docs/
    ARCHITECTURE.md
    API_CONTRACT.md
    MLS_DASHBOARD_MAPPING.md
  backend/
    platform/
      api/
      registry/
      contracts/
      data/
    engines/
      mls_usa/
    tests/
  frontend/
    app/
    components/
    dashboards/
      mls_usa/
  config/
    engines/
      mls_usa/
  deploy/
```

This is a target structure, not a claim that all directories or runtime components already exist. The initial FastAPI application skeleton has been created and syntax/import/OpenAPI checks have passed; the API service has not been started and no database adapter or MLS calculations have been implemented.

## 4. Engine isolation

Every engine must have:
- a stable unique `engine_id` and `league_id`;
- its own configuration and calculation implementation;
- its own match-analysis lifecycle and result records in application memory/cache;
- a standard output format matching the shared API contract;
- independent health and activity status.

Adding a league must not require changing the calculations of an existing league. Shared platform code may be extended through backward-compatible interfaces. The order and timing of future leagues are controlled by the user.

## 5. Frontend compatibility

The frontend is driven by the API contract in `API_CONTRACT.md`. The backend must expose explicit field names, types, nullability and status values. No frontend component should depend on private engine internals or database table names.

The current Figma file is named “Lambda Experimental — Ecuador LigaPro”. It is not yet an approved MLS dashboard design and must not be treated as the MLS visual specification. MLS widgets must be mapped to verified API fields before frontend implementation. Do not invent live metrics or display sample values as real data.

## 6. Database and AlohaScan safety boundary

- PostgreSQL is shared infrastructure but is consumed by Lambda Experimental strictly as a read-only source.
- Only SELECT queries are permitted.
- No INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, CREATE, ALTER, DROP, migration, trigger, function, or schema change.
- No Lambda process may use a privileged AlohaScan database credential unless its read-only enforcement has been verified.
- If a dedicated read-only role or grant change is needed, stop and request explicit approval before changing database permissions.
- Do not change AlohaScan files, configuration, processes, deployment, database objects or data.
- Keep secrets out of GitHub. Use server-side environment configuration; never expose database credentials to the frontend.

## 7. Deployment and operating rules

- Lambda Experimental is deployed separately under `/opt` on Vultr.
- GitHub is the source of truth for project code and documentation.
- Figma is the visual design reference, subject to the MLS-specific design decision above.
- Server commands are supplied for Termius as single-line commands.
- Inspect existing paths, services, ports and dependencies before installing or changing anything.
- Do not overwrite or delete existing server content.
- Build and verify in small steps; report exactly what was inspected or changed.

## 8. Implementation sequence

1. Confirm repository and server state without modifying AlohaScan or PostgreSQL.
2. Finalize the shared API contract for the first selected league, MLS.
3. Define MLS scope, source-data availability and Lambda calculation rules using verified data.
4. Map the MLS dashboard widgets to the API contract and approved Figma design.
5. Establish the shared platform skeleton and MLS engine module.
6. Implement a read-only data adapter only after its effective database permissions can be verified.
7. Validate MLS calculations and connect the MLS dashboard using real, verified API responses.
8. Add another league only when explicitly selected by the user.

## 9. Non-goals for the foundation

- No changes to AlohaScan.
- No writes or schema changes in PostgreSQL.
- No assumption that the existing database schema has been fully inspected or that every desired MLS field is available.
- No invented performance or accuracy claims.
- No league-specific calculation logic in the shared platform layer.
- No automatic selection or scheduling of future leagues.
