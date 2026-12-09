#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=/opt/lambda-experimental
MOCKBIN=/tmp/lambda-update-ci-mockbin
STATE=/tmp/lambda-update-ci-state
export MOCKBIN
BRANCH=feat/lambda-stage2-isolated-db
READER_PASSWORD=reader-ci-password
SYNC_PASSWORD=sync-ci-password
WEB_PASSWORD=web-ci-password
SOURCE_POSTGRES_PASSWORD=${SOURCE_POSTGRES_PASSWORD:?missing source postgres password}
LAMBDA_POSTGRES_PASSWORD=${LAMBDA_POSTGRES_PASSWORD:?missing lambda postgres password}
GITHUB_WORKSPACE=${GITHUB_WORKSPACE:?missing workspace}
LAMBDA_CI_PYTHON=${LAMBDA_CI_PYTHON:?missing CI Python executable}

[[ "$EUID" -eq 0 ]] || { echo "Run this integration test as root." >&2; exit 1; }
command -v psql >/dev/null
command -v pg_isready >/dev/null
command -v runuser >/dev/null

groupadd -f lambda-web
id postgres >/dev/null 2>&1 || useradd -r -M -s /usr/sbin/nologin postgres
id lambda-web >/dev/null 2>&1 || useradd -r -M -g lambda-web -s /usr/sbin/nologin lambda-web
id lambda-sync >/dev/null 2>&1 || useradd -r -M -g lambda-web -s /usr/sbin/nologin lambda-sync

printf '127.0.0.1:5432:postgres:postgres:%s\n127.0.0.1:5432:elefant:postgres:%s\n127.0.0.1:5433:postgres:postgres:%s\n127.0.0.1:5433:lambda:postgres:%s\n' \
  "$SOURCE_POSTGRES_PASSWORD" "$SOURCE_POSTGRES_PASSWORD" "$LAMBDA_POSTGRES_PASSWORD" "$LAMBDA_POSTGRES_PASSWORD" \
  > /tmp/lambda-update-ci-postgres.pgpass
chown postgres:postgres /tmp/lambda-update-ci-postgres.pgpass
chmod 0600 /tmp/lambda-update-ci-postgres.pgpass
export PGHOST=127.0.0.1 PGUSER=postgres PGPASSFILE=/tmp/lambda-update-ci-postgres.pgpass
unset PGPASSWORD

mkdir -p "$MOCKBIN"
cat > "$MOCKBIN/systemctl" <<'MOCK_SYSTEMCTL'
#!/usr/bin/env bash
set -Eeuo pipefail
state=${LAMBDA_CI_STATE:?}
cmd=$1
shift || true
case "$cmd" in
  cat) exit 0 ;;
  show)
    case " $* " in
      *" --property=User "*) echo lambda-web ;;
      *" --property=WorkingDirectory "*) echo "${LAMBDA_CI_ROOT}/releases/legacy-3556fef" ;;
      *" --property=Environment "*) echo "LAMBDA_MLS_DATA_DIR=${LAMBDA_CI_ROOT}/data" ;;
      *) exit 1 ;;
    esac
    ;;
  is-active|is-enabled)
    [[ ${1:-} == --quiet ]] && shift
    unit=${1:?missing unit}
    [[ -f "$state/$([[ "$cmd" == is-active ]] && echo active || echo enabled).$unit" ]]
    ;;
  enable|disable)
    now=0
    [[ ${1:-} == --now ]] && { now=1; shift; }
    for unit in "$@"; do
      if [[ "$cmd" == enable ]]; then touch "$state/enabled.$unit"; else rm -f "$state/enabled.$unit"; fi
      if [[ "$now" == 1 ]]; then
        if [[ "$cmd" == enable ]]; then touch "$state/active.$unit"; else rm -f "$state/active.$unit"; fi
      fi
    done
    ;;
  start|restart)
    for unit in "$@"; do touch "$state/active.$unit"; done
    ;;
  stop)
    for unit in "$@"; do rm -f "$state/active.$unit"; done
    ;;
  daemon-reload) ;;
  *) echo "Unexpected systemctl command: $cmd $*" >&2; exit 2 ;;
