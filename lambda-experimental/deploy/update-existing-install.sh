#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=${LAMBDA_EXPERIMENTAL_ROOT:-/opt/lambda-experimental}
BRANCH=${LAMBDA_EXPERIMENTAL_BRANCH:-feat/lambda-stage2-isolated-db}
VENV=$ROOT/.venv
WEB_SERVICE=lambda-mls-web.service
LEARNING_SERVICE=lambda-mls-learning.service
LEARNING_TIMER=lambda-mls-learning.timer
CALIBRATION_SERVICE=lambda-mls-calibration.service
CALIBRATION_TIMER=lambda-mls-calibration.timer
SYNC_SERVICE=lambda-sync.service
SOURCE_PORT=5432
SYNC_TIMER=lambda-sync.timer
BACKUP_SERVICE=lambda-db-backup.service
BACKUP_TIMER=lambda-db-backup.timer
PERSISTENT_DATA=$ROOT/data
SECRETS=$ROOT/secrets
UPDATE_BACKUPS=$ROOT/update-backups
CURRENT_LINK=$ROOT/current
WEB_DROPIN_DIR=/etc/systemd/system/$WEB_SERVICE.d
LEARNING_DROPIN_DIR=/etc/systemd/system/$LEARNING_SERVICE.d
WEB_DROPIN=$WEB_DROPIN_DIR/zz-lambda-update.conf
LEARNING_DROPIN=$LEARNING_DROPIN_DIR/zz-lambda-update.conf
STAGE=
RELEASE=
BACKUP_DIR=
TMP_HTML=
SWITCH_STARTED=0
SUCCESS=0
RELEASE_CREATED=0

fail() { printf 'Lambda updater: %s\n' "$1" >&2; exit 1; }

unit_env() {
    systemctl show "$WEB_SERVICE" --property=Environment --value |
        tr ' ' '\n' | sed -n "s/^$1=//p" | tail -n 1
}

restore_dropin() {
    local live=$1 backup=$2 absent=$3
    if [[ -f "$backup" ]]; then
        install -o root -g root -m 0644 "$backup" "$live"
    elif [[ -f "$absent" ]]; then
        rm -f "$live"
    else
        return 1
    fi
}

