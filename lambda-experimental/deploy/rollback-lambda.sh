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
RELEASE=
OLD_ACTIVE=
OLD_ENABLED=
{
    IFS= read -r RELEASE
    IFS= read -r OLD_ACTIVE
    IFS= read -r OLD_ENABLED
} < "$STATE"
case "$RELEASE" in
    "$ROOT"/releases/mls-*) ;;
    *) fail "The saved release path is outside the Lambda releases directory." ;;
esac
[[ "$OLD_ACTIVE" == "0" || "$OLD_ACTIVE" == "1" ]] || fail "Invalid previous service state."
[[ "$OLD_ENABLED" == "0" || "$OLD_ENABLED" == "1" ]] || fail "Invalid previous enablement state."

systemctl disable --now "$LEARNING_TIMER" >/dev/null 2>&1 || true
systemctl stop "$LEARNING_SERVICE" >/dev/null 2>&1 || true
systemctl stop "$WEB_SERVICE" >/dev/null 2>&1 || true
systemctl disable "$WEB_SERVICE" >/dev/null 2>&1 || true
rm -f "/etc/systemd/system/$WEB_SERVICE" \
      "/etc/systemd/system/$LEARNING_SERVICE" \
      "/etc/systemd/system/$LEARNING_TIMER"
systemctl daemon-reload

if [[ "$OLD_ENABLED" -eq 1 ]]; then
    systemctl enable "$OLD_SERVICE"
else
    systemctl disable "$OLD_SERVICE" >/dev/null 2>&1 || true
fi
if [[ "$OLD_ACTIVE" -eq 1 ]]; then
    systemctl start "$OLD_SERVICE"
fi

rm -f "$STATE"
printf 'Lambda rollback completed. Previous service restored: %s\nRelease retained for inspection: %s\n' \
    "$OLD_SERVICE" "$RELEASE"