esac
MOCK_SYSTEMCTL
cat > "$MOCKBIN/systemd-analyze" <<'MOCK_SYSTEMD_ANALYZE'
#!/usr/bin/env bash
exit 0
MOCK_SYSTEMD_ANALYZE
cat > "$MOCKBIN/systemd-run" <<'MOCK_SYSTEMD_RUN'
#!/usr/bin/env bash
set -Eeuo pipefail
unit=""
env_args=()
command_args=()
while (($#)); do
  case "$1" in
    --unit=*) unit="${1#--unit=}"; shift ;;
    --setenv=*) env_args+=("${1#--setenv=}"); shift ;;
    --quiet|--wait|--collect|--property=*) shift ;;
    /*) command_args=("$@"); break ;;
    *) shift ;;
  esac
done
[[ ${#command_args[@]} -gt 0 ]] || { echo "Missing command for transient unit $unit" >&2; exit 2; }
case "$unit" in
  lambda-sync-initial)
    psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda <<'SQL'
INSERT INTO usa_mls.match_events
  (fixture_id,event_key,season,elapsed,team_id,player_id,event_type,detail,
   source_name,retrieved_at,payload)
VALUES
  (10003,'ci-preserve',2026,12,10,999,'Card','Sentinel','ci',now(),
   '{"fixture_id":10003,"event_type":"Card","detail":"Sentinel"}'::jsonb);
SQL
    pythonpath=""
    for ((i=0; i<${#env_args[@]}; i++)); do
      if [[ "${env_args[$i]}" == PYTHONPATH=* ]]; then
        pythonpath="${env_args[$i]#PYTHONPATH=}"
        env_args[$i]="PYTHONPATH=$MOCKBIN:$pythonpath"
      fi
    done
    [[ -n "$pythonpath" ]] || env_args+=("PYTHONPATH=$MOCKBIN")
    runuser -u lambda-sync -- env "${env_args[@]}" "${command_args[@]}"
    ;;
  lambda-mls-learning-initial)
    runuser -u lambda-sync -- env "${env_args[@]}" "${command_args[@]}"
    ;;
  lambda-db-backup-initial)
    # The integration container has no local PostgreSQL socket or pg_dump
    # daemon. Simulate the backup script's verified-success status row.
    psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda <<'SQL'
INSERT INTO common.job_status
  (job_name,last_started_at,last_success_at,last_finished_at,status,result,error_message,updated_at)
VALUES
  ('lambda_backup',clock_timestamp(),clock_timestamp(),clock_timestamp(),'success',
   '{"file":"lambda-ci-initial.dump","verified":true}'::jsonb,NULL,clock_timestamp())
ON CONFLICT (job_name) DO UPDATE SET
  last_started_at=EXCLUDED.last_started_at,
  last_success_at=EXCLUDED.last_success_at,
  last_finished_at=EXCLUDED.last_finished_at,
  status=EXCLUDED.status,
  result=EXCLUDED.result,
  error_message=NULL,
  updated_at=EXCLUDED.updated_at;
SQL
    ;;
  lambda-mls-calibration-initial)
    # Calibration is independently covered by its dedicated CI tests.
    ;;
  *)
    echo "Unexpected transient unit: $unit" >&2
    exit 2
    ;;
esac
MOCK_SYSTEMD_RUN
cat > "$MOCKBIN/sitecustomize.py" <<'MOCK_ASA'
import json
from urllib.request import urlopen as _real_urlopen

class _Response:
    status = 200
    def __init__(self, payload):
        self.body = json.dumps(payload).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self, limit=-1):
        return self.body if limit < 0 else self.body[:limit]

def _asa_ci_urlopen(request, timeout=20):
    url = request.full_url if hasattr(request, "full_url") else str(request)
    if url.rstrip("/").endswith("/teams"):
        payload = {"data": [
            {"team_id": 10, "team_name": "San Diego FC"},
            {"team_id": 20, "team_name": "Vancouver Whitecaps FC"}
        ]}
    elif "/games/xgoals?" in url:
        season = url.split("season_name=")[-1]
        payload = {"data": [{
            "game_id": "asa-ci-" + season,
            "home_team_xgoals": 1.2,
            "away_team_xgoals": 0.8
        }]}
    elif "/games?" in url:
        season = url.split("season_name=")[-1]
        games = [{
            "game_id": "asa-ci-" + season,
            "home_team_id": 10,
            "away_team_id": 20,
            "date_time_utc": season + "-12-07T20:00:00Z",
            "status": "fulltime",
            "home_score": 1,
            "away_score": 0,
            "knockout_game": False
        }]
        if season == "2026":
            games.extend([
                {
                    "game_id": "asa-ci-2026-b",
                    "home_team_id": 10,
                    "away_team_id": 20,
                    "date_time_utc": "2026-12-06T20:00:00Z",
                    "status": "fulltime",
                    "home_score": 0,
                    "away_score": 0,
                    "knockout_game": False
                },
                {
                    "game_id": "asa-ci-2026-playoff",
                    "home_team_id": 10,
                    "away_team_id": 20,
                    "date_time_utc": "2026-12-05T20:00:00Z",
                    "status": "fulltime",
                    "home_score": 2,
                    "away_score": 1,
                    "knockout_game": True
                }
            ])
        payload = {"data": games}
    else:
        raise AssertionError("Unexpected ASA CI request: " + url)
    return _Response(payload)

import urllib.request
urllib.request.urlopen = _asa_ci_urlopen
MOCK_ASA
cat > "$MOCKBIN/curl" <<'MOCK_CURL'
#!/usr/bin/env bash
set -Eeuo pipefail
url=${!#}
case "$url" in
  */health) echo '{"status":"ok"}' ;;
  */api/v1/mls/standings/west) echo '{"database":"connected_read_only","data":[{"id":10}]}' ;;
  */api/v1/mls/teams/*)
    echo '{"database":"connected_read_only","data":{"team_id":10,"next_three":[{"fixture_id":10002,"lambda_team":"1.0","lambda_opponent":"0.8","lambda_total":"1.8"}],"last_five":[]}}'
    ;;
  *) echo "Unexpected mocked URL: $url" >&2; exit 2 ;;
esac
MOCK_CURL
chmod 0755 "$MOCKBIN/"*

export PATH="$MOCKBIN:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
psql -X -v ON_ERROR_STOP=1 -p 5432 -d postgres -Atqc "SELECT 1 FROM pg_database WHERE datname='elefant'" | grep -qx 1 || \
  psql -X -v ON_ERROR_STOP=1 -p 5432 -d postgres -c "CREATE DATABASE elefant"
psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant <<SQL
DO \$role\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='cartelinho_reader') THEN
    CREATE ROLE cartelinho_reader LOGIN PASSWORD '$READER_PASSWORD';
  END IF;
END
\$role\$;
ALTER ROLE cartelinho_reader PASSWORD '$READER_PASSWORD';
CREATE TABLE IF NOT EXISTS public.venues (
  venue_id BIGINT PRIMARY KEY, name TEXT, city TEXT, country TEXT,
  latitude NUMERIC, longitude NUMERIC, altitude NUMERIC
);
CREATE TABLE IF NOT EXISTS public.fixtures (
  fixture_id BIGINT PRIMARY KEY, league_id INTEGER, season INTEGER,
  match_date TIMESTAMPTZ, home_team_id BIGINT, home_team_name TEXT,
  away_team_id BIGINT, away_team_name TEXT, venue_id BIGINT REFERENCES public.venues(venue_id),
  venue_name TEXT, venue_city TEXT, status_short TEXT, status_long TEXT, round TEXT
);
CREATE TABLE IF NOT EXISTS public.fixtures_history (
  fixture_id BIGINT PRIMARY KEY, league_id INTEGER, season INTEGER,
  match_date TIMESTAMPTZ, status_short TEXT, home_team_id BIGINT,
  home_team_name TEXT, away_team_id BIGINT, away_team_name TEXT,
  home_goals INTEGER, away_goals INTEGER, home_ht INTEGER, away_ht INTEGER,
  referee TEXT, venue_id BIGINT, venue_name TEXT, venue_city TEXT, round TEXT
);
CREATE TABLE IF NOT EXISTS public.standings (
  league_id INTEGER, season INTEGER, group_name TEXT, team_id BIGINT,
  team_name TEXT, rank INTEGER
);
CREATE TABLE IF NOT EXISTS public.teams (
  team_id BIGINT PRIMARY KEY, team_name TEXT, logo TEXT,
  venue_id BIGINT REFERENCES public.venues(venue_id)
);
CREATE TABLE IF NOT EXISTS public.match_stats (
  fixture_id BIGINT, team_id BIGINT, team_name TEXT,
  expected_goals NUMERIC, created_at TIMESTAMPTZ, goals_prevented NUMERIC
);
CREATE TABLE IF NOT EXISTS public.match_events (
  fixture_id BIGINT, elapsed INTEGER, elapsed_extra INTEGER,
  team_id BIGINT, player_id BIGINT, player_name TEXT,
  assist_id BIGINT, assist_name TEXT, type TEXT, detail TEXT,
  comments TEXT, internal_secret TEXT
);
TRUNCATE public.fixtures, public.fixtures_history, public.standings,
         public.teams, public.match_stats, public.venues, public.match_events;
INSERT INTO public.venues VALUES (7,'Stadium','City','USA',1.0,2.0,3.0);
INSERT INTO public.fixtures VALUES
  (10001,253,2026,now()-interval '1 day',10,'Home',20,'Away',7,'Stadium','City','FT','Match Finished','Regular Season - 1'),
  (10002,253,2027,now()+interval '2 days',10,'Home',20,'Away',7,'Stadium','City','NS','Not Started','Regular Season - 1');
INSERT INTO public.fixtures_history
SELECT 20000 + season,253,season,
       make_date(season,12,7)::timestamptz + interval '20 hours',
       'FT',10,'San Diego',20,'Vancouver Whitecaps',1,0,1,0,
       'Test Referee',7,'Stadium','City','Regular Season - 1'
FROM generate_series(2018,2025) AS season;
INSERT INTO public.fixtures_history VALUES
  (10001,253,2026,'2026-12-07 20:00:00+00','FT',10,'San Diego',20,'Vancouver Whitecaps',1,0,1,0,'Test Referee',7,'Stadium','City','Regular Season - 1'),
  (10003,253,2026,'2026-12-06 20:00:00+00','FT',10,'San Diego',20,'Vancouver Whitecaps',0,0,0,0,'Test Referee',7,'Stadium','City','Regular Season - 1'),
  (10004,253,2026,'2026-12-05 20:00:00+00','FT',10,'San Diego',20,'Vancouver Whitecaps',2,1,1,0,'Test Referee',7,'Stadium','City','Regular Season - 1');
INSERT INTO public.standings VALUES (253,2026,'Western Conference',10,'Home',1);
INSERT INTO public.teams VALUES
  (10,'Home','https://example.test/home.png',7),
  (20,'Away','https://example.test/away.png',7);
INSERT INTO public.match_stats VALUES (10001,10,'Home',1.1,now(),NULL),(10001,20,'Away',0.7,now(),NULL);
INSERT INTO public.match_events VALUES
  (10001,73,2,10,101,'Home Player',NULL,NULL,'Goal','Normal Goal',NULL,'private'),
  (10001,73,2,10,101,'Home Player',NULL,NULL,'Goal','Normal Goal',NULL,'private');
-- CI fixture only: model a PostgreSQL 14 source whose public schema is locked down.
-- This is an isolated container, not the user's Elephant database.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE elefant TO cartelinho_reader;
GRANT USAGE ON SCHEMA public TO cartelinho_reader;
GRANT SELECT ON public.fixtures, public.fixtures_history, public.standings,
                public.teams, public.match_stats, public.venues TO cartelinho_reader;
REVOKE ALL ON public.match_events FROM cartelinho_reader;
SQL

psql -X -v ON_ERROR_STOP=1 -p 5433 -d postgres <<SQL
DO \$roles\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lambda_sync') THEN
    CREATE ROLE lambda_sync LOGIN PASSWORD '$SYNC_PASSWORD';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lambda_web') THEN
    CREATE ROLE lambda_web LOGIN PASSWORD '$WEB_PASSWORD';
  END IF;
END
\$roles\$;
ALTER ROLE lambda_sync PASSWORD '$SYNC_PASSWORD';
ALTER ROLE lambda_web PASSWORD '$WEB_PASSWORD';
ALTER ROLE lambda_sync SET default_transaction_read_only = off;
ALTER ROLE lambda_web SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE postgres TO lambda_sync;
GRANT CONNECT ON DATABASE postgres TO lambda_web;
SQL

for cycle in 1 2; do
  echo "=== UPDATE + ROLLBACK CYCLE $cycle (baseline 3556fef) ==="
  psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant -c \
    "UPDATE public.match_events SET detail='Normal Goal' WHERE fixture_id=10001"
  rm -rf "$ROOT" "$STATE"
  mkdir -p "$STATE"
  psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant -c "REVOKE ALL ON public.match_events FROM cartelinho_reader"
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d postgres -c "DROP DATABASE IF EXISTS lambda WITH (FORCE)"
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d postgres -c "CREATE DATABASE lambda OWNER lambda_sync"
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d postgres -c "GRANT CONNECT ON DATABASE lambda TO lambda_sync, lambda_web"

  git config --global --add safe.directory "$GITHUB_WORKSPACE"
  git -C "$GITHUB_WORKSPACE" update-ref "refs/heads/$BRANCH" HEAD
  git clone --shared --branch "$BRANCH" "$GITHUB_WORKSPACE" "$ROOT"
  git -C "$ROOT" remote set-url origin "$GITHUB_WORKSPACE"
  mkdir -p "$ROOT/releases" "$ROOT/data" "$ROOT/secrets" "$ROOT/update-backups" "$ROOT/.venv/bin"
  ln -s "$LAMBDA_CI_PYTHON" "$ROOT/.venv/bin/python"
  stage=$(mktemp -d "$ROOT/.baseline.XXXXXX")
  git -C "$ROOT" archive 3556fef lambda-experimental | tar -x -C "$stage"
  mv "$stage/lambda-experimental" "$ROOT/releases/legacy-3556fef"
  rmdir "$stage"
  printf '3556fef\n' > "$ROOT/releases/legacy-3556fef/.lambda-commit"
  ln -sfn "$ROOT/releases/legacy-3556fef" "$ROOT/current"
  printf 'baseline-data\n' > "$ROOT/data/retained.txt"

  install -d -o root -g lambda-web -m 0750 "$ROOT/secrets"
  printf '127.0.0.1:5432:elefant:cartelinho_reader:%s\n' "$READER_PASSWORD" > "$ROOT/secrets/source.pgpass"
  printf '127.0.0.1:5433:lambda:lambda_sync:%s\n' "$SYNC_PASSWORD" > "$ROOT/secrets/lambda-sync.pgpass"
  printf '127.0.0.1:5433:lambda:lambda_web:%s\n' "$WEB_PASSWORD" > "$ROOT/secrets/lambda-web.pgpass"
  chown lambda-sync:lambda-web "$ROOT/secrets/source.pgpass" "$ROOT/secrets/lambda-sync.pgpass"
  chown lambda-web:lambda-web "$ROOT/secrets/lambda-web.pgpass"
  chmod 0600 "$ROOT/secrets/"*.pgpass
  export PGPASSFILE="$ROOT/secrets/lambda-sync.pgpass"
  export PGUSER=lambda_sync
  git -C "$ROOT" show 3556fef:lambda-experimental/deploy/sql/001-lambda-schema.sql | \
    psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda
  git -C "$ROOT" show 3556fef:lambda-experimental/deploy/sql/002-mls-calendar-2027.sql | \
    psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda
  export PGUSER=postgres
  export PGPASSFILE=/tmp/lambda-update-ci-postgres.pgpass
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -c "REVOKE ALL ON DATABASE lambda FROM PUBLIC; REVOKE ALL ON SCHEMA public FROM PUBLIC; REVOKE ALL ON SCHEMA public FROM lambda_sync; REVOKE ALL ON SCHEMA public FROM lambda_web"
  export PGUSER=lambda_sync
  export PGPASSFILE="$ROOT/secrets/lambda-sync.pgpass"
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda <<'SQL'
INSERT INTO usa_mls.matches
  (fixture_id, league_id, season, match_date, status_short,
   home_team_id, home_team_name, away_team_id, away_team_name, home_goals, away_goals)
VALUES
 (10001,253,2026,now()-interval '1 day','FT',10,'Home',20,'Away',1,0),
 (10003,253,2026,now()-interval '2 days','FT',10,'Home',20,'Away',0,0);
INSERT INTO usa_mls.schedule
  (fixture_id, league_id, season, match_date, home_team_id, home_team_name,
   away_team_id, away_team_name)
VALUES (10002,253,2027,now()+interval '2 days',10,'Home',20,'Away');
INSERT INTO usa_mls.standings
  (league_id, season, group_name, team_id, team_name, rank)
VALUES (253,2026,'Western Conference',10,'Home',1);
INSERT INTO usa_mls.teams (team_id, team_name, logo, venue_id)
VALUES (10,'Home','https://example.test/home.png',7);
INSERT INTO common.sync_journal (source_name, status, details)
VALUES ('elefant+ASA','completed',
        '{"source_match_count":2,"lambda_match_count":2}'::jsonb);
SQL
  export PGUSER=postgres
  export PGPASSFILE=/tmp/lambda-update-ci-postgres.pgpass

  for unit in lambda-mls-web.service lambda-mls-learning.service lambda-mls-learning.timer \
              lambda-sync.service lambda-sync.timer lambda-db-backup.service lambda-db-backup.timer \
              lambda-mls-calibration.service lambda-mls-calibration.timer; do
    printf '[Unit]\nDescription=CI fixture %s\n' "$unit" > "/etc/systemd/system/$unit"
  done
  mkdir -p /etc/systemd/system/lambda-mls-web.service.d /etc/systemd/system/lambda-mls-learning.service.d
  for unit in lambda-mls-web.service lambda-mls-learning.service lambda-mls-learning.timer \
              lambda-sync.timer lambda-db-backup.timer lambda-mls-calibration.timer; do
    touch "$STATE/active.$unit" "$STATE/enabled.$unit"
  done
  for unit in lambda-mls-web.service lambda-mls-learning.service lambda-sync.service \
              lambda-db-backup.service lambda-mls-calibration.service postgresql@14-lambda.service; do
    touch "$STATE/active.$unit"
  done

  export LAMBDA_CI_STATE="$STATE"
  export LAMBDA_CI_ROOT="$ROOT"
  export LAMBDA_EXPERIMENTAL_ROOT="$ROOT"
  export LAMBDA_EXPERIMENTAL_BRANCH="$BRANCH"
  bash "$ROOT/lambda-experimental/deploy/update-existing-install.sh"

  # Source reader initially lacked every match_events privilege; updater grants
  # only the eleven approved columns and leaves table-level/other-column access off.
  psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant -Atqc \
    "SELECT bool_and(has_column_privilege('cartelinho_reader','public.match_events',column_name,'SELECT')) FROM unnest(ARRAY['fixture_id','elapsed','elapsed_extra','team_id','player_id','player_name','assist_id','assist_name','type','detail','comments']) AS required(column_name)" | grep -qx t
  psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant -Atqc \
    "SELECT NOT has_table_privilege('cartelinho_reader','public.match_events','SELECT') AND NOT has_column_privilege('cartelinho_reader','public.match_events','internal_secret','SELECT')" | grep -qx t
  for table in fixtures fixtures_history standings teams match_stats venues; do
    psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant -Atqc \
      "SELECT has_table_privilege('cartelinho_reader','public.$table','SELECT')" | grep -qx t
  done
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT has_table_privilege('lambda_web','usa_mls.match_events','SELECT') AND NOT has_table_privilege('lambda_web','usa_mls.match_events','INSERT') AND has_table_privilege('lambda_sync','usa_mls.match_events','INSERT')" | grep -qx t

  # The updater's initial transient job above executes the real sync_mls()
  # end-to-end. Confirm duplicate source rows collapsed to one event and that
  # the fixture with no source events retained its existing Lambda-only event.
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT count(*) || ':' || min(detail) FROM usa_mls.match_events WHERE fixture_id=10001" | grep -qx '1:Normal Goal'
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT count(*) || ':' || min(detail) FROM usa_mls.match_events WHERE fixture_id=10003" | grep -qx '1:Sentinel'
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT count(*) FROM common.raw_source_records WHERE entity_type='match_events' AND payload->>'fixture_id'='10001'" | grep -qx 1
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda <<'SQL'
DO $competition$
BEGIN
  IF (SELECT count(*) FROM usa_mls.matches WHERE competition_phase='regular_season') <> 10 THEN
    RAISE EXCEPTION 'ASA regular-season classification count did not sync';
  END IF;
  IF (SELECT count(*) FROM usa_mls.matches WHERE competition_phase='playoff') <> 1 THEN
    RAISE EXCEPTION 'ASA knockout_game playoff classification did not sync';
  END IF;
  IF (SELECT competition_phase FROM usa_mls.matches WHERE fixture_id=10004) <> 'playoff' THEN
    RAISE EXCEPTION 'ASA knockout_game did not override the misleading regular-season round';
  END IF;
  IF (SELECT count(*) FROM usa_mls.schedule WHERE competition_phase='regular_season') <> 2 THEN
    RAISE EXCEPTION 'MLS provisional/future schedule classification did not sync';
  END IF;
  IF EXISTS (SELECT 1 FROM usa_mls.matches WHERE competition_phase='unknown') THEN
    RAISE EXCEPTION 'ASA fixture classification left an unexpected unknown row';
  END IF;
END
$competition$;
SQL

  # Correct the source event and run the complete sync_mls() again. The event
  # set for 10001 must be replaced, not appended; 10003 must remain untouched.
  psql -X -v ON_ERROR_STOP=1 -p 5432 -d elefant -c \
    "UPDATE public.match_events SET detail='Corrected Goal' WHERE fixture_id=10001"
  runuser -u lambda-sync -- env \
    PYTHONPATH="$MOCKBIN:$ROOT/current:$ROOT/current/src" \
    LAMBDA_SOURCE_PGPASSFILE="$ROOT/secrets/source.pgpass" \
    LAMBDA_SYNC_PGPASSFILE="$ROOT/secrets/lambda-sync.pgpass" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    "$ROOT/.venv/bin/python" -m backend.platform.sync.mls_sync
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT count(*) || ':' || min(detail) FROM usa_mls.match_events WHERE fixture_id=10001" | grep -qx '1:Corrected Goal'
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT count(*) || ':' || min(detail) FROM usa_mls.match_events WHERE fixture_id=10003" | grep -qx '1:Sentinel'
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda -Atqc \
    "SELECT count(*) FROM common.raw_source_records WHERE entity_type='match_events' AND payload->>'fixture_id'='10001'" | grep -qx 1
  echo "Full sync_mls() passed on install and after event correction; duplicates collapsed and empty-source fixture preserved."
  # Verify the exact server release code (3556fef) can still read and write
  # snapshots after additive migration 005, before exercising rollback.
  LEGACY_STAGE=$(mktemp -d "$ROOT/.legacy-3556fef.XXXXXX")
  git -C "$ROOT" archive 3556fef lambda-experimental | tar -x -C "$LEGACY_STAGE"
  LEGACY_PROJECT=$(find "$LEGACY_STAGE" -type f -path '*/backend/leagues/mls/snapshots.py' -print -quit | sed 's#/backend/leagues/mls/snapshots.py$##')
  [[ -n "$LEGACY_PROJECT" ]] || { echo "Could not locate release 3556fef Python package." >&2; exit 1; }
  psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda <<'SQL'
