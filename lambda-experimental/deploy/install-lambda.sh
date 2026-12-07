#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=/opt/lambda-experimental
BRANCH=feat/lambda-mls-complete
VENV=$ROOT/.venv
OLD_SERVICE=lambda-mls-api.service
WEB_SERVICE=lambda-mls-web.service
LEARNING_SERVICE=lambda-mls-learning.service
LEARNING_TIMER=lambda-mls-learning.timer
STATE=$ROOT/.lambda-mls-deployment-state
STAGE=
RELEASE=
RELEASE_CREATED=0
UNITS_INSTALLED=0
ROLLBACK_SCRIPT_INSTALLED=0
MIGRATION_STARTED=0
OLD_ACTIVE=0
OLD_ENABLED=0
LEARNING_BACKUP=
PREV_TIMER_ENABLED=0
PREV_TIMER_ACTIVE=0
PREV_SERVICE_ACTIVE=0

fail() {
    printf 'Lambda installer: %s\n' "$1" >&2
    exit 1
}

restore_learning_units() {
    if [[ -n "$LEARNING_BACKUP" && -d "$LEARNING_BACKUP" ]]; then
        install -o root -g root -m 0644 "$LEARNING_BACKUP/$LEARNING_SERVICE" "/etc/systemd/system/$LEARNING_SERVICE"
        install -o root -g root -m 0644 "$LEARNING_BACKUP/$LEARNING_TIMER" "/etc/systemd/system/$LEARNING_TIMER"
        systemctl daemon-reload >/dev/null 2>&1 || true
        if [[ "$PREV_TIMER_ENABLED" == "1" ]]; then systemctl enable "$LEARNING_TIMER" >/dev/null 2>&1 || true; else systemctl disable "$LEARNING_TIMER" >/dev/null 2>&1 || true; fi
        if [[ "$PREV_SERVICE_ACTIVE" == "1" ]]; then systemctl start "$LEARNING_SERVICE" >/dev/null 2>&1 || true; else systemctl stop "$LEARNING_SERVICE" >/dev/null 2>&1 || true; fi
        if [[ "$PREV_TIMER_ACTIVE" == "1" ]]; then systemctl start "$LEARNING_TIMER" >/dev/null 2>&1 || true; else systemctl stop "$LEARNING_TIMER" >/dev/null 2>&1 || true; fi
    else
        rm -f "/etc/systemd/system/$LEARNING_SERVICE" "/etc/systemd/system/$LEARNING_TIMER"
        systemctl daemon-reload >/dev/null 2>&1 || true
    fi
}
on_exit() {
    rc=$1
    if [[ "$rc" -ne 0 && "$UNITS_INSTALLED" -eq 1 ]]; then
        systemctl disable --now "$LEARNING_TIMER" >/dev/null 2>&1 || true
        systemctl stop "$LEARNING_SERVICE" "$WEB_SERVICE" >/dev/null 2>&1 || true
        systemctl disable "$WEB_SERVICE" >/dev/null 2>&1 || true
        rm -f "/etc/systemd/system/$WEB_SERVICE"
        restore_learning_units
        if [[ "$MIGRATION_STARTED" -eq 1 ]]; then
            if [[ "$OLD_ENABLED" -eq 1 ]]; then systemctl enable "$OLD_SERVICE" >/dev/null 2>&1 || true; else systemctl disable "$OLD_SERVICE" >/dev/null 2>&1 || true; fi
            if [[ "$OLD_ACTIVE" -eq 1 ]]; then systemctl start "$OLD_SERVICE" >/dev/null 2>&1 || true; fi
        fi
        rm -f "$STATE"
    fi
    if [[ "$rc" -ne 0 ]]; then
        rm -f "$STATE" "$STATE.tmp"
        if [[ "$ROLLBACK_SCRIPT_INSTALLED" -eq 1 ]]; then rm -f "$ROOT/rollback-lambda.sh"; fi
        if [[ "$RELEASE_CREATED" -eq 1 && -n "$RELEASE" && -d "$RELEASE" ]]; then rm -rf "$RELEASE"; fi
    fi
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then rm -rf "$STAGE"; fi
    exit "$rc"
}
trap 'on_exit $?' EXIT

