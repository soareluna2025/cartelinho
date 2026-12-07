#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=/opt/lambda-experimental
BRANCH=feat/lambda-stage2-isolated-db
VENV=$ROOT/.venv
WEB_SERVICE=lambda-mls-web.service
LEARNING_SERVICE=lambda-mls-learning.service
LEARNING_TIMER=lambda-mls-learning.timer
PERSISTENT_DATA=$ROOT/data
SECRETS=$ROOT/secrets
UPDATE_BACKUPS=$ROOT/update-backups
WEB_DROPIN_DIR=/etc/systemd/system/$WEB_SERVICE.d
LEARNING_DROPIN_DIR=/etc/systemd/system/$LEARNING_SERVICE.d
WEB_DROPIN=$WEB_DROPIN_DIR/zz-lambda-update.conf
LEARNING_DROPIN=$LEARNING_DROPIN_DIR/zz-lambda-update.conf
STAGE=
RELEASE=
BACKUP_DIR=
SWITCH_STARTED=0
SUCCESS=0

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

rollback_now() {
    [[ -n "$BACKUP_DIR" && -d "$BACKUP_DIR" ]] || return 1
    restore_dropin "$WEB_DROPIN" "$BACKUP_DIR/web-dropin.conf" "$BACKUP_DIR/web-dropin.absent" || return 1
    if [[ -f "$BACKUP_DIR/learning-dropin.conf" || -f "$BACKUP_DIR/learning-dropin.absent" ]]; then
        mkdir -p "$LEARNING_DROPIN_DIR"
        restore_dropin "$LEARNING_DROPIN" "$BACKUP_DIR/learning-dropin.conf" "$BACKUP_DIR/learning-dropin.absent" || return 1
    fi
    systemctl daemon-reload
    if [[ "$(cat "$BACKUP_DIR/web-was-active")" == 1 ]]; then
        systemctl restart "$WEB_SERVICE"
    else
        systemctl stop "$WEB_SERVICE" || true
    fi
    if [[ -f "$BACKUP_DIR/learning-was-active" && "$(cat "$BACKUP_DIR/learning-was-active")" == 1 ]]; then
        systemctl restart "$LEARNING_SERVICE"
    fi
    if [[ -f "$BACKUP_DIR/timer-was-active" ]]; then
        if [[ "$(cat "$BACKUP_DIR/timer-was-active")" == 1 ]]; then
            systemctl start "$LEARNING_TIMER"
        else
            systemctl stop "$LEARNING_TIMER" || true
        fi
    fi
}

on_exit() {
    local rc=$1
    if [[ "$rc" -ne 0 && "$SWITCH_STARTED" -eq 1 ]]; then
        printf 'Lambda updater: applying automatic rollback.\n' >&2
        rollback_now || printf 'Lambda updater: automatic rollback needs manual attention; backup: %s\n' "$BACKUP_DIR" >&2
    fi
    if [[ "$rc" -ne 0 && -n "$RELEASE" && -d "$RELEASE" && "$SUCCESS" -eq 0 ]]; then
        rm -rf "$RELEASE"
    fi
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then rm -rf "$STAGE"; fi
    exit "$rc"
}
trap 'on_exit $?' EXIT

[[ "$EUID" -eq 0 ]] || fail "Run with sudo/root."
[[ -d "$ROOT/.git" ]] || fail "Git repository not found at $ROOT."
[[ -x "$VENV/bin/python" ]] || fail "Approved virtualenv missing at $VENV."
systemctl cat "$WEB_SERVICE" >/dev/null 2>&1 || fail "Existing web service $WEB_SERVICE not found."
systemctl cat "$LEARNING_SERVICE" >/dev/null 2>&1 || fail "Existing learning service $LEARNING_SERVICE not found."
systemctl cat "$LEARNING_TIMER" >/dev/null 2>&1 || fail "Existing learning timer $LEARNING_TIMER not found."
[[ "$(systemctl show "$WEB_SERVICE" --property=User --value)" == lambda-web ]] || fail "Existing web service is not running as lambda-web."
systemctl is-active --quiet "$WEB_SERVICE" || fail "Existing web service is not active; refusing an unverified update."
command -v git >/dev/null && command -v tar >/dev/null && command -v runuser >/dev/null || fail "git, tar and runuser are required."
command -v systemctl >/dev/null && command -v curl >/dev/null || fail "systemctl and curl are required."
id lambda-web >/dev/null 2>&1 || fail "lambda-web service account is missing."