INSERT INTO usa_mls.schedule
  (fixture_id,league_id,season,match_date,status_short)
VALUES (10099,253,2027,clock_timestamp()+interval '3 days','NS')
ON CONFLICT (fixture_id) DO UPDATE SET match_date=EXCLUDED.match_date;
INSERT INTO usa_mls.lambda_snapshots
  (fixture_id,match_start,calculated_at,lambda_home,lambda_away,lambda_total,formula_version)
VALUES (10099,clock_timestamp()+interval '3 days',clock_timestamp(),1.1,0.9,2.0,'compat-3556fef')
ON CONFLICT (fixture_id) DO UPDATE SET
  match_start=EXCLUDED.match_start, calculated_at=EXCLUDED.calculated_at,
  lambda_home=EXCLUDED.lambda_home, lambda_away=EXCLUDED.lambda_away,
  lambda_total=EXCLUDED.lambda_total, formula_version=EXCLUDED.formula_version
WHERE usa_mls.lambda_snapshots.frozen_at IS NULL
  AND usa_mls.lambda_snapshots.match_start > clock_timestamp();
SQL
  env \
    PGPASSFILE="$ROOT/secrets/lambda-web.pgpass" \
    PYTHONPATH="$LEGACY_PROJECT:$LEGACY_PROJECT/src" \
    "$LAMBDA_CI_PYTHON" - <<'PY'
