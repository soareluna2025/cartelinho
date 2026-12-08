-- MLS operational state and database-owned immutable Lambda snapshots.
-- Applied only to the isolated PostgreSQL 14/lambda database.
ALTER TABLE usa_mls.lambda_snapshots
    ADD COLUMN IF NOT EXISTS legacy_import BOOLEAN NOT NULL DEFAULT FALSE;

-- Snapshots are also used for imported historical fixtures that may no longer
-- exist in the current schedule table. Keep fixture_id as the stable key.
ALTER TABLE usa_mls.lambda_snapshots
    DROP CONSTRAINT IF EXISTS lambda_snapshots_fixture_id_fkey;

CREATE OR REPLACE FUNCTION usa_mls.guard_lambda_snapshot_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $function$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.match_start <= clock_timestamp()
           AND NOT (NEW.legacy_import AND NEW.calculated_at < NEW.match_start) THEN
            RAISE EXCEPTION 'Pre-match Lambda snapshot cannot be created after kickoff';
        END IF;
        IF NEW.legacy_import AND NEW.calculated_at < NEW.match_start THEN
            NEW.frozen_at := COALESCE(NEW.frozen_at, NEW.match_start);
        END IF;
        RETURN NEW;
    END IF;

    IF TG_OP = 'UPDATE'
       AND OLD.frozen_at IS NULL
       AND OLD.match_start <= clock_timestamp()
       AND NEW.frozen_at = OLD.match_start
       AND NEW.fixture_id = OLD.fixture_id
       AND NEW.match_start = OLD.match_start
       AND NEW.calculated_at = OLD.calculated_at
       AND NEW.lambda_home = OLD.lambda_home
       AND NEW.lambda_away = OLD.lambda_away
       AND NEW.lambda_total = OLD.lambda_total
       AND NEW.formula_version = OLD.formula_version
       AND NEW.sample = OLD.sample
       AND NEW.legacy_import = OLD.legacy_import THEN
        RETURN NEW;
    END IF;

    IF OLD.frozen_at IS NOT NULL OR OLD.match_start <= clock_timestamp()
       OR NEW.match_start <= clock_timestamp() THEN
        RAISE EXCEPTION 'Lambda snapshot is immutable at or after kickoff';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TABLE IF NOT EXISTS common.job_status (
    job_name TEXT PRIMARY KEY,
    last_started_at TIMESTAMPTZ,
    last_success_at TIMESTAMPTZ,
    last_finished_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'never_run'
        CHECK (status IN ('never_run', 'running', 'success', 'failed', 'partial')),
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

REVOKE ALL ON common.job_status FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON common.job_status TO lambda_sync;
GRANT SELECT ON common.job_status TO lambda_web;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA common TO lambda_sync;
