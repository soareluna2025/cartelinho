#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ROOT=/opt/lambda-experimental
BRANCH=feat/lambda-stage2-isolated-db
VENV=$ROOT/.venv
PG_VERSION=14
PG_CLUSTER=lambda
PG_PORT=5433
SOURCE_PORT=5432
CONFIG=/etc/postgresql/14/lambda/postgresql.conf
AUTO_CONFIG=/var/lib/postgresql/14/lambda/postgresql.auto.conf
WEB_USER=lambda-web
SYNC_USER=lambda-sync
WEB_ROLE=lambda_web
SYNC_ROLE=lambda_sync
SOURCE_ROLE=cartelinho_reader
SECRETS=$ROOT/secrets
BACKUPS=$ROOT/db-setup-backups
BACKUP_DIR=
STAGE=
CONFIG_CHANGED=0
STARTED_BY_SCRIPT=0
KEEP_CLUSTER=0
SYSTEMD_CHANGED=0
BACKUP_TIMER_WAS_ACTIVE=0
BACKUP_TIMER_WAS_ENABLED=0

fail() { printf 'Lambda PostgreSQL setup: %s\n' "$1" >&2; exit 1; }

cluster_state() {
    pg_lsclusters --no-header | awk -v version="$1" -v cluster="$2" '$1 == version && $2 == cluster {print $4; exit}'
}

on_exit() {
    local rc=$1
    if [[ "$rc" -ne 0 && "$SYSTEMD_CHANGED" -eq 1 && "$KEEP_CLUSTER" -eq 0 && -n "$BACKUP_DIR" ]]; then
        for unit in lambda-db-backup.service lambda-db-backup.timer lambda-sync.service lambda-sync.timer; do
            if [[ -f "$BACKUP_DIR/$unit" ]]; then
                cp -a "$BACKUP_DIR/$unit" "/etc/systemd/system/$unit"
            elif [[ -f "$BACKUP_DIR/$unit.absent" ]]; then
                rm -f "/etc/systemd/system/$unit"
            fi
        done
        systemctl daemon-reload >/dev/null 2>&1 || true
        if [[ "$BACKUP_TIMER_WAS_ENABLED" -eq 1 ]]; then systemctl enable lambda-db-backup.timer >/dev/null 2>&1 || true; else systemctl disable lambda-db-backup.timer >/dev/null 2>&1 || true; fi
        if [[ "$BACKUP_TIMER_WAS_ACTIVE" -eq 1 ]]; then systemctl start lambda-db-backup.timer >/dev/null 2>&1 || true; else systemctl stop lambda-db-backup.timer >/dev/null 2>&1 || true; fi
        printf 'Lambda PostgreSQL setup: previous systemd units and backup timer state restored.\n' >&2
    fi
    if [[ "$rc" -ne 0 && "$CONFIG_CHANGED" -eq 1 && "$KEEP_CLUSTER" -eq 0 ]]; then
        if [[ "$STARTED_BY_SCRIPT" -eq 1 ]]; then
            pg_ctlcluster "$PG_VERSION" "$PG_CLUSTER" stop || true
        fi
        if [[ -n "$BACKUP_DIR" && -f "$BACKUP_DIR/postgresql.conf" ]]; then
            cp -a "$BACKUP_DIR/postgresql.conf" "$CONFIG"
            if [[ -f "$BACKUP_DIR/postgresql.auto.conf" ]]; then
                cp -a "$BACKUP_DIR/postgresql.auto.conf" "$AUTO_CONFIG"
            fi
        fi
        printf 'Lambda PostgreSQL setup: original 14/lambda config restored.\n' >&2
    fi
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then rm -rf "$STAGE"; fi
    exit "$rc"
}
trap 'on_exit $?' EXIT

[[ "$EUID" -eq 0 ]] || fail "Run with sudo/root."
[[ -d "$ROOT/.git" ]] || fail "Git repository not found at $ROOT."
[[ -x "$VENV/bin/python" ]] || fail "Approved virtualenv missing at $VENV."
[[ -f "$ROOT/.pgpass" ]] || fail "Existing source passfile $ROOT/.pgpass not found."
[[ "$(stat -c '%a' "$ROOT/.pgpass")" == 600 ]] || fail "Existing source passfile must have mode 0600."
id "$WEB_USER" >/dev/null 2>&1 || fail "Existing lambda-web system account not found."
getent group "$WEB_USER" >/dev/null 2>&1 || fail "Existing lambda-web group not found."
[[ -f "$CONFIG" ]] || fail "Existing PostgreSQL 14/lambda configuration not found."
for command_name in pg_lsclusters pg_conftool pg_ctlcluster pg_isready psql pg_dump pg_restore openssl runuser git tar systemctl; do
    command -v "$command_name" >/dev/null 2>&1 || fail "Required command missing: $command_name."
