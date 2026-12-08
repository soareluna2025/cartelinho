-- Persist the source round and explicit competition phase without changing display rows.
-- Unknown or unrecognized rounds are excluded from modelling until classified.
ALTER TABLE usa_mls.matches
    ADD COLUMN IF NOT EXISTS round TEXT;
ALTER TABLE usa_mls.matches
    ADD COLUMN IF NOT EXISTS competition_phase TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE usa_mls.schedule
    ADD COLUMN IF NOT EXISTS round TEXT;
ALTER TABLE usa_mls.schedule
    ADD COLUMN IF NOT EXISTS competition_phase TEXT NOT NULL DEFAULT 'unknown';

DO $constraints$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'matches_competition_phase_check'
          AND conrelid = 'usa_mls.matches'::regclass
    ) THEN
        ALTER TABLE usa_mls.matches
            ADD CONSTRAINT matches_competition_phase_check
            CHECK (competition_phase IN ('regular_season', 'playoff', 'cup', 'unknown'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'schedule_competition_phase_check'
          AND conrelid = 'usa_mls.schedule'::regclass
    ) THEN
        ALTER TABLE usa_mls.schedule
            ADD CONSTRAINT schedule_competition_phase_check
            CHECK (competition_phase IN ('regular_season', 'playoff', 'cup', 'unknown'));
    END IF;
END
$constraints$;

CREATE INDEX IF NOT EXISTS matches_regular_season_date_idx
    ON usa_mls.matches (league_id, competition_phase, match_date);
CREATE INDEX IF NOT EXISTS schedule_regular_season_date_idx
    ON usa_mls.schedule (league_id, competition_phase, match_date);

GRANT SELECT ON usa_mls.matches, usa_mls.schedule TO lambda_web;
GRANT SELECT, INSERT, UPDATE, DELETE ON usa_mls.matches, usa_mls.schedule TO lambda_sync;