import psycopg2
from backend.leagues.mls.snapshots import read_database_snapshot

connection = psycopg2.connect(
    "host=127.0.0.1 port=5433 dbname=lambda user=lambda_web"
)
try:
    with connection.cursor() as cursor:
        snapshot = read_database_snapshot(cursor, 10099)
        assert snapshot is not None
        assert snapshot["formula_version"] == "compat-3556fef"
        assert round(snapshot["lambda_total"], 4) == 2.0
finally:
    connection.close()
PY
  rm -rf "$LEGACY_STAGE"
  echo "Server release 3556fef snapshot reader passed against the migrated database."
  bash "$ROOT/current/deploy/rollback-existing-install.sh"
  [[ "$(readlink -f "$ROOT/current")" == "$ROOT/releases/legacy-3556fef" ]]
  [[ "$(cat "$ROOT/current/.lambda-commit")" == 3556fef ]]
  [[ -f "$ROOT/data/retained.txt" ]]
  [[ -f "$STATE/active.lambda-db-backup.timer" && -f "$STATE/enabled.lambda-db-backup.timer" ]]
  [[ -f "$STATE/active.lambda-sync.timer" && -f "$STATE/enabled.lambda-sync.timer" ]]
  [[ -f "$STATE/active.lambda-mls-learning.timer" && -f "$STATE/enabled.lambda-mls-learning.timer" ]]
  echo "Cycle $cycle passed: real updater + manual rollback restored 3556fef and all saved timer states."
done

rm -rf "$ROOT" "$MOCKBIN" "$STATE" /tmp/lambda-update-ci-postgres.pgpass
rm -f /etc/systemd/system/lambda-mls-web.service /etc/systemd/system/lambda-mls-learning.service \
      /etc/systemd/system/lambda-mls-learning.timer /etc/systemd/system/lambda-sync.service \
      /etc/systemd/system/lambda-sync.timer /etc/systemd/system/lambda-db-backup.service \
      /etc/systemd/system/lambda-db-backup.timer /etc/systemd/system/lambda-mls-calibration.service \
      /etc/systemd/system/lambda-mls-calibration.timer
rm -rf /etc/systemd/system/lambda-mls-web.service.d /etc/systemd/system/lambda-mls-learning.service.d
echo "Both updater/rollback cycles passed."
