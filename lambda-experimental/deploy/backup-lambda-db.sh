#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT=/opt/lambda-experimental
BACKUP_DIR=$ROOT/backups/lambda-db
record_failure() {
    local rc=$?
    if [[ "$rc" -ne 0 ]]; then
        runuser -u postgres -- psql --host=/var/run/postgresql --port=5433 --username=postgres --dbname=lambda \
            --set=ON_ERROR_STOP=1 --command="INSERT INTO common.job_status (job_name,last_started_at,last_finished_at,status,result,error_message,updated_at) VALUES ('lambda_backup',clock_timestamp(),clock_timestamp(),'failed','{}'::jsonb,'backup command failed',clock_timestamp()) ON CONFLICT (job_name) DO UPDATE SET last_started_at=clock_timestamp(),last_finished_at=clock_timestamp(),status='failed',error_message='backup command failed',updated_at=clock_timestamp()" >/dev/null 2>&1 || true
    fi
    return "$rc"
}
trap record_failure EXIT
mkdir -p "$BACKUP_DIR"
chown root:root "$BACKUP_DIR"
chmod 0700 "$BACKUP_DIR"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
FILE=$BACKUP_DIR/lambda-$STAMP.dump
TEMP_FILE=/var/lib/postgresql/lambda-$STAMP.dump
runuser -u postgres -- pg_dump --host=/var/run/postgresql --port=5433 --username=postgres --dbname=lambda --format=custom --no-owner --file="$TEMP_FILE"
runuser -u postgres -- pg_restore --list "$TEMP_FILE" >/dev/null
install -o root -g root -m 0600 "$TEMP_FILE" "$FILE"
rm -f "$TEMP_FILE"
runuser -u postgres -- psql --host=/var/run/postgresql --port=5433 --username=postgres --dbname=lambda \
    --set=ON_ERROR_STOP=1 --command="INSERT INTO common.job_status (job_name,last_started_at,last_success_at,last_finished_at,status,result,updated_at) VALUES ('lambda_backup',clock_timestamp(),clock_timestamp(),clock_timestamp(),'success',jsonb_build_object('file','$(basename "$FILE")','verified',true),clock_timestamp()) ON CONFLICT (job_name) DO UPDATE SET last_started_at=clock_timestamp(),last_success_at=clock_timestamp(),last_finished_at=clock_timestamp(),status='success',result=EXCLUDED.result,error_message=NULL,updated_at=clock_timestamp()"
find "$BACKUP_DIR" -type f -name 'lambda-*.dump' -mtime +14 -delete
printf 'Lambda database backup verified: %s\n' "$FILE"
