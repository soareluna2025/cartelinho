#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT=/opt/lambda-experimental
BACKUP_DIR=$ROOT/backups/lambda-db
install -d -o postgres -g postgres -m 0700 "$BACKUP_DIR"
FILE=$BACKUP_DIR/lambda-$(date -u +%Y%m%dT%H%M%SZ).dump
pg_dump --host=/var/run/postgresql --port=5433 --username=postgres --dbname=lambda --format=custom --no-owner --file="$FILE"
pg_restore --list "$FILE" >/dev/null
find "$BACKUP_DIR" -type f -name 'lambda-*.dump' -mtime +14 -delete
printf 'Lambda database backup verified: %s\n' "$FILE"