done

MAIN_BEFORE=$(cluster_state 14 main)
[[ "$MAIN_BEFORE" == online ]] || fail "PostgreSQL 14/main is not online; refusing to alter or restart it."
[[ "$(cluster_state 14 lambda)" != "" ]] || fail "Existing PostgreSQL 14/lambda cluster not found; it will not be recreated."
pg_isready -h 127.0.0.1 -p "$SOURCE_PORT" -d elefant >/dev/null || fail "Source database elefant on 5432 is not ready."
runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT 1 FROM pg_roles WHERE rolname='$SOURCE_ROLE'" | grep -qx 1 || fail "Source read-only role cartelinho_reader is missing."

for column in fixture_id league_id season match_date home_team_id home_team_name away_team_id away_team_name venue_id venue_name venue_city; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='fixtures' AND column_name='$column')")
    [[ "$exists" == t ]] || fail "Required source column public.fixtures.$column is missing."
done
for column in team_id logo venue_id; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='teams' AND column_name='$column')")
    [[ "$exists" == t ]] || fail "Required source column public.teams.$column is missing."
done
for table_name in fixtures_history standings match_stats venues match_events; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='$table_name')")
    [[ "$exists" == t ]] || fail "Required source table public.$table_name is missing."
done
for column in fixture_id league_id season match_date status_short home_team_id away_team_id home_goals away_goals; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='fixtures_history' AND column_name='$column')")
    [[ "$exists" == t ]] || fail "Required source column public.fixtures_history.$column is missing."
done
for column in league_id season group_name team_id team_name rank; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='standings' AND column_name='$column')")
    [[ "$exists" == t ]] || fail "Required source column public.standings.$column is missing."
done
for column in fixture_id elapsed elapsed_extra team_id player_id player_name assist_id assist_name type detail comments; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='match_events' AND column_name='$column')")
    [[ "$exists" == t ]] || fail "Required source column public.match_events.$column is missing."
done
for column in fixture_id team_id team_name expected_goals created_at goals_prevented; do
    exists=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='match_stats' AND column_name='$column')")
    [[ "$exists" == t ]] || fail "Required source column public.match_stats.$column is missing."
done

# Grant database-wide read access while denying persistent writes and schema creation.
# PostgreSQL grants TEMPORARY to PUBLIC by default; this session-local privilege cannot
# be revoked for one role without changing the shared PUBLIC ACL, which is out of scope.
# All source-database operations below change only cartelinho_reader ACLs; no source rows,
# persistent objects, schemas, or shared PUBLIC privileges are changed.
runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p "$SOURCE_PORT" -d elefant <<'SQL'
DO $readonly_access$
DECLARE
    reader_oid OID;
    schema_record RECORD;
    relation_record RECORD;
    column_list TEXT;
