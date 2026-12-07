#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=/opt/lambda-experimental
STATE=$ROOT/.lambda-mls-deployment-state
OLD_SERVICE=lambda-mls-api.service
WEB_SERVICE=lambda-mls-web.service
LEARNING_SERVICE=lambda-mls-learning.service
LEARNING_TIMER=lambda-mls-learning.timer

fail() {
    printf 'Lambda rollback: %s\n' "$1" >&2
    exit 1
}

[[ "$EUID" -eq 0 ]] || fail "Run this script with sudo/root."
[[ -f "$STATE" ]] || fail "No saved Lambda deployment state was found."
RELEASE= OLD_ACTIVE= OLD_ENABLED= LEARNING_BACKUP=- PREV_TIMER_ENABLED=0 PREV_TIMER_ACTIVE=0 PREV_SERVICE_ACTIVE=0
{
    IFS= read -r RELEASE
    IFS= read -r OLD_ACTIVE
    IFS= read -r OLD_ENABLED
    IFS= read -r LEARNING_BACKUP || true
    IFS= read -r PREV_TIMER_ENABLED || true
    IFS= read -r PREV_TIMER_ACTIVE || true
    IFS= read -r PREV_SERVICE_ACTIVE || true
} < "$STATE"
case "$RELEASE" in "$ROOT"/releases/mls-*) ;; *) fail "The saved release path is outside the Lambda releases directory." ;; esac
[[ "$OLD_ACTIVE" == 0 || "$OLD_ACTIVE" == 1 ]] || fail "Invalid previous service state."
[[ "$OLD_ENABLED" == 0 || "$OLD_ENABLED" == 1 ]] || fail "Invalid previous enablement state."
[[ "$PREV_TIMER_ENABLED" == 0 || "$PREV_TIMER_ENABLED" == 1 ]] || fail "Invalid previous timer enablement state."
[[ "$PREV_TIMER_ACTIVE" == 0 || "$PREV_TIMER_ACTIVE" == 1 ]] || fail "Invalid previous timer activity state."
[[ "$PREV_SERVICE_ACTIVE" == 0 || "$PREV_SERVICE_ACTIVE" == 1 ]] || fail "Invalid previous learning service activity state."

if [[ "$LEARNING_BACKUP" != "-" ]]; then
    case "$LEARNING_BACKUP" in "$ROOT"/.lambda-mls-previous-units-*) ;; *) fail "The saved unit backup is outside the Lambda root." ;; esac
    [[ -f "$LEARNING_BACKUP/$LEARNING_SERVICE" && -f "$LEARNING_BACKUP/$LEARNING_TIMER" ]] || fail "The saved learning unit backup is incomplete."
fi

systemctl disable --now "$LEARNING_TIMER" >/dev/null 2>&1 || true
systemctl stop "$LEARNING_SERVICE" "$WEB_SERVICE" >/dev/null 2>&1 || true
systemctl disable "$WEB_SERVICE" >/dev/null 2>&1 || true
rm -f "/etc/systemd/system/$WEB_SERVICE"
if [[ "$LEARNING_BACKUP" != "-" ]]; then
    install -o root -g root -m 0644 "$LEARNING_BACKUP/$LEARNING_SERVICE" "/etc/systemd/system/$LEARNING_SERVICE"
    install -o root -g root -m 0644 "$LEARNING_BACKUP/$LEARNING_TIMER" "/etc/systemd/system/$LEARNING_TIMER"
else
    rm -f "/etc/systemd/system/$LEARNING_SERVICE" "/etc/systemd/system/$LEARNING_TIMER"
fi
systemctl daemon-reload

if [[ "$OLD_ENABLED" == 1 ]]; then systemctl enable "$OLD_SERVICE"; else systemctl disable "$OLD_SERVICE" >/dev/null 2>&1 || true; fi
if [[ "$OLD_ACTIVE" == 1 ]]; then systemctl start "$OLD_SERVICE"; fi

if [[ "$LEARNING_BACKUP" != "-" ]]; then
    if [[ "$PREV_TIMER_ENABLED" == 1 ]]; then systemctl enable "$LEARNING_TIMER"; else systemctl disable "$LEARNING_TIMER" >/dev/null 2>&1 || true; fi
    if [[ "$PREV_SERVICE_ACTIVE" == 1 ]]; then systemctl start "$LEARNING_SERVICE"; fi
    if [[ "$PREV_TIMER_ACTIVE" == 1 ]]; then systemctl start "$LEARNING_TIMER"; fi
fi

rm -f "$STATE"
printf 'Lambda rollback completed. Previous API and learning units restored.\nRelease retained for inspection: %s\n' "$RELEASE"
