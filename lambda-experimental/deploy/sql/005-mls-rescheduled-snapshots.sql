-- Preserve the immutable pre-match snapshot when a fixture is postponed.
-- A rescheduled kickoff gets a new row for the same fixture_id.
DO $migration$
DECLARE
    primary_key_name TEXT;
    primary_key_columns TEXT[];
BEGIN
    SELECT c.conname,
           array_agg(a.attname::text ORDER BY key_column.ordinality)
      INTO primary_key_name, primary_key_columns
    FROM pg_constraint AS c
    JOIN LATERAL unnest(c.conkey) WITH ORDINALITY
         AS key_column(attnum, ordinality) ON TRUE
    JOIN pg_attribute AS a
      ON a.attrelid = c.conrelid
     AND a.attnum = key_column.attnum
    WHERE c.conrelid = 'usa_mls.lambda_snapshots'::regclass
      AND c.contype = 'p'
    GROUP BY c.conname;

    IF primary_key_name IS NOT NULL
       AND primary_key_columns <> ARRAY['fixture_id', 'match_start']::TEXT[] THEN
        EXECUTE format(
            'ALTER TABLE usa_mls.lambda_snapshots DROP CONSTRAINT %I',
            primary_key_name
        );
        primary_key_name := NULL;
    END IF;

    IF primary_key_name IS NULL THEN
        ALTER TABLE usa_mls.lambda_snapshots
            ADD CONSTRAINT lambda_snapshots_pkey
            PRIMARY KEY (fixture_id, match_start);
    END IF;
END
$migration$;