BEGIN
    SELECT oid INTO reader_oid
    FROM pg_catalog.pg_roles
    WHERE rolname = 'cartelinho_reader';

    IF reader_oid IS NULL THEN
        RAISE EXCEPTION 'Source role cartelinho_reader does not exist';
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_catalog.pg_roles
        WHERE oid = reader_oid
          AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
    ) THEN
        RAISE EXCEPTION 'cartelinho_reader has elevated role attributes; refusing a read-only setup';
    END IF;

    IF EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members WHERE member = reader_oid) THEN
        RAISE EXCEPTION 'cartelinho_reader inherits another role; refusing possible inherited write access';
    END IF;

    IF EXISTS (SELECT 1 FROM pg_catalog.pg_class WHERE relowner = reader_oid)
       OR EXISTS (SELECT 1 FROM pg_catalog.pg_namespace WHERE nspowner = reader_oid)
       OR EXISTS (SELECT 1 FROM pg_catalog.pg_database WHERE datdba = reader_oid) THEN
        RAISE EXCEPTION 'cartelinho_reader owns source objects; ownership would bypass read-only ACLs';
    END IF;

    EXECUTE 'GRANT CONNECT ON DATABASE elefant TO cartelinho_reader';
    EXECUTE 'REVOKE CREATE, TEMPORARY ON DATABASE elefant FROM cartelinho_reader';

    FOR schema_record IN
        SELECT oid, nspname
        FROM pg_catalog.pg_namespace
        WHERE nspname <> 'information_schema'
          AND nspname !~ '^pg_'
    LOOP
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO cartelinho_reader', schema_record.nspname);
        EXECUTE format('REVOKE CREATE ON SCHEMA %I FROM cartelinho_reader', schema_record.nspname);
        EXECUTE format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO cartelinho_reader', schema_record.nspname);
        EXECUTE format(
            'REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA %I FROM cartelinho_reader',
            schema_record.nspname
        );
        EXECUTE format('GRANT SELECT ON ALL SEQUENCES IN SCHEMA %I TO cartelinho_reader', schema_record.nspname);
        EXECUTE format(
            'REVOKE USAGE, UPDATE ON ALL SEQUENCES IN SCHEMA %I FROM cartelinho_reader',
            schema_record.nspname
        );

        FOR relation_record IN
            SELECT c.oid, c.relname
            FROM pg_catalog.pg_class AS c
            WHERE c.relnamespace = schema_record.oid
              AND c.relkind IN ('r', 'p', 'v', 'f')
        LOOP
            SELECT string_agg(format('%I', a.attname), ', ' ORDER BY a.attnum)
            INTO column_list
            FROM pg_catalog.pg_attribute AS a
            WHERE a.attrelid = relation_record.oid
              AND a.attnum > 0
              AND NOT a.attisdropped;

            IF column_list IS NOT NULL THEN
                EXECUTE format(
                    'REVOKE INSERT (%1$s), UPDATE (%1$s), REFERENCES (%1$s) ON TABLE %2$I.%3$I FROM cartelinho_reader',
                    column_list, schema_record.nspname, relation_record.relname
                );
            END IF;
        END LOOP;
    END LOOP;

    IF has_database_privilege(reader_oid, 'elefant', 'CREATE') THEN
        RAISE EXCEPTION 'cartelinho_reader still has CREATE on database elefant';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_namespace AS n
        WHERE n.nspname <> 'information_schema'
          AND n.nspname !~ '^pg_'
          AND has_schema_privilege(reader_oid, n.oid, 'CREATE')
    ) THEN
        RAISE EXCEPTION 'cartelinho_reader still has CREATE on a user schema';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class AS c
        JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname <> 'information_schema'
          AND n.nspname !~ '^pg_'
          AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND (
              NOT has_table_privilege(reader_oid, c.oid, 'SELECT')
              OR has_table_privilege(reader_oid, c.oid, 'INSERT')
              OR has_table_privilege(reader_oid, c.oid, 'UPDATE')
              OR has_table_privilege(reader_oid, c.oid, 'DELETE')
              OR has_table_privilege(reader_oid, c.oid, 'TRUNCATE')
              OR has_table_privilege(reader_oid, c.oid, 'REFERENCES')
              OR has_table_privilege(reader_oid, c.oid, 'TRIGGER')
          )
    ) THEN
        RAISE EXCEPTION 'Source ACL verification failed: every user relation must be SELECT-only';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class AS c
        JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
        JOIN pg_catalog.pg_attribute AS a ON a.attrelid = c.oid
        WHERE n.nspname <> 'information_schema'
          AND n.nspname !~ '^pg_'
          AND c.relkind IN ('r', 'p', 'v', 'f')
          AND a.attnum > 0
          AND NOT a.attisdropped
          AND (
              has_column_privilege(reader_oid, c.oid, a.attnum, 'INSERT')
              OR has_column_privilege(reader_oid, c.oid, a.attnum, 'UPDATE')
              OR has_column_privilege(reader_oid, c.oid, a.attnum, 'REFERENCES')
          )
    ) THEN
        RAISE EXCEPTION 'Source ACL verification failed: column-level write privileges remain';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class AS s
        JOIN pg_catalog.pg_namespace AS n ON n.oid = s.relnamespace
        WHERE n.nspname <> 'information_schema'
          AND n.nspname !~ '^pg_'
          AND s.relkind = 'S'
          AND (
              NOT has_sequence_privilege(reader_oid, s.oid, 'SELECT')
              OR has_sequence_privilege(reader_oid, s.oid, 'USAGE')
              OR has_sequence_privilege(reader_oid, s.oid, 'UPDATE')
          )
    ) THEN
        RAISE EXCEPTION 'Source ACL verification failed: sequences are not SELECT-only';
    END IF;