restore_current() {
    if [[ -f "$BACKUP_DIR/current-target" ]]; then
        local target
        target=$(cat "$BACKUP_DIR/current-target")
        case "$target" in "$ROOT"/releases/*) ;; *) return 1 ;; esac
        ln -sfn "$target" "$CURRENT_LINK"
    elif [[ -f "$BACKUP_DIR/current-absent" ]]; then
        rm -f "$CURRENT_LINK"
    else
        return 1
    fi
}

restore_calibration_units() {
    systemctl stop "$CALIBRATION_TIMER" "$CALIBRATION_SERVICE" >/dev/null 2>&1 || true
    if [[ -f "$BACKUP_DIR/calibration-service.conf" ]]; then
        install -o root -g root -m 0644 "$BACKUP_DIR/calibration-service.conf" "/etc/systemd/system/$CALIBRATION_SERVICE"
    elif [[ -f "$BACKUP_DIR/calibration-service.absent" ]]; then
        rm -f "/etc/systemd/system/$CALIBRATION_SERVICE"
    else
        return 1
    fi
    if [[ -f "$BACKUP_DIR/calibration-timer.conf" ]]; then
        install -o root -g root -m 0644 "$BACKUP_DIR/calibration-timer.conf" "/etc/systemd/system/$CALIBRATION_TIMER"
    elif [[ -f "$BACKUP_DIR/calibration-timer.absent" ]]; then
        rm -f "/etc/systemd/system/$CALIBRATION_TIMER"
    else
        return 1
    fi
}

restore_managed_unit_files() {
    for unit in "$SYNC_SERVICE" "$SYNC_TIMER" "$LEARNING_SERVICE" "$LEARNING_TIMER" "$BACKUP_SERVICE" "$BACKUP_TIMER"; do
        key=${unit//./_}
        systemctl stop "$unit" >/dev/null 2>&1 || true
        if [[ -e "$BACKUP_DIR/$key.conf" || -L "$BACKUP_DIR/$key.conf" ]]; then
            rm -f "/etc/systemd/system/$unit"
            cp -a "$BACKUP_DIR/$key.conf" "/etc/systemd/system/$unit"
        elif [[ -f "$BACKUP_DIR/$key.absent" ]]; then
            rm -f "/etc/systemd/system/$unit"
        else
            return 1
        fi
    done
}

restore_managed_unit_states() {
    for unit in "$SYNC_TIMER" "$LEARNING_TIMER" "$BACKUP_TIMER"; do
        key=${unit//./_}
        if [[ "$(cat "$BACKUP_DIR/$key-was-enabled")" == 1 ]]; then systemctl enable "$unit"; else systemctl disable "$unit" >/dev/null 2>&1 || true; fi
        if [[ "$(cat "$BACKUP_DIR/$key-was-active")" == 1 ]]; then systemctl start "$unit"; else systemctl stop "$unit" >/dev/null 2>&1 || true; fi
    done
    for unit in "$SYNC_SERVICE" "$LEARNING_SERVICE" "$BACKUP_SERVICE"; do
        key=${unit//./_}
        if [[ "$(cat "$BACKUP_DIR/$key-was-active")" == 1 ]]; then systemctl start "$unit"; fi
    done
}

restore_calibration_timer_state() {
    if [[ "$(cat "$BACKUP_DIR/calibration-timer-was-enabled")" == 1 ]]; then
        systemctl enable "$CALIBRATION_TIMER"
    else
        systemctl disable "$CALIBRATION_TIMER" >/dev/null 2>&1 || true
    fi
    if [[ "$(cat "$BACKUP_DIR/calibration-timer-was-active")" == 1 ]]; then
        systemctl start "$CALIBRATION_TIMER"
    else
        systemctl stop "$CALIBRATION_TIMER" >/dev/null 2>&1 || true
    fi
    if [[ "$(cat "$BACKUP_DIR/calibration-service-was-active")" == 1 ]]; then
        systemctl start "$CALIBRATION_SERVICE"
    fi
}

restore_sync_timer_state() {
    if [[ "$(cat "$BACKUP_DIR/sync-timer-was-enabled")" == 1 ]]; then
        systemctl enable "$SYNC_TIMER"
    else
        systemctl disable "$SYNC_TIMER" || true
    fi
    if [[ "$(cat "$BACKUP_DIR/sync-timer-was-active")" == 1 ]]; then
        systemctl start "$SYNC_TIMER"
    else
        systemctl stop "$SYNC_TIMER" || true
    fi
}

rollback_now() {
    [[ -n "$BACKUP_DIR" && -d "$BACKUP_DIR" ]] || return 1
    systemctl stop "$CALIBRATION_TIMER" "$CALIBRATION_SERVICE" >/dev/null 2>&1 || true
    restore_dropin "$WEB_DROPIN" "$BACKUP_DIR/web-dropin.conf" "$BACKUP_DIR/web-dropin.absent" || return 1
    if [[ -f "$BACKUP_DIR/learning-dropin.conf" || -f "$BACKUP_DIR/learning-dropin.absent" ]]; then
        mkdir -p "$LEARNING_DROPIN_DIR"
        restore_dropin "$LEARNING_DROPIN" "$BACKUP_DIR/learning-dropin.conf" "$BACKUP_DIR/learning-dropin.absent" || return 1
    fi
    restore_calibration_units || return 1
    restore_managed_unit_files || return 1
    restore_current || return 1
    systemctl daemon-reload
    restore_calibration_timer_state
    restore_managed_unit_states
    if [[ "$(cat "$BACKUP_DIR/web-was-active")" == 1 ]]; then
        systemctl restart "$WEB_SERVICE"
    else
        systemctl stop "$WEB_SERVICE" || true
    fi
    if [[ "$(cat "$BACKUP_DIR/learning-was-active")" == 1 ]]; then
        systemctl restart "$LEARNING_SERVICE"
    fi
    if [[ "$(cat "$BACKUP_DIR/learning-timer-was-active")" == 1 ]]; then
        systemctl start "$LEARNING_TIMER"
    else
        systemctl stop "$LEARNING_TIMER" || true
    fi
    restore_sync_timer_state
}

on_exit() {
    local rc=$1
    if [[ "$rc" -ne 0 && "$SWITCH_STARTED" -eq 1 ]]; then
        printf 'Lambda updater: applying automatic rollback.\n' >&2
        rollback_now || printf 'Lambda updater: automatic rollback needs manual attention; backup: %s\n' "$BACKUP_DIR" >&2
    fi
    if [[ "$rc" -ne 0 && "$RELEASE_CREATED" -eq 1 && -n "$RELEASE" && -d "$RELEASE" && "$SUCCESS" -eq 0 ]]; then
        rm -rf "$RELEASE"
    fi
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then rm -rf "$STAGE"; fi
    if [[ -n "$TMP_HTML" && -f "$TMP_HTML" ]]; then rm -f "$TMP_HTML"; fi
    exit "$rc"
}
trap 'on_exit $?' EXIT

[[ "$EUID" -eq 0 ]] || fail "Run with sudo/root."
[[ -d "$ROOT/.git" ]] || fail "Git repository not found at $ROOT."

# A narrowly scoped frontend-only path: no database, service, timer, or release switch.
if [[ "${LAMBDA_FRONTEND_ONLY:-0}" == 1 ]]; then
    command -v git >/dev/null && command -v curl >/dev/null || fail "git and curl are required for frontend-only update."
    git -C "$ROOT" fetch --no-tags origin "$BRANCH"
    COMMIT=$(git -C "$ROOT" rev-parse FETCH_HEAD)
    [[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || fail "Could not resolve frontend update commit."
    git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/frontend/index.html" || fail "Update commit has no Lambda frontend."

    [[ -L "$CURRENT_LINK" ]] || fail "Active Lambda release link is missing; refusing frontend update."
    ACTIVE_RELEASE=$(readlink -f "$CURRENT_LINK")
    case "$ACTIVE_RELEASE" in "$ROOT"/releases/*) ;; *) fail "Active Lambda release is outside the approved releases directory." ;; esac
    [[ -d "$ACTIVE_RELEASE/frontend" ]] || fail "Active release frontend directory is missing."
    LIVE_HTML=$ACTIVE_RELEASE/frontend/index.html
    [[ -f "$LIVE_HTML" ]] || fail "Active frontend index.html is missing."

    mkdir -p "$UPDATE_BACKUPS"
    BACKUP_DIR=$(mktemp -d "$UPDATE_BACKUPS/frontend-only-$COMMIT.XXXXXX")
    cp -a "$LIVE_HTML" "$BACKUP_DIR/index.html"
    TMP_HTML=$(mktemp "$ACTIVE_RELEASE/frontend/.index.html.frontend-only.XXXXXX")
    git -C "$ROOT" show "$COMMIT:lambda-experimental/frontend/index.html" > "$TMP_HTML"
    grep -Fq 'selectedAway' "$TMP_HTML" || fail "Frontend candidate lacks selectedAway venue logic."
    grep -Fq 'grid.append(homeSide,center,awaySide)' "$TMP_HTML" || fail "Frontend candidate lacks home/away side ordering."
    grep -Fq 'id="countryLambda"' "$TMP_HTML" || fail "Frontend candidate is missing the country Lambda value."
    grep -Fq 'class="usa-country"' "$TMP_HTML" || fail "Frontend candidate is missing the USA identity group."
    grep -Fq 'class="country-lambda" id="countryLambda"' "$TMP_HTML" || fail "Frontend candidate is missing the centered country Lambda value."
    grep -Fq 'position:absolute;left:50%;transform:translateX(-50%)' "$TMP_HTML" || fail "Frontend candidate does not center the country Lambda value."
    if grep -Fq 'class="country-mls"' "$TMP_HTML" || grep -Fq '<img class="mls-logo"' "$TMP_HTML"; then
        fail "Frontend candidate still shows MLS branding in the collapsed USA card."
    fi
    grep -Fq "MLS TOTAL" "$TMP_HTML" || fail "Frontend candidate is missing the unified MLS Lambda ranking."
    grep -Fq "MLS EST" "$TMP_HTML" || fail "Frontend candidate is missing the official Eastern Conference view."
    grep -Fq "MLS VEST" "$TMP_HTML" || fail "Frontend candidate is missing the official Western Conference view."
    grep -Fq ".mls-logo{width:36px;height:36px;object-fit:contain" "$TMP_HTML" || fail "Frontend candidate has invalid MLS logo sizing."
    grep -Fq "border-radius:0;clip-path:none" "$TMP_HTML" || fail "Frontend candidate applies circular logo masking."
    if grep -Fq 'id="leagueHistoricalGoals"' "$TMP_HTML" || grep -Fq 'id="leagueLambda"' "$TMP_HTML"; then
        fail "Frontend candidate still contains the removed duplicate MLS summary."
    fi
    if grep -Fq "xG ASA" "$TMP_HTML" || grep -Fq "American Soccer Analysis" "$TMP_HTML"; then
        fail "Frontend candidate still exposes ASA attribution or xG labels."
    fi
    chown --reference="$LIVE_HTML" "$TMP_HTML"
    chmod --reference="$LIVE_HTML" "$TMP_HTML"
    mv -f "$TMP_HTML" "$LIVE_HTML"

    RESPONSE_URL="http://127.0.0.1:8502/?_lambda_frontend_commit=$COMMIT"
    if ! RESPONSE=$(curl --silent --show-error --fail --retry 3 --retry-all-errors --retry-delay 1 --max-time 25 -H 'Cache-Control: no-cache, no-store, max-age=0' -H 'Pragma: no-cache' "$RESPONSE_URL"); then
        cp -a "$BACKUP_DIR/index.html" "$LIVE_HTML"
        fail "Frontend-only HTTP request failed (HTTP 8502); previous HTML was restored."
    fi
    # Verify the actual served document using stable application anchors. The
    # candidate itself is checked above for every MLS-specific requirement.
    # Query-string cache busting avoids stale intermediary responses.
    if ! printf '%s' "$RESPONSE" | grep -Fq '<html' ||
       ! printf '%s' "$RESPONSE" | grep -Fq 'id="enterLambda"' ||
       ! printf '%s' "$RESPONSE" | grep -Fq 'id="usaToggle"' ||
       ! printf '%s' "$RESPONSE" | grep -Fq 'id="usaPanel"' ||
       ! printf '%s' "$RESPONSE" | grep -Fq '</html>'; then
        cp -a "$BACKUP_DIR/index.html" "$LIVE_HTML"
        printf 'Served response diagnostics: html=%s enterLambda=%s usaToggle=%s usaPanel=%s endHtml=%s\n' \
            "$(printf '%s' "$RESPONSE" | grep -Fq '<html' && echo yes || echo no)" \
            "$(printf '%s' "$RESPONSE" | grep -Fq 'id="enterLambda"' && echo yes || echo no)" \
            "$(printf '%s' "$RESPONSE" | grep -Fq 'id="usaToggle"' && echo yes || echo no)" \
            "$(printf '%s' "$RESPONSE" | grep -Fq 'id="usaPanel"' && echo yes || echo no)" \
            "$(printf '%s' "$RESPONSE" | grep -Fq '</html>' && echo yes || echo no)" >&2
        fail "Served response is not the Lambda application document; previous HTML was restored."
    fi

    command -v python3 >/dev/null || {
        cp -a "$BACKUP_DIR/index.html" "$LIVE_HTML"
        fail "python3 is required for live MLS endpoint verification; previous HTML was restored."
    }
    verify_standings() {
        local group=$1 expected=$2
        if ! curl --silent --show-error --fail --max-time 20 \
            "http://127.0.0.1:8502/api/v1/mls/standings/$group" |
            python3 -c '
import json, sys
group, expected = sys.argv[1], int(sys.argv[2])
payload = json.load(sys.stdin)
if payload.get("database") != "connected_read_only":
    raise SystemExit("MLS standings endpoint is not backed by the isolated read-only database")
rows = payload.get("data") or []
if len(rows) != expected:
    raise SystemExit("{} standings returned {} teams; expected {}".format(group, len(rows), expected))
ids = [str(row.get("id")) for row in rows]
if any(value in ("", "None") for value in ids) or len(set(ids)) != expected:
    raise SystemExit("{} standings contain missing or duplicate team IDs".format(group))
if group == "all":
    previous = None
    missing_seen = False
    next_rank = 1
    for row in rows:
        raw = row.get("lambda")
        if raw in (None, "", "—"):
            missing_seen = True
            if row.get("position") != "—":
                raise SystemExit("Team without Lambda has an invalid rank")
            continue
        if missing_seen:
            raise SystemExit("Teams with missing Lambda are not at the end of the list")
        value = float(str(raw).replace(",", "."))
        if previous is not None and value > previous + 1e-9:
            raise SystemExit("Lambda standings are not sorted from highest to lowest")
        if int(row.get("position")) != next_rank:
            raise SystemExit("Lambda ranking positions are not consecutive")
        previous, next_rank = value, next_rank + 1
    if missing_seen or next_rank != expected + 1:
        raise SystemExit("Not every MLS team has a calculated Lambda; refusing an incomplete ranking")
else:
    positions = [int(row["position"]) for row in rows]
    if positions != list(range(1, expected + 1)):
        raise SystemExit("{} official positions are not ordered 1..{}".format(group, expected))
print("{} standings verified: {} teams".format(group, expected))
' "$group" "$expected"; then
            cp -a "$BACKUP_DIR/index.html" "$LIVE_HTML"
            fail "Live $group standings verification failed; previous HTML was restored."
        fi
    }
    verify_standings all 30
    verify_standings east 15
    verify_standings west 15

    printf 'Lambda frontend-only update successful.\nCommit: %s\nFile: %s\nBackup: %s\nHTTP 8502 and all three MLS standings endpoints: verified\nNo database, service, timer, sync, calibration, or release changes were performed.\n' \
        "$COMMIT" "$LIVE_HTML" "$BACKUP_DIR"
    SUCCESS=1
    exit 0
fi

[[ -x "$VENV/bin/python" ]] || fail "Approved virtualenv missing at $VENV."
for unit in "$WEB_SERVICE" "$LEARNING_SERVICE" "$LEARNING_TIMER" "$SYNC_SERVICE" "$SYNC_TIMER" "$BACKUP_SERVICE" "$BACKUP_TIMER"; do
    systemctl cat "$unit" >/dev/null 2>&1 || fail "Required existing Lambda unit $unit not found."
done
[[ "$(systemctl show "$WEB_SERVICE" --property=User --value)" == lambda-web ]] || fail "Existing web service is not running as lambda-web."
systemctl is-active --quiet "$WEB_SERVICE" || fail "Existing web service is not active; refusing an unverified update."
systemctl is-active --quiet postgresql@14-lambda.service || fail "Isolated PostgreSQL 14/lambda cluster is not active."
pg_isready -h 127.0.0.1 -p 5433 -d lambda >/dev/null || fail "Isolated Lambda database on port 5433 is not ready."
command -v git >/dev/null && command -v tar >/dev/null && command -v runuser >/dev/null || fail "git, tar and runuser are required."
command -v systemctl >/dev/null && command -v curl >/dev/null && command -v pg_isready >/dev/null || fail "systemctl, curl and pg_isready are required."
id lambda-web >/dev/null 2>&1 || fail "lambda-web service account is missing."
id lambda-sync >/dev/null 2>&1 || fail "lambda-sync service account is missing."
SYNC_PASSFILE=$SECRETS/lambda-sync.pgpass
[[ -f "$SYNC_PASSFILE" ]] || fail "Dedicated lambda_sync passfile is missing."
[[ "$(stat -c '%a' "$SYNC_PASSFILE")" == 600 ]] || fail "lambda_sync passfile must have mode 0600."
[[ "$(stat -c '%U' "$SYNC_PASSFILE")" == lambda-sync ]] || fail "lambda_sync passfile must be owned by lambda-sync."

OLD_DATA_DIR=$(unit_env LAMBDA_MLS_DATA_DIR)
OLD_WORKDIR=$(systemctl show "$WEB_SERVICE" --property=WorkingDirectory --value)
[[ -n "$OLD_DATA_DIR" ]] || OLD_DATA_DIR=$OLD_WORKDIR/data
case "$OLD_DATA_DIR" in "$ROOT"/*) ;; *) fail "Existing Lambda data path is outside $ROOT; refusing to copy it." ;; esac
[[ -d "$OLD_DATA_DIR" ]] || fail "Existing Lambda data directory not found: $OLD_DATA_DIR."

PASSFILE=$SECRETS/lambda-web.pgpass
[[ -f "$PASSFILE" ]] || fail "Dedicated lambda_web passfile not found; run isolated PostgreSQL setup first."
[[ "$(stat -c '%a' "$PASSFILE")" == 600 ]] || fail "lambda_web passfile must have mode 0600."
[[ "$(stat -c '%U' "$PASSFILE")" == lambda-web ]] || fail "lambda_web passfile must be owned by lambda-web."

command -v psql >/dev/null || fail "psql is required to apply additive Lambda migrations."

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

            -- match_events contains non-public/internal fields. Keep its source
            -- access column-scoped while every other approved source table remains
            -- broadly readable. This only changes cartelinho_reader's ACL.
            IF schema_record.nspname = 'public'
               AND relation_record.relname = 'match_events' THEN
                EXECUTE format(
                    'REVOKE SELECT ON TABLE %I.%I FROM cartelinho_reader',
                    schema_record.nspname, relation_record.relname
                );
                EXECUTE format(
                    'GRANT SELECT (fixture_id, elapsed, elapsed_extra, team_id, player_id, player_name, assist_id, assist_name, type, detail, comments) ON TABLE %I.%I TO cartelinho_reader',
                    schema_record.nspname, relation_record.relname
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
        WHERE n.nspname = 'public'
          AND c.relname = 'match_events'
          AND c.relkind IN ('r', 'p')
          AND (
              EXISTS (
                  SELECT 1
                  FROM unnest(ARRAY[
                      'fixture_id', 'elapsed', 'elapsed_extra', 'team_id',
                      'player_id', 'player_name', 'assist_id', 'assist_name',
                      'type', 'detail', 'comments'
                  ]) AS required(column_name)
                  WHERE NOT EXISTS (
                      SELECT 1
                      FROM pg_catalog.pg_attribute AS a
                      WHERE a.attrelid = c.oid
                        AND a.attname = required.column_name
                        AND a.attnum > 0
                        AND NOT a.attisdropped
                        AND has_column_privilege(reader_oid, c.oid, a.attnum, 'SELECT')
                  )
              )
              OR EXISTS (
                  SELECT 1
                  FROM pg_catalog.pg_attribute AS a
                  WHERE a.attrelid = c.oid
                    AND a.attnum > 0
                    AND NOT a.attisdropped
                    AND a.attname <> ALL (ARRAY[
                        'fixture_id', 'elapsed', 'elapsed_extra', 'team_id',
                        'player_id', 'player_name', 'assist_id', 'assist_name',
                        'type', 'detail', 'comments'
                    ])
                    AND has_column_privilege(reader_oid, c.oid, a.attnum, 'SELECT')
              )
          )
    ) THEN
        RAISE EXCEPTION 'Source ACL verification failed: match_events must expose only the approved eleven columns';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class AS c
        JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname <> 'information_schema'
          AND n.nspname !~ '^pg_'
          AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND (
              (NOT (n.nspname = 'public' AND c.relname = 'match_events')
               AND NOT has_table_privilege(reader_oid, c.oid, 'SELECT'))
              OR (n.nspname = 'public' AND c.relname = 'match_events'
                  AND has_table_privilege(reader_oid, c.oid, 'SELECT'))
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


git -C "$ROOT" fetch --no-tags origin "$BRANCH"
COMMIT=$(git -C "$ROOT" rev-parse FETCH_HEAD)
[[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || fail "Could not resolve update commit."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/backend/platform/api/app.py" || fail "Update commit has no Lambda API."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/backend/platform/db/lambda_preflight.py" || fail "Update commit has no isolated database preflight."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/backend/platform/sync/mls_sync.py" || fail "Update commit has no MLS synchronizer."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/sql/004-mls-match-events.sql" || fail "Update commit has no MLS match-events migration."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/sql/005-mls-rescheduled-snapshots.sql" || fail "Update commit has no additive MLS snapshot-rescheduling migration."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/sql/006-mls-competition-rounds.sql" || fail "Update commit has no MLS competition-round classification migration."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/sql/007-mls-shadow-predictions.sql" || fail "Update commit has no isolated MLS shadow-prediction migration."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/backend/leagues/mls/calibration_job.py" || fail "Update commit has no MLS calibration job."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/systemd/lambda-mls-calibration.service" || fail "Update commit has no MLS calibration service."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/systemd/lambda-mls-calibration.timer" || fail "Update commit has no MLS calibration timer."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/sql/003-mls-snapshot-job-status.sql" || fail "Update commit has no MLS snapshot/status migration."

mkdir -p "$ROOT/releases" "$PERSISTENT_DATA" "$UPDATE_BACKUPS"
chown lambda-sync:lambda-web "$PERSISTENT_DATA"
chmod 0750 "$PERSISTENT_DATA"
if [[ "$OLD_DATA_DIR" != "$PERSISTENT_DATA" ]]; then
    cp -an "$OLD_DATA_DIR/." "$PERSISTENT_DATA/"
fi
chown -R lambda-sync:lambda-web "$PERSISTENT_DATA"
find "$PERSISTENT_DATA" -type d -exec chmod 0750 {} +
find "$PERSISTENT_DATA" -type f -exec chmod 0640 {} +

RELEASE=$ROOT/releases/mls-$COMMIT
if [[ -e "$RELEASE" ]]; then
    [[ -f "$RELEASE/.lambda-commit" && "$(cat "$RELEASE/.lambda-commit")" == "$COMMIT" ]] || fail "Existing release path is not a verified Lambda release: $RELEASE."
else
    STAGE=$(mktemp -d "$ROOT/.lambda-update-stage.XXXXXX")
    git -C "$ROOT" archive "$COMMIT" lambda-experimental | tar -x -C "$STAGE"
    [[ -f "$STAGE/lambda-experimental/backend/platform/api/app.py" ]] || fail "Staged API source is incomplete."
    mv "$STAGE/lambda-experimental" "$RELEASE"
    rm -rf "$STAGE"
    STAGE=
    printf '%s\\n' "$COMMIT" > "$RELEASE/.lambda-commit"
    RELEASE_CREATED=1
fi
chown -R root:lambda-web "$RELEASE"
find "$RELEASE" -type d -exec chmod 0750 {} +
find "$RELEASE" -type f -exec chmod 0640 {} +

for migration in "$RELEASE"/deploy/sql/[0-9][0-9][0-9]-*.sql; do
    [[ -f "$migration" ]] || continue
    # Feed the SQL through stdin: postgres must not need filesystem traversal
    # into the root:lambda-web release tree (directories are intentionally 0750).
    runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda < "$migration" \
        || fail "Lambda database migration failed: $(basename "$migration")."
done

"$VENV/bin/python" -c 'import fastapi, uvicorn, psycopg2' || fail "Required packages are missing from the approved virtualenv."
"$VENV/bin/python" -m pip check || fail "Virtualenv dependency check failed."
runuser -u lambda-web -- env \
    LAMBDA_WEB_PGPASSFILE="$PASSFILE" \
    LAMBDA_MLS_DATA_DIR="$PERSISTENT_DATA" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH="$RELEASE:$RELEASE/src" \
    "$VENV/bin/python" -m backend.platform.db.lambda_preflight \
    || fail "Isolated Lambda database preflight failed; active service has not been restarted."

BACKUP_DIR=$(mktemp -d "$UPDATE_BACKUPS/$COMMIT.XXXXXX")
chown root:root "$BACKUP_DIR"
chmod 0700 "$BACKUP_DIR"
if [[ -f "$WEB_DROPIN" ]]; then cp -a "$WEB_DROPIN" "$BACKUP_DIR/web-dropin.conf"; else : > "$BACKUP_DIR/web-dropin.absent"; fi
if [[ -f "$LEARNING_DROPIN" ]]; then cp -a "$LEARNING_DROPIN" "$BACKUP_DIR/learning-dropin.conf"; else : > "$BACKUP_DIR/learning-dropin.absent"; fi
if [[ -f "/etc/systemd/system/$CALIBRATION_SERVICE" ]]; then cp -a "/etc/systemd/system/$CALIBRATION_SERVICE" "$BACKUP_DIR/calibration-service.conf"; else : > "$BACKUP_DIR/calibration-service.absent"; fi
if [[ -f "/etc/systemd/system/$CALIBRATION_TIMER" ]]; then cp -a "/etc/systemd/system/$CALIBRATION_TIMER" "$BACKUP_DIR/calibration-timer.conf"; else : > "$BACKUP_DIR/calibration-timer.absent"; fi
for unit in "$SYNC_SERVICE" "$SYNC_TIMER" "$LEARNING_SERVICE" "$LEARNING_TIMER" "$BACKUP_SERVICE" "$BACKUP_TIMER"; do
    key=${unit//./_}
    if [[ -e "/etc/systemd/system/$unit" || -L "/etc/systemd/system/$unit" ]]; then cp -a "/etc/systemd/system/$unit" "$BACKUP_DIR/$key.conf"; else : > "$BACKUP_DIR/$key.absent"; fi
    systemctl is-active --quiet "$unit" && echo 1 > "$BACKUP_DIR/$key-was-active" || echo 0 > "$BACKUP_DIR/$key-was-active"
    systemctl is-enabled --quiet "$unit" && echo 1 > "$BACKUP_DIR/$key-was-enabled" || echo 0 > "$BACKUP_DIR/$key-was-enabled"
done
systemctl is-active --quiet "$CALIBRATION_SERVICE" && echo 1 > "$BACKUP_DIR/calibration-service-was-active" || echo 0 > "$BACKUP_DIR/calibration-service-was-active"
systemctl is-active --quiet "$CALIBRATION_TIMER" && echo 1 > "$BACKUP_DIR/calibration-timer-was-active" || echo 0 > "$BACKUP_DIR/calibration-timer-was-active"
systemctl is-enabled --quiet "$CALIBRATION_TIMER" && echo 1 > "$BACKUP_DIR/calibration-timer-was-enabled" || echo 0 > "$BACKUP_DIR/calibration-timer-was-enabled"
if [[ -L "$CURRENT_LINK" ]]; then readlink -f "$CURRENT_LINK" > "$BACKUP_DIR/current-target"; else : > "$BACKUP_DIR/current-absent"; fi
systemctl is-active --quiet "$WEB_SERVICE" && echo 1 > "$BACKUP_DIR/web-was-active" || echo 0 > "$BACKUP_DIR/web-was-active"
systemctl is-active --quiet "$LEARNING_SERVICE" && echo 1 > "$BACKUP_DIR/learning-was-active" || echo 0 > "$BACKUP_DIR/learning-was-active"
systemctl is-active --quiet "$LEARNING_TIMER" && echo 1 > "$BACKUP_DIR/learning-timer-was-active" || echo 0 > "$BACKUP_DIR/learning-timer-was-active"
systemctl is-active --quiet "$SYNC_TIMER" && echo 1 > "$BACKUP_DIR/sync-timer-was-active" || echo 0 > "$BACKUP_DIR/sync-timer-was-active"
systemctl is-enabled --quiet "$SYNC_TIMER" && echo 1 > "$BACKUP_DIR/sync-timer-was-enabled" || echo 0 > "$BACKUP_DIR/sync-timer-was-enabled"
ln -sfn "$BACKUP_DIR" "$UPDATE_BACKUPS/latest"

SWITCH_STARTED=1
ln -sfn "$RELEASE" "$CURRENT_LINK"
install -d -o root -g root -m 0755 "$WEB_DROPIN_DIR" "$LEARNING_DROPIN_DIR"
cat > "$WEB_DROPIN" <<EOF
[Service]
WorkingDirectory=$RELEASE
Environment=PYTHONPATH=$RELEASE:$RELEASE/src
Environment=LAMBDA_WEB_PGPASSFILE=$PASSFILE
Environment=LAMBDA_MLS_DATA_DIR=$PERSISTENT_DATA
Environment=LAMBDA_MLS_POSTGRES_LEAGUE_ID=253
ExecStart=
ExecStart=$VENV/bin/python -m uvicorn backend.platform.api.app:app --host 0.0.0.0 --port 8502 --workers 1
ReadWritePaths=
EOF
cat > "$LEARNING_DROPIN" <<EOF
[Service]
WorkingDirectory=$RELEASE
Environment=PYTHONPATH=$RELEASE:$RELEASE/src
Environment=LAMBDA_SYNC_PGPASSFILE=$SYNC_PASSFILE
Environment=LAMBDA_MLS_DATA_DIR=$PERSISTENT_DATA
Environment=LAMBDA_MLS_POSTGRES_LEAGUE_ID=253
ExecStart=
ExecStart=$VENV/bin/python -m backend.leagues.mls.learning_job
ReadWritePaths=
EOF
chown root:root "$WEB_DROPIN" "$LEARNING_DROPIN"
chmod 0644 "$WEB_DROPIN" "$LEARNING_DROPIN"
install -o root -g root -m 0644 "$RELEASE/deploy/systemd/$SYNC_SERVICE" "/etc/systemd/system/$SYNC_SERVICE"
install -o root -g root -m 0644 "$RELEASE/deploy/systemd/$SYNC_TIMER" "/etc/systemd/system/$SYNC_TIMER"
sed -e "s|@RELEASE@|$RELEASE|g" -e "s|@VENV@|$VENV|g" \
    "$RELEASE/deploy/systemd/$LEARNING_SERVICE" > "/etc/systemd/system/$LEARNING_SERVICE"
install -o root -g root -m 0644 "$RELEASE/deploy/systemd/$LEARNING_TIMER" "/etc/systemd/system/$LEARNING_TIMER"
install -o root -g root -m 0644 "$RELEASE/deploy/systemd/$BACKUP_TIMER" "/etc/systemd/system/$BACKUP_TIMER"
install -o root -g root -m 0644 "$RELEASE/deploy/systemd/$BACKUP_SERVICE" "/etc/systemd/system/$BACKUP_SERVICE"
sed -e "s|@RELEASE@|$RELEASE|g" -e "s|@VENV@|$VENV|g" \
    "$RELEASE/deploy/systemd/$CALIBRATION_SERVICE" \
    > "/etc/systemd/system/$CALIBRATION_SERVICE"
install -o root -g root -m 0644 \
    "$RELEASE/deploy/systemd/lambda-mls-calibration.timer" \
    "/etc/systemd/system/$CALIBRATION_TIMER"
chmod 0644 "/etc/systemd/system/$CALIBRATION_SERVICE"
systemd-analyze verify "$WEB_SERVICE" "$LEARNING_SERVICE" "$LEARNING_TIMER" "$CALIBRATION_SERVICE" "$CALIBRATION_TIMER" "$SYNC_SERVICE" "$SYNC_TIMER" "$BACKUP_SERVICE" "$BACKUP_TIMER" || fail "systemd unit verification failed."

systemctl daemon-reload
systemctl restart "$WEB_SERVICE"
systemctl is-active --quiet "$WEB_SERVICE" || fail "Updated web service did not remain active."
if [[ "$(cat "$BACKUP_DIR/learning-was-active")" == 1 ]]; then
    systemctl restart "$LEARNING_SERVICE"
    systemctl is-active --quiet "$LEARNING_SERVICE" || fail "Previously active learning service did not remain active."
fi
[[ "$(systemctl show "$WEB_SERVICE" --property=User --value)" == lambda-web ]] || fail "Updated service user changed unexpectedly."
HEALTHY=0
for attempt in $(seq 1 30); do
    if curl --silent --show-error --fail --max-time 3 http://127.0.0.1:8502/health >/dev/null; then HEALTHY=1; break; fi
    sleep 1
done
[[ "$HEALTHY" -eq 1 ]] || fail "Updated API did not pass /health on port 8502."

# Populate the isolated database immediately on installation; do not wait for
# the first timer tick. The sync process uses the dedicated source reader and
# Lambda writer identities and performs all writes only in the Lambda cluster.
systemd-run --quiet --wait --collect --unit=lambda-sync-initial \
    --property=User=lambda-sync --property=Group=lambda-web \
    --property=CPUQuota=50% --property=MemoryMax=512M \
    --property=TimeoutStartSec=30min --property=UMask=0077 \
    --setenv=PYTHONPATH="$RELEASE:$RELEASE/src" \
    --setenv=LAMBDA_SOURCE_PGPASSFILE="$SECRETS/source.pgpass" \
    --setenv=LAMBDA_SYNC_PGPASSFILE="$SYNC_PASSFILE" \
    --setenv=PYTHONUNBUFFERED=1 --setenv=PYTHONDONTWRITEBYTECODE=1 \
    "$VENV/bin/python" -m backend.platform.sync.mls_sync \
    || fail "Initial full MLS source synchronization failed; automatic rollback will restore the previous release."

# The initial sync is a transient systemd-run unit, so lambda-sync.service's
# OnSuccess hook does not run. Execute the first learning pass explicitly,
# then create and verify the first backup before exposing the new release.
systemd-run --quiet --wait --collect --unit=lambda-mls-learning-initial \
    --property=User=lambda-sync --property=Group=lambda-web \
    --property=CPUQuota=50% --property=MemoryMax=384M \
    --property=TimeoutStartSec=30min --property=UMask=0077 \
    --setenv=PYTHONPATH="$RELEASE:$RELEASE/src" \
    --setenv=LAMBDA_SYNC_PGPASSFILE="$SYNC_PASSFILE" \
    --setenv=LAMBDA_MLS_DATA_DIR="$PERSISTENT_DATA" \
    --setenv=LAMBDA_MLS_POSTGRES_LEAGUE_ID=253 \
    --setenv=PYTHONUNBUFFERED=1 --setenv=PYTHONDONTWRITEBYTECODE=1 \
    "$VENV/bin/python" -m backend.leagues.mls.learning_job \
    || fail "Initial MLS Lambda recalculation or snapshot persistence failed; automatic rollback will restore the previous release."

LEARNING_STATUS=$(runuser -u postgres -- psql -X -A -t -v ON_ERROR_STOP=1 -p 5433 -d lambda \
    -c "SELECT status FROM common.job_status WHERE job_name='mls_learning'")
[[ "$LEARNING_STATUS" == "success" ]] || fail "Initial MLS learning job did not record success."

systemd-run --quiet --wait --collect --unit=lambda-db-backup-initial \
    --property=TimeoutStartSec=30min --property=UMask=0077 \
    /bin/bash "$RELEASE/deploy/backup-lambda-db.sh" \
    || fail "Initial isolated Lambda database backup failed; automatic rollback will restore the previous release."

BACKUP_STATUS=$(runuser -u postgres -- psql -X -A -t -v ON_ERROR_STOP=1 -p 5433 -d lambda \
    -c "SELECT status FROM common.job_status WHERE job_name='lambda_backup'")
[[ "$BACKUP_STATUS" == "success" ]] || fail "Initial Lambda database backup did not record success."

# Exercise the real read-only team endpoint before enabling daily sync.
TEAM_ID=$(curl --silent --show-error --fail --max-time 10 \
    http://127.0.0.1:8502/api/v1/mls/standings/west |
    "$VENV/bin/python" -c '
import json
import sys
payload = json.load(sys.stdin)
if payload.get("database") != "connected_read_only":
    raise SystemExit("MLS standings are not backed by the isolated read-only database")
teams = payload.get("data") or []
team = next((row for row in teams if row.get("id")), None)
if team is None:
    raise SystemExit("No MLS team is available for the live Lambda consistency check")
print(int(team["id"]))
') || fail "Could not obtain an MLS team for the live Lambda consistency check."

curl --silent --show-error --fail --max-time 20 \
    "http://127.0.0.1:8502/api/v1/mls/teams/$TEAM_ID" |
    "$VENV/bin/python" -c '
import json
import sys
from decimal import Decimal, InvalidOperation
payload = json.load(sys.stdin)
if payload.get("database") != "connected_read_only":
    raise SystemExit("MLS team endpoint is not backed by the isolated read-only database")
data = payload.get("data") or {}
matches = (data.get("next_three") or []) + (data.get("last_five") or [])
def number(value):
    if value in (None, "", "—"):
        return None
    try:
        return Decimal(str(value).replace(",", "."))
    except InvalidOperation:
        raise SystemExit("Invalid Lambda value returned by the MLS team endpoint")
checked = 0
for match in matches:
    own = number(match.get("lambda_team"))
    opponent = number(match.get("lambda_opponent"))
    total = number(match.get("lambda_total"))
    if own is None or opponent is None or total is None:
        continue
    if abs((own + opponent) - total) > Decimal("0.011"):
        raise SystemExit(
            "Lambda consistency failure for fixture {}: {} + {} != {}".format(
                match.get("fixture_id", "unknown"), own, opponent, total
            )
        )
    checked += 1
if checked == 0:
    raise SystemExit("No complete match Lambda triplet was available for live verification")
print("Live Lambda consistency verified: team + opponent = total on {} match rows (team {}).".format(
    checked, data.get("team_id")
))
' || fail "Live Lambda consistency check failed; automatic rollback will restore the previous release."
if [[ "$(cat "$BACKUP_DIR/learning-timer-was-active")" == 1 ]]; then
    systemctl is-active --quiet "$LEARNING_TIMER" || fail "Previously active learning timer is no longer active."
fi
systemctl disable --now "$LEARNING_TIMER" >/dev/null 2>&1 || true
systemctl disable --now "$BACKUP_TIMER" >/dev/null 2>&1 || true
systemctl enable --now "$SYNC_TIMER"
systemctl is-active --quiet "$SYNC_TIMER" || fail "Daily MLS sync timer did not activate."
systemctl enable --now "$CALIBRATION_TIMER"
systemctl is-active --quiet "$CALIBRATION_TIMER" || fail "Weekly MLS calibration timer did not activate."
install -d -o lambda-sync -g lambda-web -m 0750 /var/lib/lambda-mls-calibration
systemd-run --quiet --wait --collect --unit=lambda-mls-calibration-initial \
    --property=User=lambda-sync --property=Group=lambda-web \
    --property=CPUQuota=50% --property=MemoryMax=768M \
    --property=TimeoutStartSec=45min --property=UMask=0077 \
    --setenv=PYTHONPATH="$RELEASE:$RELEASE/src" \
    --setenv=LAMBDA_SYNC_PGPASSFILE="$SYNC_PASSFILE" \
    --setenv=LAMBDA_MLS_CALIBRATION_REPORT_DIR=/var/lib/lambda-mls-calibration \
    --setenv=PYTHONUNBUFFERED=1 --setenv=PYTHONDONTWRITEBYTECODE=1 \
    --setenv=LAMBDA_MLS_CALIBRATION_WEEKLY_ONLY=0 \
    "$VENV/bin/python" -m backend.leagues.mls.calibration_job \
    || fail "Initial MLS calibration process failed; automatic rollback will restore the previous release."

SUCCESS=1
SWITCH_STARTED=0
printf 'Lambda update successful.\nCommit: %s\nRelease: %s\nPersistent data: %s\nService: %s (port 8502)\nDaily sync timer: enabled\nRecalculation: triggered only after successful sync\nBackup: triggered only after successful recalculation\nWeekly calibration timer: enabled; initial calibration executed\nRollback backup: %s\nManual rollback: sudo bash %s/deploy/rollback-existing-install.sh\n' \
    "$COMMIT" "$RELEASE" "$PERSISTENT_DATA" "$WEB_SERVICE" "$BACKUP_DIR" "$RELEASE"