[[ "$EUID" -eq 0 ]] || fail "Run this script with sudo/root."
[[ -d "$ROOT/.git" ]] || fail "Git repository not found at $ROOT."
[[ -x "$VENV/bin/python" ]] || fail "The approved Lambda virtualenv is missing: $VENV."
[[ -f "$ROOT/.pgpass" ]] || fail "The protected Lambda .pgpass file is missing."
[[ "$(stat -c '%a' "$ROOT/.pgpass")" == "600" ]] || fail "The existing Lambda .pgpass must have mode 0600."
command -v git >/dev/null || fail "git is required."
command -v tar >/dev/null || fail "tar is required."
command -v systemctl >/dev/null || fail "systemd is required."
command -v runuser >/dev/null || fail "runuser is required."
command -v curl >/dev/null || fail "curl is required."
systemctl cat "$OLD_SERVICE" >/dev/null 2>&1 || fail "The existing rollback service $OLD_SERVICE was not found."
[[ ! -e "$STATE" ]] || fail "A deployment state already exists; use the rollback script before another install."
[[ ! -e "/etc/systemd/system/$WEB_SERVICE" ]] || fail "The Lambda web unit already exists; inspect it before reinstalling."
if [[ -e "/etc/systemd/system/$LEARNING_SERVICE" || -e "/etc/systemd/system/$LEARNING_TIMER" ]]; then
    [[ -f "/etc/systemd/system/$LEARNING_SERVICE" && -f "/etc/systemd/system/$LEARNING_TIMER" ]] || fail "The existing learning service and timer must both be regular unit files."
fi

