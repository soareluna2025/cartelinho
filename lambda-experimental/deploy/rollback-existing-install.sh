#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=/opt/lambda-experimental
WEB_SERVICE=lambda-mls-web.service
LEARNING_SERVICE=lambda-mls-learning.service
LEARNING_TIMER=lambda-mls-learning.timer
CALIBRATION_SERVICE=lambda-mls-calibration.service
CALIBRATION_TIMER=lambda-mls-calibration.timer
SYNC_TIMER=lambda-sync.timer
UPDATE_BACKUPS=$ROOT/update-backups
BACKUP_DIR=$UPDATE_BACKUPS/latest
CURRENT_LINK=$ROOT/current
WEB_DROPIN_DIR=/etc/systemd/system/$WEB_SERVICE.d
LEARNING_DROPIN_DIR=/etc/systemd/system/$LEARNING_SERVICE.d
WEB_DROPIN=$WEB_DROPIN_DIR/zz-lambda-update.conf
LEARNING_DROPIN=$LEARNING_DROPIN_DIR/zz-lambda-update.conf

fail() { printf 'Lambda rollback: %s\n' "$1" >&2; exit 1; }
[[ "$EUID" -eq 0 ]] || fail "Run with sudo/root."
[[ -L "$BACKUP_DIR" ]] || fail "No saved updater backup was found."
BACKUP_DIR=$(readlink -f "$BACKUP_DIR")
case "$BACKUP_DIR" in "$UPDATE_BACKUPS"/*) ;; *) fail "Backup path is outside Lambda update backups." ;; esac
[[ -f "$BACKUP_DIR/web-was-active" ]] || fail "Updater backup is incomplete."
restore() {
    local live=$1 saved=$2 absent=$3
    if [[ -f "$saved" ]]; then
        install -o root -g root -m 0644 "$saved" "$live"
    elif [[ -f "$absent" ]]; then
        rm -f "$live"
    else
        fail "No saved state exists for $live."
    fi
}
restore "$WEB_DROPIN" "$BACKUP_DIR/web-dropin.conf" "$BACKUP_DIR/web-dropin.absent"
mkdir -p "$LEARNING_DROPIN_DIR"
restore "$LEARNING_DROPIN" "$BACKUP_DIR/learning-dropin.conf" "$BACKUP_DIR/learning-dropin.absent"
if [[ -f "$BACKUP_DIR/calibration-service.conf" || -f "$BACKUP_DIR/calibration-service.absent" ]]; then
    systemctl stop "$CALIBRATION_TIMER" "$CALIBRATION_SERVICE" >/dev/null 2>&1 || true
    restore "/etc/systemd/system/$CALIBRATION_SERVICE" "$BACKUP_DIR/calibration-service.conf" "$BACKUP_DIR/calibration-service.absent"
    restore "/etc/systemd/system/$CALIBRATION_TIMER" "$BACKUP_DIR/calibration-timer.conf" "$BACKUP_DIR/calibration-timer.absent"
fi
if [[ -f "$BACKUP_DIR/current-target" ]]; then
    target=$(cat "$BACKUP_DIR/current-target")
    case "$target" in "$ROOT"/releases/*) ;; *) fail "Saved current symlink target is outside Lambda releases." ;; esac
    ln -sfn "$target" "$CURRENT_LINK"
elif [[ -f "$BACKUP_DIR/current-absent" ]]; then
    rm -f "$CURRENT_LINK"
else
    fail "Saved current symlink state is missing."
fi
systemctl daemon-reload
if [[ -f "$BACKUP_DIR/calibration-timer-was-enabled" ]]; then
    if [[ "$(cat "$BACKUP_DIR/calibration-timer-was-enabled")" == 1 ]]; then systemctl enable "$CALIBRATION_TIMER"; else systemctl disable "$CALIBRATION_TIMER" || true; fi
    if [[ "$(cat "$BACKUP_DIR/calibration-timer-was-active")" == 1 ]]; then systemctl start "$CALIBRATION_TIMER"; else systemctl stop "$CALIBRATION_TIMER" || true; fi
    if [[ "$(cat "$BACKUP_DIR/calibration-service-was-active")" == 1 ]]; then systemctl start "$CALIBRATION_SERVICE"; fi
fi
if [[ "$(cat "$BACKUP_DIR/web-was-active")" == 1 ]]; then systemctl restart "$WEB_SERVICE"; else systemctl stop "$WEB_SERVICE" || true; fi
if [[ "$(cat "$BACKUP_DIR/learning-was-active")" == 1 ]]; then systemctl restart "$LEARNING_SERVICE"; fi
if [[ "$(cat "$BACKUP_DIR/learning-timer-was-active")" == 1 ]]; then systemctl start "$LEARNING_TIMER"; else systemctl stop "$LEARNING_TIMER" || true; fi
if [[ "$(cat "$BACKUP_DIR/sync-timer-was-enabled")" == 1 ]]; then systemctl enable "$SYNC_TIMER"; else systemctl disable "$SYNC_TIMER" || true; fi
if [[ "$(cat "$BACKUP_DIR/sync-timer-was-active")" == 1 ]]; then systemctl start "$SYNC_TIMER"; else systemctl stop "$SYNC_TIMER" || true; fi
printf 'Lambda rollback completed.\nPrevious web/learning configuration and current release pointer restored.\nRelease, database and persistent data retained.\n'