END
$readonly_access$;
SQL

install -d -o root -g root -m 0700 "$BACKUPS"
BACKUP_DIR=$BACKUPS/$(date -u +%Y%m%dT%H%M%SZ)
install -d -o root -g root -m 0700 "$BACKUP_DIR"
cp -a "$CONFIG" "$BACKUP_DIR/postgresql.conf"
if [[ -f "$AUTO_CONFIG" ]]; then cp -a "$AUTO_CONFIG" "$BACKUP_DIR/postgresql.auto.conf"; fi

LAMBDA_STATE=$(cluster_state "$PG_VERSION" "$PG_CLUSTER")
if [[ "$LAMBDA_STATE" == online ]]; then
    CURRENT_LISTEN=$(runuser -u postgres -- psql -X -p "$PG_PORT" -d postgres -Atqc "SHOW listen_addresses")
    CURRENT_PORT=$(runuser -u postgres -- psql -X -p "$PG_PORT" -d postgres -Atqc "SHOW port")
    CURRENT_BUFFERS=$(runuser -u postgres -- psql -X -p "$PG_PORT" -d postgres -Atqc "SHOW shared_buffers")
    CURRENT_CONNECTIONS=$(runuser -u postgres -- psql -X -p "$PG_PORT" -d postgres -Atqc "SHOW max_connections")
    [[ "$CURRENT_LISTEN" == 127.0.0.1 && "$CURRENT_PORT" == 5433 && "$CURRENT_BUFFERS" == "64MB" && "$CURRENT_CONNECTIONS" == 20 ]] \
        || fail "14/lambda is already online with non-approved settings; no restart attempted."
else
    CONFIG_CHANGED=1
    # Normalize these settings directly. pg_conftool can preserve trailing
    # quote fragments when the existing value is already malformed.
    python3 - "$CONFIG" "$AUTO_CONFIG" <<'PYCONFIG'
import os
import re
import sys
import tempfile

settings = {
    "listen_addresses": "'127.0.0.1'",
    "port": "5433",
    "shared_buffers": "64MB",
    "max_connections": "20",
}