OLD_DATA_DIR=$(unit_env LAMBDA_MLS_DATA_DIR)
OLD_PASSFILE=$(unit_env LAMBDA_PGPASSFILE)
OLD_WORKDIR=$(systemctl show "$WEB_SERVICE" --property=WorkingDirectory --value)
[[ -n "$OLD_DATA_DIR" ]] || OLD_DATA_DIR=$OLD_WORKDIR/data
[[ -n "$OLD_PASSFILE" ]] || OLD_PASSFILE=$OLD_WORKDIR/.pgpass
case "$OLD_DATA_DIR" in "$ROOT"/*) ;; *) fail "Existing Lambda data path is outside $ROOT; refusing to copy it." ;; esac
case "$OLD_PASSFILE" in "$ROOT"/*) ;; *) fail "Existing Lambda passfile is outside $ROOT; refusing to copy it." ;; esac
[[ -d "$OLD_DATA_DIR" ]] || fail "Existing Lambda data directory not found: $OLD_DATA_DIR."
[[ -f "$OLD_PASSFILE" ]] || fail "Existing Lambda passfile not found."
[[ "$(stat -c '%a' "$OLD_PASSFILE")" == 600 ]] || fail "Existing Lambda passfile must have mode 0600."

git -C "$ROOT" fetch --no-tags origin "$BRANCH"
COMMIT=$(git -C "$ROOT" rev-parse FETCH_HEAD)
[[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || fail "Could not resolve update commit."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/backend/platform/api/app.py" || fail "Update commit has no Lambda API."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/systemd/lambda-mls-web.service" || fail "Update commit has no web unit."

mkdir -p "$ROOT/releases" "$PERSISTENT_DATA" "$SECRETS" "$UPDATE_BACKUPS"
chown lambda-web:lambda-web "$PERSISTENT_DATA"
chmod 0750 "$PERSISTENT_DATA"
install -d -o root -g lambda-web -m 0750 "$SECRETS"
PASSFILE=$SECRETS/lambda-web-source.pgpass
install -o lambda-web -g lambda-web -m 0600 "$OLD_PASSFILE" "$PASSFILE"

if [[ "$OLD_DATA_DIR" != "$PERSISTENT_DATA" ]]; then
    cp -an "$OLD_DATA_DIR/." "$PERSISTENT_DATA/"
fi
chown -R lambda-web:lambda-web "$PERSISTENT_DATA"
chmod 0700 "$PERSISTENT_DATA"

RELEASE=$ROOT/releases/mls-$COMMIT
[[ ! -e "$RELEASE" ]] || fail "Release already exists: $RELEASE."
STAGE=$(mktemp -d "$ROOT/.lambda-update-stage.XXXXXX")
git -C "$ROOT" archive "$COMMIT" lambda-experimental | tar -x -C "$STAGE"
[[ -f "$STAGE/lambda-experimental/backend/platform/api/app.py" ]] || fail "Staged API source is incomplete."
mv "$STAGE/lambda-experimental" "$RELEASE"
rm -rf "$STAGE"
STAGE=
chown -R root:lambda-web "$RELEASE"
find "$RELEASE" -type d -exec chmod 0750 {} +
find "$RELEASE" -type f -exec chmod 0640 {} +

"$VENV/bin/python" -c 'import fastapi, uvicorn, psycopg2' || fail "Required packages are missing from the approved virtualenv."
"$VENV/bin/python" -m pip check || fail "Virtualenv dependency check failed."
runuser -u lambda-web -- env \
    LAMBDA_PGPASSFILE="$PASSFILE" \
    LAMBDA_MLS_DATA_DIR="$PERSISTENT_DATA" \
    PYTHONPATH="$RELEASE:$RELEASE/src" \
    "$VENV/bin/python" -m backend.leagues.mls.preflight \
    || fail "Read-only MLS preflight failed; active service has not been restarted."

BACKUP_DIR=$UPDATE_BACKUPS/$COMMIT
[[ ! -e "$BACKUP_DIR" ]] || fail "Update backup already exists: $BACKUP_DIR."
install -d -o root -g root -m 0700 "$BACKUP_DIR"
if [[ -f "$WEB_DROPIN" ]]; then cp -a "$WEB_DROPIN" "$BACKUP_DIR/web-dropin.conf"; else : > "$BACKUP_DIR/web-dropin.absent"; fi
if [[ -f "$LEARNING_DROPIN" ]]; then cp -a "$LEARNING_DROPIN" "$BACKUP_DIR/learning-dropin.conf"; else : > "$BACKUP_DIR/learning-dropin.absent"; fi
systemctl is-active --quiet "$WEB_SERVICE" && echo 1 > "$BACKUP_DIR/web-was-active" || echo 0 > "$BACKUP_DIR/web-was-active"
systemctl is-active --quiet "$LEARNING_SERVICE" && echo 1 > "$BACKUP_DIR/learning-was-active" || echo 0 > "$BACKUP_DIR/learning-was-active"
systemctl is-active --quiet "$LEARNING_TIMER" && echo 1 > "$BACKUP_DIR/timer-was-active" || echo 0 > "$BACKUP_DIR/timer-was-active"
ln -sfn "$BACKUP_DIR" "$UPDATE_BACKUPS/latest"

SWITCH_STARTED=1
install -d -o root -g root -m 0755 "$WEB_DROPIN_DIR" "$LEARNING_DROPIN_DIR"
cat > "$WEB_DROPIN" <<EOF
[Service]
WorkingDirectory=$RELEASE
Environment=PYTHONPATH=$RELEASE:$RELEASE/src
Environment=LAMBDA_PGPASSFILE=$PASSFILE
Environment=LAMBDA_MLS_DATA_DIR=$PERSISTENT_DATA
Environment=LAMBDA_MLS_POSTGRES_LEAGUE_ID=253
ExecStart=
ExecStart=$VENV/bin/python -m uvicorn backend.platform.api.app:app --host 0.0.0.0 --port 8502 --workers 1
ReadWritePaths=
ReadWritePaths=$PERSISTENT_DATA
EOF
cat > "$LEARNING_DROPIN" <<EOF
[Service]
WorkingDirectory=$RELEASE
Environment=PYTHONPATH=$RELEASE:$RELEASE/src
Environment=LAMBDA_PGPASSFILE=$PASSFILE
Environment=LAMBDA_MLS_DATA_DIR=$PERSISTENT_DATA
Environment=LAMBDA_MLS_POSTGRES_LEAGUE_ID=253
ExecStart=
ExecStart=$VENV/bin/python -m backend.leagues.mls.learning_job
ReadWritePaths=
ReadWritePaths=$PERSISTENT_DATA
EOF
chown root:root "$WEB_DROPIN" "$LEARNING_DROPIN"
chmod 0644 "$WEB_DROPIN" "$LEARNING_DROPIN"
systemd-analyze verify "$WEB_SERVICE" "$LEARNING_SERVICE" || fail "systemd unit verification failed."

systemctl daemon-reload
systemctl restart "$WEB_SERVICE"
systemctl is-active --quiet "$WEB_SERVICE" || fail "Updated web service did not remain active."
[[ "$(systemctl show "$WEB_SERVICE" --property=User --value)" == lambda-web ]] || fail "Updated service user changed unexpectedly."
HEALTHY=0
for attempt in $(seq 1 30); do
    if curl --silent --show-error --fail --max-time 3 http://127.0.0.1:8502/health >/dev/null; then HEALTHY=1; break; fi
    sleep 1
done
[[ "$HEALTHY" -eq 1 ]] || fail "Updated API did not pass /health on port 8502."
if [[ "$(cat "$BACKUP_DIR/timer-was-active")" == 1 ]]; then
    systemctl is-active --quiet "$LEARNING_TIMER" || fail "Previously active daily timer is no longer active."
fi
SUCCESS=1
SWITCH_STARTED=0
printf 'Lambda update successful.\nCommit: %s\nRelease: %s\nPersistent data: %s\nService: %s (port 8502)\nRollback backup: %s\nManual rollback: sudo bash %s/deploy/rollback-existing-install.sh\n' \
    "$COMMIT" "$RELEASE" "$PERSISTENT_DATA" "$WEB_SERVICE" "$BACKUP_DIR" "$RELEASE"
