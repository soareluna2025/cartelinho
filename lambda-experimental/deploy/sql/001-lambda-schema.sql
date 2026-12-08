-- Executed only in the isolated PostgreSQL 14/lambda cluster, database lambda.
-- The caller is lambda_sync. No statement in this file targets the source database.

CREATE SCHEMA IF NOT EXISTS common AUTHORIZATION lambda_sync;
CREATE SCHEMA IF NOT EXISTS usa_mls AUTHORIZATION lambda_sync;
ALTER SCHEMA common OWNER TO lambda_sync;
ALTER SCHEMA usa_mls OWNER TO lambda_sync;
REVOKE ALL ON SCHEMA common FROM PUBLIC;
REVOKE ALL ON SCHEMA usa_mls FROM PUBLIC;
GRANT USAGE ON SCHEMA common, usa_mls TO lambda_web;

CREATE TABLE IF NOT EXISTS common.sync_journal (
    sync_id BIGSERIAL PRIMARY KEY,
    source_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    finished_at TIMESTAMPTZ,
    rows_read BIGINT NOT NULL DEFAULT 0 CHECK (rows_read >= 0),
    rows_written BIGINT NOT NULL DEFAULT 0 CHECK (rows_written >= 0),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_type TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS common.raw_source_records (
    source_name TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    season INTEGER,
    retrieved_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL,
    PRIMARY KEY (source_name, entity_type, source_id, season)
);

CREATE TABLE IF NOT EXISTS usa_mls.teams (
    team_id BIGINT PRIMARY KEY,
    team_name TEXT,
    logo TEXT,
    venue_id BIGINT,
    source_name TEXT NOT NULL DEFAULT 'elefant',
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS usa_mls.matches (
    fixture_id BIGINT PRIMARY KEY,
    league_id INTEGER NOT NULL,
    season INTEGER,
    match_date TIMESTAMPTZ,
    status_short TEXT NOT NULL,
    home_team_id BIGINT,
    home_team_name TEXT,
    away_team_id BIGINT,
    away_team_name TEXT,
    home_goals INTEGER CHECK (home_goals IS NULL OR home_goals >= 0),
    away_goals INTEGER CHECK (away_goals IS NULL OR away_goals >= 0),
    home_ht INTEGER CHECK (home_ht IS NULL OR home_ht >= 0),
    away_ht INTEGER CHECK (away_ht IS NULL OR away_ht >= 0),
    referee TEXT,
    venue_id BIGINT,
    venue_name TEXT,
    venue_city TEXT,
    source_name TEXT NOT NULL DEFAULT 'elefant',
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

ALTER TABLE usa_mls.teams ADD COLUMN IF NOT EXISTS venue_id BIGINT;
ALTER TABLE usa_mls.matches ADD COLUMN IF NOT EXISTS home_ht INTEGER;
ALTER TABLE usa_mls.matches ADD COLUMN IF NOT EXISTS away_ht INTEGER;
ALTER TABLE usa_mls.matches ADD COLUMN IF NOT EXISTS referee TEXT;
ALTER TABLE usa_mls.matches ADD COLUMN IF NOT EXISTS venue_id BIGINT;
ALTER TABLE usa_mls.matches ADD COLUMN IF NOT EXISTS venue_name TEXT;
ALTER TABLE usa_mls.matches ADD COLUMN IF NOT EXISTS venue_city TEXT;

CREATE TABLE IF NOT EXISTS usa_mls.venues (
    venue_id BIGINT PRIMARY KEY,
    name TEXT,
    city TEXT,
    country TEXT,
    latitude NUMERIC(10, 6),
    longitude NUMERIC(10, 6),
    altitude_m NUMERIC(10, 2),
    source_name TEXT NOT NULL DEFAULT 'elefant',
    retrieved_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS venues_coordinates_idx
    ON usa_mls.venues (latitude, longitude);

CREATE TABLE IF NOT EXISTS usa_mls.match_stats_xg (
    fixture_id BIGINT PRIMARY KEY REFERENCES usa_mls.matches (fixture_id),
    season INTEGER,
    home_team_id BIGINT,
    away_team_id BIGINT,
    home_xg NUMERIC(10, 4),
    away_xg NUMERIC(10, 4),
    reconciliation_status TEXT NOT NULL DEFAULT 'unmatched'
        CHECK (reconciliation_status IN ('matched', 'partial', 'unmatched')),
    source_name TEXT NOT NULL DEFAULT 'match_stats',
    retrieved_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS match_stats_xg_season_idx
    ON usa_mls.match_stats_xg (season);

CREATE INDEX IF NOT EXISTS matches_season_date_idx
    ON usa_mls.matches (season, match_date);
CREATE INDEX IF NOT EXISTS matches_date_idx
    ON usa_mls.matches (match_date);

CREATE TABLE IF NOT EXISTS usa_mls.schedule (
    fixture_id BIGINT PRIMARY KEY,
    league_id INTEGER NOT NULL,
    season INTEGER,
    match_date TIMESTAMPTZ,
    home_team_id BIGINT,
    home_team_name TEXT,
    away_team_id BIGINT,
    away_team_name TEXT,
    venue_id BIGINT,
    venue_name TEXT,
    venue_city TEXT,
    status_short TEXT DEFAULT 'NS',
    status_long TEXT,
    source_name TEXT NOT NULL DEFAULT 'elefant',
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

ALTER TABLE usa_mls.schedule ADD COLUMN IF NOT EXISTS venue_id BIGINT;
ALTER TABLE usa_mls.schedule ADD COLUMN IF NOT EXISTS venue_name TEXT;
ALTER TABLE usa_mls.schedule ADD COLUMN IF NOT EXISTS venue_city TEXT;
ALTER TABLE usa_mls.schedule ADD COLUMN IF NOT EXISTS status_short TEXT DEFAULT 'NS';
ALTER TABLE usa_mls.schedule ADD COLUMN IF NOT EXISTS status_long TEXT;

CREATE INDEX IF NOT EXISTS schedule_date_idx
    ON usa_mls.schedule (match_date);

CREATE TABLE IF NOT EXISTS usa_mls.standings (
    league_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    group_name TEXT NOT NULL,
    team_id BIGINT NOT NULL,
    team_name TEXT NOT NULL,
    rank INTEGER,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (league_id, season, group_name, team_id)
);

CREATE INDEX IF NOT EXISTS standings_season_group_rank_idx
    ON usa_mls.standings (league_id, season, group_name, rank);

CREATE TABLE IF NOT EXISTS usa_mls.match_xg (
    asa_game_id TEXT PRIMARY KEY,
    fixture_id BIGINT REFERENCES usa_mls.matches (fixture_id),
    season INTEGER,
    home_xg NUMERIC(10, 4),
    away_xg NUMERIC(10, 4),
    source_name TEXT NOT NULL DEFAULT 'ASA',
    retrieved_at TIMESTAMPTZ NOT NULL,
    reconciliation_status TEXT NOT NULL DEFAULT 'unmatched'
        CHECK (reconciliation_status IN ('unmatched', 'matched', 'ambiguous', 'rejected')),
    payload JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS match_xg_fixture_idx
    ON usa_mls.match_xg (fixture_id);

CREATE TABLE IF NOT EXISTS usa_mls.lambda_snapshots (
    fixture_id BIGINT PRIMARY KEY REFERENCES usa_mls.schedule (fixture_id),
    match_start TIMESTAMPTZ NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL,
    lambda_home NUMERIC(12, 4) NOT NULL,
    lambda_away NUMERIC(12, 4) NOT NULL,
    lambda_total NUMERIC(12, 4) NOT NULL,
    formula_version TEXT NOT NULL,
    sample JSONB NOT NULL DEFAULT '{}'::jsonb,
    frozen_at TIMESTAMPTZ,
    CHECK (lambda_home >= 0 AND lambda_away >= 0 AND lambda_total >= 0)
);

CREATE OR REPLACE FUNCTION usa_mls.guard_lambda_snapshot_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $function$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.match_start <= clock_timestamp() THEN
            RAISE EXCEPTION 'Pre-match Lambda snapshot cannot be created after kickoff';
        END IF;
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

REVOKE ALL ON FUNCTION usa_mls.guard_lambda_snapshot_immutability() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION usa_mls.guard_lambda_snapshot_immutability() TO lambda_sync;

DROP TRIGGER IF EXISTS lambda_snapshot_immutable
    ON usa_mls.lambda_snapshots;
CREATE TRIGGER lambda_snapshot_immutable
    BEFORE INSERT OR UPDATE OR DELETE ON usa_mls.lambda_snapshots
    FOR EACH ROW EXECUTE FUNCTION usa_mls.guard_lambda_snapshot_immutability();

CREATE TABLE IF NOT EXISTS usa_mls.test_results (
    test_id BIGSERIAL PRIMARY KEY,
    season INTEGER NOT NULL,
    formula_version TEXT NOT NULL,
    training_cutoff DATE NOT NULL,
    evaluation_start DATE NOT NULL,
    evaluation_end DATE NOT NULL,
    evaluated_matches INTEGER NOT NULL CHECK (evaluated_matches >= 0),
    model_poisson_deviance NUMERIC(14, 6),
    baseline_poisson_deviance NUMERIC(14, 6),
    improvement_pct NUMERIC(10, 4),
    report JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (evaluation_start <= evaluation_end),
    CHECK (training_cutoff < evaluation_start)
);
CREATE UNIQUE INDEX IF NOT EXISTS test_results_season_formula_cutoff_uidx
    ON usa_mls.test_results (season, formula_version, training_cutoff);

CREATE TABLE IF NOT EXISTS usa_mls.season_calendar (
    season_key TEXT PRIMARY KEY,
    phase_name TEXT NOT NULL,
    start_date DATE,
    end_date DATE,
    rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_name TEXT,
    source_url TEXT,
    verified_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (start_date IS NULL OR end_date IS NULL OR start_date <= end_date)
);
ALTER TABLE usa_mls.season_calendar ADD COLUMN IF NOT EXISTS source_url TEXT;

REVOKE ALL ON ALL TABLES IN SCHEMA common FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA usa_mls FROM PUBLIC;
GRANT SELECT ON ALL TABLES IN SCHEMA common TO lambda_web;
GRANT SELECT ON ALL TABLES IN SCHEMA usa_mls TO lambda_web;

ALTER DEFAULT PRIVILEGES FOR ROLE lambda_sync IN SCHEMA common
    GRANT SELECT ON TABLES TO lambda_web;
ALTER DEFAULT PRIVILEGES FOR ROLE lambda_sync IN SCHEMA usa_mls
    GRANT SELECT ON TABLES TO lambda_web;
ALTER DEFAULT PRIVILEGES FOR ROLE lambda_sync IN SCHEMA common
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE lambda_sync IN SCHEMA usa_mls
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