def rewrite(path, append_settings):
    if not os.path.isfile(path):
        return
    metadata = os.stat(path)
    with open(path, "r", encoding="utf-8") as source:
        lines = source.readlines()
    for key in settings:
        pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
        lines = [line for line in lines if line.lstrip().startswith("#") or not pattern.match(line)]
    if append_settings:
        lines.extend(["\n# Lambda isolated cluster settings (managed by setup script)\n"])
        lines.extend(key + " = " + value + "\n" for key, value in settings.items())
    directory = os.path.dirname(path)
    fd, temporary = tempfile.mkstemp(prefix=".postgresql.conf.", dir=directory, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            target.writelines(lines)
            target.flush()
            os.fsync(target.fileno())
        os.chown(temporary, metadata.st_uid, metadata.st_gid)
        os.chmod(temporary, metadata.st_mode & 0o777)
        os.replace(temporary, path)
        directory_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

rewrite(sys.argv[1], append_settings=True)
# ALTER SYSTEM settings in postgresql.auto.conf override postgresql.conf.
# Remove only the four managed keys there, preserving every unrelated setting.
rewrite(sys.argv[2], append_settings=False)
PYCONFIG
    validate_setting() {
        local setting="$1" expected="$2" actual
        actual=$(runuser -u postgres -- /usr/lib/postgresql/14/bin/postgres -D /var/lib/postgresql/14/lambda -C "$setting" -c config_file="$CONFIG")
        if [[ "$actual" != "$expected" ]]; then
            printf 'Lambda PostgreSQL setup: effective %s is <%s>; expected <%s>.\n' "$setting" "$actual" "$expected" >&2
            fail "$setting validation failed."
        fi
    }
    validate_setting listen_addresses 127.0.0.1
    validate_setting port 5433
# postgres -C reports shared_buffers as 8 KB blocks: 64 MB / 8 KB = 8192.
    validate_setting shared_buffers 8192
    validate_setting max_connections 20
    pg_ctlcluster 14 lambda start
    STARTED_BY_SCRIPT=1
fi

pg_isready -h 127.0.0.1 -p "$PG_PORT" -d postgres >/dev/null || fail "PostgreSQL 14/lambda did not become ready."
[[ "$(cluster_state 14 lambda)" == online ]] || fail "PostgreSQL 14/lambda is not online."
[[ "$(cluster_state 14 main)" == "$MAIN_BEFORE" ]] || fail "PostgreSQL 14/main state changed unexpectedly."

if ! id "$SYNC_USER" >/dev/null 2>&1; then
    useradd --system --no-create-home --gid "$WEB_USER" --shell /usr/sbin/nologin "$SYNC_USER"
fi
usermod -a -G "$WEB_USER" "$SYNC_USER"
install -d -o root -g "$WEB_USER" -m 0750 "$SECRETS"
install -o "$SYNC_USER" -g "$WEB_USER" -m 0600 "$ROOT/.pgpass" "$SECRETS/source.pgpass"

read_db_password() {
    local file=$1 role=$2
    if [[ -f "$file" ]]; then
        awk -F: -v role="$role" '$1=="127.0.0.1" && $2=="5433" && $3=="lambda" && $4==role {print $5; exit}' "$file"
    fi
}
WEB_PASSWORD=$(read_db_password "$SECRETS/lambda-web.pgpass" "$WEB_ROLE")
SYNC_PASSWORD=$(read_db_password "$SECRETS/lambda-sync.pgpass" "$SYNC_ROLE")
[[ -n "$WEB_PASSWORD" ]] || WEB_PASSWORD=$(openssl rand -hex 32)
[[ -n "$SYNC_PASSWORD" ]] || SYNC_PASSWORD=$(openssl rand -hex 32)

printf '127.0.0.1:5433:lambda:%s:%s\n' "$WEB_ROLE" "$WEB_PASSWORD" > "$BACKUP_DIR/lambda-web.pgpass"
printf '127.0.0.1:5433:lambda:%s:%s\n' "$SYNC_ROLE" "$SYNC_PASSWORD" > "$BACKUP_DIR/lambda-sync.pgpass"
install -o "$WEB_USER" -g "$WEB_USER" -m 0600 "$BACKUP_DIR/lambda-web.pgpass" "$SECRETS/lambda-web.pgpass"
install -o "$SYNC_USER" -g "$WEB_USER" -m 0600 "$BACKUP_DIR/lambda-sync.pgpass" "$SECRETS/lambda-sync.pgpass"

runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p "$PG_PORT" -d postgres \
    -v sync_password="$SYNC_PASSWORD" -v web_password="$WEB_PASSWORD" <<'SQL'
SELECT 'CREATE ROLE lambda_sync LOGIN' WHERE NOT EXISTS
    (SELECT 1 FROM pg_roles WHERE rolname = 'lambda_sync') \gexec
SELECT 'CREATE ROLE lambda_web LOGIN' WHERE NOT EXISTS
    (SELECT 1 FROM pg_roles WHERE rolname = 'lambda_web') \gexec
SELECT format('ALTER ROLE lambda_sync WITH LOGIN PASSWORD %L', :'sync_password') \gexec
SELECT format('ALTER ROLE lambda_web WITH LOGIN PASSWORD %L', :'web_password') \gexec
SELECT 'CREATE DATABASE lambda OWNER postgres' WHERE NOT EXISTS
    (SELECT 1 FROM pg_database WHERE datname = 'lambda') \gexec
REVOKE ALL ON DATABASE lambda FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE lambda TO lambda_sync;
GRANT CONNECT ON DATABASE lambda TO lambda_web;
ALTER ROLE lambda_sync SET default_transaction_read_only = off;
ALTER ROLE lambda_web SET default_transaction_read_only = on;
ALTER ROLE lambda_sync CONNECTION LIMIT 5;
ALTER ROLE lambda_web CONNECTION LIMIT 15;
SQL
runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p "$PG_PORT" -d lambda <<'SQL'
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM lambda_sync;
REVOKE ALL ON SCHEMA public FROM lambda_web;
SQL

git -C "$ROOT" fetch --no-tags origin "$BRANCH"
COMMIT=$(git -C "$ROOT" rev-parse FETCH_HEAD)
STAGE=$(mktemp -d "$ROOT/.lambda-db-stage.XXXXXX")
git -C "$ROOT" archive "$COMMIT" lambda-experimental | tar -x -C "$STAGE"
PROJECT=$STAGE/lambda-experimental
[[ -f "$PROJECT/deploy/sql/001-lambda-schema.sql" ]] || fail "Isolated Lambda schema migration missing from target branch."
[[ -f "$PROJECT/backend/platform/sync/mls_sync.py" ]] || fail "MLS synchronizer missing from target branch."
chown -R root:"$WEB_USER" "$STAGE"
find "$STAGE" -type d -exec chmod 0750 {} +
find "$STAGE" -type f -exec chmod 0640 {} +

for migration in "$PROJECT"/deploy/sql/[0-9][0-9][0-9]-*.sql; do
    [[ -f "$migration" ]] || continue
    PGPASSFILE="$SECRETS/lambda-sync.pgpass" psql -X -h 127.0.0.1 -p "$PG_PORT" -U "$SYNC_ROLE" -d lambda \
        -v ON_ERROR_STOP=1 -f "$migration" \
        || fail "Lambda database migration failed: $(basename "$migration")."
done

runuser -u "$SYNC_USER" -- env \
    LAMBDA_SOURCE_PGPASSFILE="$SECRETS/source.pgpass" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH="$PROJECT:$PROJECT/src" \
    "$VENV/bin/python" -m backend.leagues.mls.preflight

SYNC_RC=0
if SYNC_OUTPUT=$(runuser -u "$SYNC_USER" -- env \
    LAMBDA_SOURCE_PGPASSFILE="$SECRETS/source.pgpass" \
    LAMBDA_SYNC_PGPASSFILE="$SECRETS/lambda-sync.pgpass" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH="$PROJECT:$PROJECT/src" \
    "$VENV/bin/python" -m backend.platform.sync.mls_sync 2>&1); then
    SYNC_RC=0
else
    SYNC_RC=$?
    printf '%s\n' "$SYNC_OUTPUT" >&2
    [[ "$SYNC_RC" -eq 2 ]] || fail "Initial MLS source synchronization failed."
fi
printf '%s\n' "$SYNC_OUTPUT"
SYNC_STATUS=$(SYNC_OUTPUT="$SYNC_OUTPUT" python3 -c 'import json,os; print(json.loads(os.environ["SYNC_OUTPUT"].splitlines()[-1]).get("status","failed"))')

SOURCE_COUNT=$(runuser -u postgres -- psql -X -p "$SOURCE_PORT" -d elefant -Atqc \
    "SELECT COUNT(*) FROM public.fixtures_history WHERE league_id=253 AND status_short='FT'")
LAMBDA_COUNT=$(runuser -u postgres -- psql -X -p "$PG_PORT" -d lambda -Atqc \
    "SELECT COUNT(*) FROM usa_mls.matches WHERE league_id=253 AND status_short='FT'")
[[ "$SOURCE_COUNT" == "$LAMBDA_COUNT" ]] || fail "MLS match count mismatch: elefant=$SOURCE_COUNT Lambda=$LAMBDA_COUNT."

runuser -u "$WEB_USER" -- env \
    LAMBDA_WEB_PGPASSFILE="$SECRETS/lambda-web.pgpass" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH="$PROJECT:$PROJECT/src" \
    "$VENV/bin/python" -m backend.platform.db.lambda_preflight

systemctl is-active --quiet lambda-mls-web.service || fail "Existing Lambda web service is not active."
[[ "$(systemctl show lambda-mls-web.service --property=User --value)" == lambda-web ]] || fail "Existing Lambda web service account changed."
ACTIVE_RELEASE=$(systemctl show lambda-mls-web.service --property=WorkingDirectory --value)
case "$ACTIVE_RELEASE" in "$ROOT"/releases/*) ;; *) fail "Active Lambda web release is outside releases; refusing to alter it." ;; esac
if [[ -e "$ROOT/current" || -L "$ROOT/current" ]]; then
    [[ "$(readlink -f "$ROOT/current")" == "$ACTIVE_RELEASE" ]] || fail "Existing current symlink points to a different release."
else
    ln -s "$ACTIVE_RELEASE" "$ROOT/current"
fi

install -d -o root -g root -m 0755 "$ROOT/bin" "$ROOT/backups/lambda-db"
chown postgres:postgres "$ROOT/backups/lambda-db"
chmod 0700 "$ROOT/backups/lambda-db"
install -o root -g postgres -m 0750 "$PROJECT/deploy/backup-lambda-db.sh" "$ROOT/bin/backup-lambda-db.sh"
for unit in lambda-db-backup.service lambda-db-backup.timer lambda-sync.service lambda-sync.timer; do
    if [[ -f "/etc/systemd/system/$unit" ]]; then cp -a "/etc/systemd/system/$unit" "$BACKUP_DIR/$unit"; else : > "$BACKUP_DIR/$unit.absent"; fi
done
systemctl is-active --quiet lambda-db-backup.timer && BACKUP_TIMER_WAS_ACTIVE=1 || BACKUP_TIMER_WAS_ACTIVE=0
systemctl is-enabled --quiet lambda-db-backup.timer && BACKUP_TIMER_WAS_ENABLED=1 || BACKUP_TIMER_WAS_ENABLED=0
SYSTEMD_CHANGED=1
install -o root -g root -m 0644 "$PROJECT/deploy/systemd/lambda-db-backup.service" /etc/systemd/system/lambda-db-backup.service
install -o root -g root -m 0644 "$PROJECT/deploy/systemd/lambda-db-backup.timer" /etc/systemd/system/lambda-db-backup.timer
install -o root -g root -m 0644 "$PROJECT/deploy/systemd/lambda-sync.service" /etc/systemd/system/lambda-sync.service
install -o root -g root -m 0644 "$PROJECT/deploy/systemd/lambda-sync.timer" /etc/systemd/system/lambda-sync.timer
systemctl daemon-reload
systemctl disable --now lambda-db-backup.timer >/dev/null 2>&1 || true

[[ "$(cluster_state 14 main)" == "$MAIN_BEFORE" ]] || fail "PostgreSQL 14/main state changed unexpectedly."

# Keep a cluster started by this script only after every bootstrap check and unit install succeeded.
# On any earlier failure, the EXIT trap stops it and restores the original configuration.
KEEP_CLUSTER=1

printf 'Isolated Lambda PostgreSQL database bootstrap finished.\nCluster: 14/lambda on 127.0.0.1:5433\nSettings: shared_buffers=64MB, max_connections=20\nDatabase: lambda\nRoles: lambda_sync (writer), lambda_web (SELECT only)\nSource: elefant read through cartelinho_reader; one column-level GRANT SELECT block only\nMatches copied: %s\nBackup: follows successful recalculation; independent timer disabled\nDaily sync timer: installed but intentionally disabled until the new web release is activated.\nCommit staged: %s\n' "$LAMBDA_COUNT" "$COMMIT"
if [[ "$SYNC_STATUS" == "partial" ]]; then
    SYNC_WARNING=$(SYNC_OUTPUT="$SYNC_OUTPUT" python3 - <<'PYSYNCWARNING'
import json
import os

report = json.loads(os.environ["SYNC_OUTPUT"].splitlines()[-1])
details = []
match_stats = report.get("match_stats", {})
if match_stats.get("status") != "available":
    details.append(
        "match_stats={status}: {matched}/{groups} fixture groups matched "
        "({coverage}%); {unmatched} unmatched and {partial} one-sided".format(
            status=match_stats.get("status", "unknown"),
            matched=match_stats.get("matched_fixture_rows", 0),
            groups=match_stats.get("fixture_rows", 0),
            coverage=match_stats.get("matched_coverage_pct", "n/a"),
            unmatched=match_stats.get("unmatched_fixture_rows", "n/a"),
            partial=match_stats.get("partial_fixture_rows", "n/a"),
        )
    )
for name in ("venues", "asa"):
    component = report.get(name, {})
    if component.get("status") != "available":
        details.append("{}={}".format(name, component.get("status", "unknown")))
    elif name == "asa":
        details.append(
            "ASA=available ({games} games, {xg} xG rows, {errors} errors)".format(
                games=component.get("games_raw_rows", 0),
                xg=component.get("game_xg_rows", 0),
                errors=len(component.get("errors", [])),
            )
        )
if not details:
    details.append("one or more source components reported partial coverage")
print("{}; {}-match history copy retained; incomplete xG coverage remains visible and is not treated as complete. Stage 2 is not activated.".format("; ".join(details), report.get("source_matches", "MLS")))
PYSYNCWARNING
)
    printf 'WARNING: MLS source synchronization is partial: %s\n' "$SYNC_WARNING" >&2
    exit 2
fi
printf 'Isolated Lambda PostgreSQL setup completed with all source components available.\n'