git -C "$ROOT" fetch --no-tags origin "$BRANCH"
COMMIT=$(git -C "$ROOT" rev-parse FETCH_HEAD)
[[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || fail "Could not resolve the fetched release commit."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/backend/platform/api/app.py" || fail "The fetched commit does not contain the Lambda API."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/systemd/lambda-mls-web.service" || fail "The fetched commit does not contain the web service unit."
git -C "$ROOT" cat-file -e "$COMMIT:lambda-experimental/deploy/rollback-lambda.sh" || fail "The fetched commit does not contain the rollback script."

mkdir -p "$ROOT/releases"
RELEASE=$ROOT/releases/mls-$COMMIT
[[ ! -e "$RELEASE" ]] || fail "Release directory already exists: $RELEASE."
STAGE=$(mktemp -d "$ROOT/.lambda-stage.XXXXXX")
git -C "$ROOT" archive "$COMMIT" lambda-experimental | tar -x -C "$STAGE"
[[ -f "$STAGE/lambda-experimental/backend/platform/api/app.py" ]] || fail "The staged Lambda source is incomplete."
mv "$STAGE/lambda-experimental" "$RELEASE"
RELEASE_CREATED=1
rm -rf "$STAGE"
STAGE=

if ! getent group lambda-web >/dev/null 2>&1; then
    groupadd --system lambda-web
fi
if ! id lambda-web >/dev/null 2>&1; then
    useradd --system --no-create-home --gid lambda-web --shell /usr/sbin/nologin lambda-web
fi
if [[ "$(id -gn lambda-web)" != "lambda-web" ]]; then
    usermod --gid lambda-web lambda-web
fi
[[ "$(id -u lambda-web)" -ne 0 ]] || fail "lambda-web must not be root."

chown -R root:lambda-web "$RELEASE"
find "$RELEASE" -type d -exec chmod 0750 {} +
find "$RELEASE" -type f -exec chmod 0640 {} +
install -o lambda-web -g lambda-web -m 0600 "$ROOT/.pgpass" "$RELEASE/.pgpass"
mkdir -p "$RELEASE/data"
chown lambda-web:lambda-web "$RELEASE/data"
chmod 0700 "$RELEASE/data"
"$VENV/bin/python" -c 'import fastapi, uvicorn, psycopg2' || fail "The existing Lambda virtualenv is missing a required package."
"$VENV/bin/python" -m pip check || fail "The existing Lambda virtualenv has dependency conflicts."
runuser -u lambda-web -- env \
    LAMBDA_PGPASSFILE="$RELEASE/.pgpass" \
    LAMBDA_MLS_DATA_DIR="$RELEASE/data" \
    PYTHONPATH="$RELEASE:$RELEASE/src" \
    "$VENV/bin/python" -m backend.leagues.mls.preflight \
    || fail "The read-only MLS data preflight failed; the previous API service has not been stopped."

install -o root -g root -m 0750 "$RELEASE/deploy/rollback-lambda.sh" "$ROOT/rollback-lambda.sh"
ROLLBACK_SCRIPT_INSTALLED=1

if [[ -f "/etc/systemd/system/$LEARNING_SERVICE" ]]; then
    PREV_SERVICE_ACTIVE=0
    PREV_TIMER_ENABLED=0
    PREV_TIMER_ACTIVE=0
    systemctl is-active --quiet "$LEARNING_SERVICE" && PREV_SERVICE_ACTIVE=1 || true
    systemctl is-enabled --quiet "$LEARNING_TIMER" && PREV_TIMER_ENABLED=1 || true
    systemctl is-active --quiet "$LEARNING_TIMER" && PREV_TIMER_ACTIVE=1 || true
    LEARNING_BACKUP=$ROOT/.lambda-mls-previous-units-$COMMIT
    [[ ! -e "$LEARNING_BACKUP" ]] || fail "A previous-unit backup already exists: $LEARNING_BACKUP."
    install -d -o root -g root -m 0700 "$LEARNING_BACKUP"
    cp -a "/etc/systemd/system/$LEARNING_SERVICE" "$LEARNING_BACKUP/$LEARNING_SERVICE"
    cp -a "/etc/systemd/system/$LEARNING_TIMER" "$LEARNING_BACKUP/$LEARNING_TIMER"
    systemctl disable --now "$LEARNING_TIMER" >/dev/null 2>&1 || true
    systemctl stop "$LEARNING_SERVICE" >/dev/null 2>&1 || true
fi
UNITS_INSTALLED=1

sed -e "s|@RELEASE@|$RELEASE|g" -e "s|@VENV@|$VENV|g" \
    "$RELEASE/deploy/systemd/lambda-mls-web.service" \
    > "/etc/systemd/system/$WEB_SERVICE"
sed -e "s|@RELEASE@|$RELEASE|g" -e "s|@VENV@|$VENV|g" \
    "$RELEASE/deploy/systemd/lambda-mls-learning.service" \
    > "/etc/systemd/system/$LEARNING_SERVICE"
install -o root -g root -m 0644 \
    "$RELEASE/deploy/systemd/lambda-mls-learning.timer" \
    "/etc/systemd/system/$LEARNING_TIMER"
chmod 0644 "/etc/systemd/system/$WEB_SERVICE" "/etc/systemd/system/$LEARNING_SERVICE"

if systemctl is-active --quiet "$OLD_SERVICE"; then OLD_ACTIVE=1; fi
if systemctl is-enabled --quiet "$OLD_SERVICE"; then OLD_ENABLED=1; fi
printf '%s\n' "$RELEASE" "$OLD_ACTIVE" "$OLD_ENABLED" "${LEARNING_BACKUP:--}" "$PREV_TIMER_ENABLED" "$PREV_TIMER_ACTIVE" "$PREV_SERVICE_ACTIVE" > "$STATE.tmp"
chmod 0600 "$STATE.tmp"
mv "$STATE.tmp" "$STATE"

MIGRATION_STARTED=1
systemctl daemon-reload
systemctl stop "$OLD_SERVICE"
systemctl disable "$OLD_SERVICE"
systemctl enable "$WEB_SERVICE"
systemctl start "$WEB_SERVICE"

HEALTHY=0
for attempt in $(seq 1 30); do
    if curl --silent --show-error --fail http://127.0.0.1:8502/health >/dev/null; then
        HEALTHY=1
        break
    fi
    sleep 1
done
[[ "$HEALTHY" -eq 1 ]] || fail "The new Lambda API did not become healthy on port 8502."
[[ "$(systemctl show --property=User --value "$WEB_SERVICE")" == "lambda-web" ]] || fail "The API service is not running as lambda-web."
systemctl enable --now "$LEARNING_TIMER"
systemctl is-active --quiet "$WEB_SERVICE" || fail "The new Lambda API service is not active."
systemctl is-active --quiet "$LEARNING_TIMER" || fail "The daily Lambda timer is not active."

MIGRATION_STARTED=0
printf 'Lambda deployment successful.\nRelease: %s\nService: %s (lambda-web, port 8502)\nDaily recalculation: %s\nRollback: sudo bash %s/rollback-lambda.sh\n' \
    "$COMMIT" "$WEB_SERVICE" "$LEARNING_TIMER" "$ROOT"
