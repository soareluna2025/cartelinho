-- Additive repair for the pre-existing single-key snapshot schema.
-- This migration deliberately preserves PRIMARY KEY (fixture_id); no rollback
-- or key rewrite is required when the release is rolled back.
CREATE TABLE IF NOT EXISTS usa_mls.lambda_snapshots_history (
    fixture_id BIGINT NOT NULL,
    match_start TIMESTAMPTZ NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL,
    lambda_home NUMERIC(12, 4) NOT NULL,
    lambda_away NUMERIC(12, 4) NOT NULL,
    lambda_total NUMERIC(12, 4) NOT NULL,
    formula_version TEXT NOT NULL,
    sample JSONB NOT NULL DEFAULT '{}'::jsonb,
    frozen_at TIMESTAMPTZ,
    legacy_import BOOLEAN NOT NULL DEFAULT FALSE,
    archived_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (fixture_id, match_start, archived_at)
);

REVOKE ALL ON usa_mls.lambda_snapshots_history FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON usa_mls.lambda_snapshots_history TO lambda_sync;
GRANT SELECT ON usa_mls.lambda_snapshots_history TO lambda_web;

CREATE OR REPLACE FUNCTION usa_mls.guard_lambda_snapshot_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $function$
DECLARE
    rescheduled_frozen_row BOOLEAN := FALSE;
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

    IF TG_OP = 'UPDATE' THEN
        -- A frozen snapshot may be replaced only by a genuinely new future
        -- kickoff. Archive the complete old record before allowing the upsert.
        rescheduled_frozen_row :=
            (OLD.frozen_at IS NOT NULL OR OLD.match_start <= clock_timestamp())
            AND NEW.fixture_id = OLD.fixture_id
            AND NEW.match_start IS DISTINCT FROM OLD.match_start
            AND NEW.match_start > clock_timestamp()
            AND EXISTS (
                SELECT 1
                FROM usa_mls.schedule AS scheduled
                WHERE scheduled.fixture_id = OLD.fixture_id
                  AND scheduled.match_date = NEW.match_start
            );

        IF rescheduled_frozen_row THEN
            INSERT INTO usa_mls.lambda_snapshots_history
                (fixture_id, match_start, calculated_at, lambda_home,
                 lambda_away, lambda_total, formula_version, sample,
                 frozen_at, legacy_import, archived_at)
            VALUES
                (OLD.fixture_id, OLD.match_start, OLD.calculated_at,
                 OLD.lambda_home, OLD.lambda_away, OLD.lambda_total,
                 OLD.formula_version, OLD.sample, OLD.frozen_at,
                 OLD.legacy_import, clock_timestamp());
            NEW.frozen_at := NULL;
            RETURN NEW;
        END IF;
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

REVOKE ALL ON FUNCTION usa_mls.guard_lambda_snapshot_immutability() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION usa_mls.guard_lambda_snapshot_immutability() TO lambda_sync;
