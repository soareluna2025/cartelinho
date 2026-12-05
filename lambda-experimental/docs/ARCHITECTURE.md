# Lambda Experimental — Architecture

**Status:** foundation specification (initial draft)  
**Repository:** `soareluna2025/cartelinho`  
**Deployment target:** Vultr, under `/opt`  
**Frontend design reference:** Figma file “Lambda Experimental — Ecuador LigaPro”

## 1. Product boundary

Lambda Experimental is a standalone, multi-league platform. It is not part of the AlohaScan runtime and must not modify AlohaScan.

The platform hosts independent league engines behind one shared application shell:

- `ecuador-ligapro` — first engine
- `italy-serie-a` — second engine
- additional league engines added independently later

Each engine owns its league-specific calculations, configuration, analysis lifecycle and match outputs. A shared platform layer provides routing, API conventions, health/status reporting, common presentation types and frontend integration.

## 2. Architectural layers

1. **Presentation layer** — central application shell and a dedicated LIVE dashboard view for each league engine.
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
  backend/
    platform/
      api/
      registry/
      contracts/
      data/
    engines/
      ecuador_ligapro/
      italy_serie_a/
    tests/
  frontend/
    app/
    components/
    dashboards/
      ecuador_ligapro/
      italy_serie_a/
  config/
    engines/
  deploy/
```

This is a target structure, not a claim that these directories or runtime components already exist. The implementation language and framework remain to be selected after checking the server and repository environment.

## 4. Engine isolation

Every engine must have:
- a stable unique `engine_id` and `league_id`;
- its own configuration and calculation implementation;
- its own match-analysis lifecycle and result records in application memory/cache;
- a standard output format matching the shared API contract;
- independent health and activity status.

Adding a league must not require changing the calculations of an existing league. Shared platform code may be extended through backward-compatible interfaces.

## 5. Frontend compatibility

The frontend is driven by the API contract in `API_CONTRACT.md`. The backend must expose explicit field names, types, nullability and status values. No frontend component should depend on private engine internals or database table names.

The Figma design is the visual reference. Before implementation, map each dashboard widget to a defined API field. Do not invent live metrics or display sample values as real data.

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
- Figma is the visual design reference.
- Server commands are supplied for Termius as single-line commands.
- Inspect existing paths, services, ports and dependencies before installing or changing anything.
- Do not overwrite or delete existing server content.
- Build and verify in small steps; report exactly what was inspected or changed.

## 8. Implementation sequence

1. Confirm repository and server state without modifying AlohaScan or PostgreSQL.
2. Finalize the API contract and map it to Figma dashboard components.
3. Establish the shared platform skeleton.
4. Implement the read-only data adapter and verify its effective permissions.
5. Implement the Ecuador LigaPro engine as the first independent module.
6. Connect the Ecuador LIVE dashboard and verify end-to-end data flow.
7. Add Italy Serie A using the same interfaces, without coupling it to Ecuador.
8. Add future leagues as independent modules.

## 9. Non-goals for the foundation

- No changes to AlohaScan.
- No writes or schema changes in PostgreSQL.
- No assumption that the existing database schema has been fully inspected or that every desired field is available.
- No invented performance or accuracy claims.
- No league-specific calculation logic in the shared platform layer.
