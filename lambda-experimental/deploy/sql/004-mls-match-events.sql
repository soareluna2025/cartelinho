-- Additive, idempotent destination migration for source public.match_events.
-- Executed only in the isolated PostgreSQL 14/lambda database as lambda_sync.

CREATE TABLE IF NOT EXISTS usa_mls.match_events (
    fixture_id BIGINT NOT NULL REFERENCES usa_mls.matches (fixture_id),
    event_key TEXT NOT NULL,
    season INTEGER,
    elapsed INTEGER,
    elapsed_extra INTEGER,
    team_id BIGINT,
    player_id BIGINT,
    player_name TEXT,
    assist_id BIGINT,
    assist_name TEXT,
    event_type TEXT,
    detail TEXT,
    comments TEXT,
    source_name TEXT NOT NULL DEFAULT 'elefant',
    retrieved_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL,
    PRIMARY KEY (fixture_id, event_key)
);

CREATE INDEX IF NOT EXISTS match_events_fixture_time_idx
    ON usa_mls.match_events (fixture_id, elapsed, elapsed_extra);

CREATE INDEX IF NOT EXISTS match_events_team_player_idx
    ON usa_mls.match_events (team_id, player_id);

-- The updater applies migrations as postgres; set explicit ownership and grants
-- so the dedicated sync and web roles work regardless of the migration runner.
ALTER TABLE usa_mls.match_events OWNER TO lambda_sync;
REVOKE ALL ON TABLE usa_mls.match_events FROM PUBLIC;
GRANT SELECT ON TABLE usa_mls.match_events TO lambda_web;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE usa_mls.match_events TO lambda_sync;
