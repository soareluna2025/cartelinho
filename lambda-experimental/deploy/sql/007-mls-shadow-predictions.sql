-- Immutable daily shadow snapshots; isolated Lambda database only.
CREATE TABLE IF NOT EXISTS usa_mls.shadow_predictions (
    fixture_id BIGINT NOT NULL REFERENCES usa_mls.matches (fixture_id),
    kickoff TIMESTAMPTZ NOT NULL,
    prediction_role TEXT NOT NULL CHECK (prediction_role IN ('active', 'candidate')),
    formula_version TEXT NOT NULL,
    snapshot_at TIMESTAMPTZ NOT NULL,
    lambda_home DOUBLE PRECISION NOT NULL CHECK (lambda_home > 0),
    lambda_away DOUBLE PRECISION NOT NULL CHECK (lambda_away > 0),
    baseline_home DOUBLE PRECISION NOT NULL CHECK (baseline_home > 0),
    baseline_away DOUBLE PRECISION NOT NULL CHECK (baseline_away > 0),
    actual_home_goals INTEGER,
    actual_away_goals INTEGER,
    scored_at TIMESTAMPTZ,
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (fixture_id, kickoff, prediction_role, formula_version)
);
CREATE INDEX IF NOT EXISTS shadow_predictions_unscored_idx
    ON usa_mls.shadow_predictions (kickoff, fixture_id)
    WHERE actual_home_goals IS NULL;
ALTER TABLE usa_mls.shadow_predictions OWNER TO lambda_sync;
REVOKE ALL ON TABLE usa_mls.shadow_predictions FROM PUBLIC;
GRANT SELECT ON TABLE usa_mls.shadow_predictions TO lambda_web;
GRANT SELECT, INSERT, UPDATE ON TABLE usa_mls.shadow_predictions TO lambda_sync;
