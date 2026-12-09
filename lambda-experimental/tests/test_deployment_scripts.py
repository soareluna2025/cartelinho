from pathlib import Path
import subprocess

PROJECT = Path(__file__).resolve().parents[1]
DEPLOY = PROJECT / "deploy"


def test_existing_install_updater_and_rollback_have_valid_bash_syntax():
    for name in ("update-existing-install.sh", "rollback-existing-install.sh"):
        result = subprocess.run(
            ["bash", "-n", str(DEPLOY / name)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr


def test_updater_targets_existing_web_service_without_disabling_it():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    assert "WEB_SERVICE=lambda-mls-web.service" in updater
    assert "BRANCH=${LAMBDA_EXPERIMENTAL_BRANCH:-feat/lambda-stage2-isolated-db}" in updater
    assert "PERSISTENT_DATA=$ROOT/data" in updater
    assert "cp -an" in updater
    assert "LAMBDA_MLS_DATA_DIR=$PERSISTENT_DATA" in updater
    assert "systemctl restart" in updater
    assert "lambda-mls-api.service" not in updater
    assert 'systemctl disable "$WEB_SERVICE"' not in updater
    assert 'systemctl stop "$OLD_SERVICE"' not in updater
    for forbidden in ("scannerv2", "pm2", "nginx", "iptables", "ufw", "firewall-cmd"):
        assert forbidden not in updater.lower()


def test_updater_preflights_before_switch_and_keeps_releases_for_rollback():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    assert updater.index("-m backend.platform.db.lambda_preflight") < updater.index("SWITCH_STARTED=1")
    assert "automatic rollback" in updater
    assert "rm -rf \"$RELEASE\"" in updater
    assert "rm -rf \"$PERSISTENT_DATA\"" not in updater
    assert "rm -rf \"$ROOT/releases\"" not in updater


def test_updater_preserves_service_user_port_and_systemd_sandbox():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    assert "User=lambda-web" in updater or "property=User" in updater
    assert "--port 8502" in updater
    assert "ReadWritePaths=$PERSISTENT_DATA" not in updater
    assert "ReadWritePaths=" in updater
    assert "ln -sfn \"$RELEASE\" \"$CURRENT_LINK\"" in updater
    assert "systemctl enable --now \"$SYNC_TIMER\"" in updater
    assert "CALIBRATION_SERVICE=lambda-mls-calibration.service" in updater
    assert "CALIBRATION_TIMER=lambda-mls-calibration.timer" in updater
    assert "systemctl enable --now \"$CALIBRATION_TIMER\"" in updater
    assert "calibration-service.absent" in updater
    assert "--property=CPUQuota=50%" in updater
    assert "--property=MemoryMax=768M" in updater
    assert "--setenv=LAMBDA_MLS_CALIBRATION_WEEKLY_ONLY=0" in updater
    assert "lambda-mls-learning-initial" in updater
    assert "backend.leagues.mls.learning_job" in updater
    assert "lambda-db-backup-initial" in updater
    assert "backend.platform.sync.mls_sync" in updater
    assert updater.index("--unit=lambda-sync-initial") < updater.index("--unit=lambda-mls-learning-initial")
    assert updater.index("--unit=lambda-mls-learning-initial") < updater.index("--unit=lambda-db-backup-initial")
    assert updater.index("--unit=lambda-db-backup-initial") < updater.index("--unit=lambda-mls-calibration-initial")
    assert "SELECT status FROM common.job_status WHERE job_name='mls_learning'" in updater
    assert "SELECT status FROM common.job_status WHERE job_name='lambda_backup'" in updater
    assert "restore_calibration_timer_state" in updater
    assert 'systemctl restart "$LEARNING_SERVICE"' in updater
    assert "LAMBDA_WEB_PGPASSFILE=$PASSFILE" in updater


def test_manual_rollback_restores_dropins_without_deleting_data_or_release():
    rollback = (DEPLOY / "rollback-existing-install.sh").read_text()
    assert "zz-lambda-update.conf" in rollback
    assert "systemctl daemon-reload" in rollback
    assert "systemctl restart" in rollback
    assert "rm -rf" not in rollback
    assert "PERSISTENT_DATA" not in rollback
    assert "current-target" in rollback
    assert "sync-timer-was-enabled" in rollback
    assert "lambda-mls-calibration.service" in rollback
    assert "calibration-timer-was-enabled" in rollback



def test_setup_and_updater_apply_ordered_idempotent_migrations_only_to_lambda_db():
    setup = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    migration_glob = '[0-9][0-9][0-9]-*.sql'
    assert f'"$PROJECT"/deploy/sql/{migration_glob}' in setup
    assert f'"$RELEASE"/deploy/sql/{migration_glob}' in updater
    assert '-p "$PG_PORT" -U "$SYNC_ROLE" -d lambda' in setup
    assert '-f "$migration"' in setup
    assert 'runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p 5433 -d lambda < "$migration"' in updater
    assert "-p 5433 -d lambda -f \"$migration\"" not in updater
    assert updater.index('for migration in') < updater.index("-m backend.platform.db.lambda_preflight")
    assert "002-mls-calendar-2027.sql" not in updater

def test_source_preflight_runs_history_engine_from_elefant_before_lambda_sync():
    preflight = (PROJECT / "backend" / "leagues" / "mls" / "preflight.py").read_text()
    assert "from backend.core.read_only_db import connect_read_only" in preflight
    assert "FROM public.fixtures_history" in preflight
    assert "run_chronological_engine(history_rows, ACTIVE_CONFIG)" in preflight
    assert "_read_mls_history" not in preflight



def test_weekly_calibration_units_run_as_sync_role_without_formula_promotion():
    service = (DEPLOY / "systemd" / "lambda-mls-calibration.service").read_text()
    timer = (DEPLOY / "systemd" / "lambda-mls-calibration.timer").read_text()
    job = (PROJECT / "backend" / "leagues" / "mls" / "calibration_job.py").read_text()
    assert "User=lambda-sync" in service
    assert "Group=lambda-web" in service
    assert "LAMBDA_SYNC_PGPASSFILE=" in service
    assert "StateDirectory=lambda-mls-calibration" in service
    assert "backend.leagues.mls.calibration_job" in service
    assert "OnCalendar=Mon *-*-* 08:00:00 UTC" in timer
    assert "run_database_benchmarks()" in job
    assert "run_database_feature_benchmarks()" in job
    assert '"active_formula_changed": False' in job
    assert '"automatic_promotion": False' in job



def test_utc_sync_recalculation_backup_and_weekly_calibration_chain():
    sync_timer = (DEPLOY / "systemd" / "lambda-sync.timer").read_text()
    learning_timer = (DEPLOY / "systemd" / "lambda-mls-learning.timer").read_text()
    backup_timer = (DEPLOY / "systemd" / "lambda-db-backup.timer").read_text()
    calibration_timer = (DEPLOY / "systemd" / "lambda-mls-calibration.timer").read_text()
    sync_service = (DEPLOY / "systemd" / "lambda-sync.service").read_text()
    learning_service = (DEPLOY / "systemd" / "lambda-mls-learning.service").read_text()
    backup_service = (DEPLOY / "systemd" / "lambda-db-backup.service").read_text()
    updater = (DEPLOY / "update-existing-install.sh").read_text()

    assert "OnCalendar=*-*-* 06:30:00 UTC" in sync_timer
    assert "OnCalendar=Mon *-*-* 08:00:00 UTC" in calibration_timer
    assert "OnCalendar=*-*-* 00:00:00" in learning_timer
    assert "OnCalendar=*-*-* 00:00:00" in backup_timer
    assert "systemctl disable --now \"$LEARNING_TIMER\"" in updater
    assert "systemctl disable --now \"$BACKUP_TIMER\"" in updater
    assert "OnSuccess=lambda-mls-learning.service" in sync_service
    assert "User=lambda-sync" in learning_service
    assert "OnSuccess=lambda-db-backup.service" in learning_service
    assert "OnSuccess=lambda-mls-calibration.service" in backup_service


def test_web_and_ui_do_not_write_snapshots_or_show_removed_xg_coverage_and_nav():
    screens = (PROJECT / "backend" / "leagues" / "mls" / "screens.py").read_text()
    frontend = (PROJECT / "frontend" / "index.html").read_text()
    updater = (DEPLOY / "update-existing-install.sh").read_text()

    assert "persist_pre_match_snapshots" not in screens
    assert "read_database_snapshot" not in screens
    assert "lambda_snapshots" in screens
    assert "sourceCoverage" not in frontend
    assert "bottomNav" not in frontend
    assert "xG: American Soccer Analysis, CC BY-SA 4.0" not in frontend
    assert "American Soccer Analysis" not in frontend
    assert "xG ASA" not in frontend
    assert "Actualizat la" in frontend
    assert "36*60*60*1000" in frontend
    assert "LAMBDA_SYNC_PGPASSFILE=$SYNC_PASSFILE" in updater
    assert "ReadWritePaths=$PERSISTENT_DATA" not in updater


def test_repeated_deploy_reuses_verified_release_and_creates_unique_rollback_backup():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    assert ".lambda-commit" in updater
    assert "RELEASE_CREATED=1" in updater
    assert 'mktemp -d "$UPDATE_BACKUPS/$COMMIT.XXXXXX"' in updater
    assert "restore_managed_unit_files" in updater
    assert "restore_managed_unit_states" in updater


def test_database_backup_is_full_custom_dump_and_records_status():
    backup = (DEPLOY / "backup-lambda-db.sh").read_text()
    assert "--format=custom" in backup
    assert "pg_restore --list" in backup
    assert "lambda_backup" in backup
    assert "pg_dump" in backup
    assert "--schema" not in backup



def test_source_reader_gets_database_wide_read_only_access_with_match_event_column_allowlist():
    setup = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    updater = (DEPLOY / "update-existing-install.sh").read_text()

    for script in (setup, updater):
        assert "GRANT CONNECT ON DATABASE elefant TO cartelinho_reader" in script
        assert "GRANT USAGE ON SCHEMA %I TO cartelinho_reader" in script
        assert "GRANT SELECT ON ALL TABLES IN SCHEMA %I TO cartelinho_reader" in script
        assert "GRANT SELECT ON ALL SEQUENCES IN SCHEMA %I TO cartelinho_reader" in script
        assert "REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA %I FROM cartelinho_reader" in script
        assert "REVOKE USAGE, UPDATE ON ALL SEQUENCES IN SCHEMA %I FROM cartelinho_reader" in script
        assert "REVOKE INSERT (%1$s), UPDATE (%1$s), REFERENCES (%1$s)" in script
        assert "has_table_privilege" in script
        assert "has_column_privilege" in script
        assert "has_sequence_privilege" in script
        assert "has_schema_privilege" in script
        assert "pg_auth_members" in script
        assert "rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls" in script
        assert "owns source objects" in script

    assert "GRANT SELECT (" not in setup
    assert "REVOKE SELECT ON TABLE %I.%I FROM cartelinho_reader" in updater
    assert "GRANT SELECT (fixture_id, elapsed, elapsed_extra, team_id, player_id, player_name, assist_id, assist_name, type, detail, comments) ON TABLE %I.%I TO cartelinho_reader" in updater
    assert "match_events must expose only the approved eleven columns" in updater
    assert "a.attname <> ALL" in updater

    updater_sql = updater.split("DO $readonly_access$", 1)[1].split("$readonly_access$;", 1)[0]
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA" in updater_sql
    assert "INSERT INTO" not in updater_sql
    assert "UPDATE SET" not in updater_sql
    assert "UPDATE public." not in updater_sql
    assert "DELETE FROM" not in updater_sql
    assert "TRUNCATE TABLE" not in updater_sql

    setup_sql = setup.split("DO $readonly_access$", 1)[1].split("$readonly_access$;", 1)[0]
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA" in setup_sql
    assert "INSERT INTO" not in setup_sql
    assert "UPDATE SET" not in setup_sql
    assert "UPDATE public." not in setup_sql
    assert "DELETE FROM" not in setup_sql
    assert "TRUNCATE TABLE" not in setup_sql


def test_source_preflight_requires_select_on_every_match_event_column():
    preflight = (PROJECT / "backend" / "leagues" / "mls" / "preflight.py").read_text()
    for column in (
        "fixture_id", "elapsed", "elapsed_extra", "team_id", "player_id",
        "player_name", "assist_id", "assist_name", "type", "detail", "comments",
    ):
        assert f'"{column}"' in preflight
    assert '_column_access(cursor, "match_events", MATCH_EVENTS_COLUMNS)' in preflight
    assert '"match_events": {' in preflight
    assert "and match_events_ready" in preflight

def test_existing_updater_applies_read_only_acl_before_fetch_and_sync():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    grant_end = updater.index("DO $readonly_access$")
    grant_end = updater.index("$readonly_access$;", grant_end)
    fetch = updater.index('git -C "$ROOT" fetch', grant_end)
    sync = updater.index("--unit=lambda-sync-initial")
    assert grant_end < fetch < sync
    assert "SOURCE_PORT=5432" in updater
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA %I TO cartelinho_reader" in updater
    assert "REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER" in updater
    assert "Source ACL verification failed: every user relation must be SELECT-only" in updater
    assert "cartelinho_reader inherits another role" in updater
    assert "cartelinho_reader owns source objects" in updater


def test_frontend_only_updater_isolated_from_database_services_and_release_switch():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    start = updater.index('if [[ "${LAMBDA_FRONTEND_ONLY:-0}" == 1 ]]; then')
    end = updater.index('\nfi\n\n[[ -x "$VENV/bin/python" ]]', start)
    frontend_only = updater[start:end]

    assert updater.index('git -C "$ROOT" fetch', start) < updater.index('for unit in "$WEB_SERVICE"', end)
    assert 'git -C "$ROOT" show "$COMMIT:lambda-experimental/frontend/index.html"' in frontend_only
    assert 'grep -Fq \'selectedAway\'' in frontend_only
    assert 'grid.append(homeSide,center,awaySide)' in frontend_only
    assert 'xG: American Soccer Analysis, CC BY-SA 4.0' not in frontend_only
    assert 'grep -Fq "American Soccer Analysis" "$TMP_HTML"' in frontend_only
    assert 'grep -Fq "xG ASA" "$TMP_HTML"' in frontend_only
    assert 'id="countryLambda"' in frontend_only
    assert 'class="usa-country"' in frontend_only
    assert 'class="country-lambda" id="countryLambda"' in frontend_only
    assert 'position:absolute;left:50%;transform:translateX(-50%)' in frontend_only
    assert 'class="country-mls"' in frontend_only
    assert '<img class="mls-logo"' in frontend_only
    assert "MLS TOTAL" in frontend_only
    assert "MLS EST" in frontend_only
    assert "MLS VEST" in frontend_only
    assert ".mls-logo{width:36px;height:36px;object-fit:contain" in frontend_only
    assert "border-radius:0;clip-path:none" in frontend_only
    assert 'id="leagueHistoricalGoals"' in frontend_only
    assert 'id="leagueLambda"' in frontend_only
    assert 'chown --reference="$LIVE_HTML"' in frontend_only
    assert 'chmod --reference="$LIVE_HTML"' in frontend_only
    assert 'mv -f "$TMP_HTML" "$LIVE_HTML"' in frontend_only
    assert "verify_standings all 30" in frontend_only
    assert "verify_standings east 15" in frontend_only
    assert "verify_standings west 15" in frontend_only
    assert "Lambda standings are not sorted from highest to lowest" in frontend_only
    assert "Not every MLS team has a calculated Lambda" in frontend_only
    assert "No database, service, timer, sync, calibration, or release changes were performed." in frontend_only
    assert 'curl --silent --show-error --fail --max-time 20 http://127.0.0.1:8502/' in frontend_only
    for forbidden in ("systemctl", "psql", "pg_isready", "runuser", "systemd-run", "lambda-sync", "lambda-web"):
        assert forbidden not in frontend_only
    assert frontend_only.index('git -C "$ROOT" fetch') < frontend_only.index('mv -f "$TMP_HTML" "$LIVE_HTML"')
    assert frontend_only.index('mv -f "$TMP_HTML" "$LIVE_HTML"') < frontend_only.index('curl --silent')


def test_shadow_migration_and_daily_learning_hook_are_installed_with_lambda_release():
    updater = (DEPLOY / "update-existing-install.sh").read_text()
    migration = (DEPLOY / "sql" / "007-mls-shadow-predictions.sql").read_text()
    learning_job = (PROJECT / "backend" / "leagues" / "mls" / "learning_job.py").read_text()
    assert "007-mls-shadow-predictions.sql" in updater
    assert "CREATE TABLE IF NOT EXISTS usa_mls.shadow_predictions" in migration
    assert "OWNER TO lambda_sync" in migration
    assert "GRANT SELECT ON TABLE usa_mls.shadow_predictions TO lambda_web" in migration
    assert "GRANT SELECT, INSERT, UPDATE ON TABLE usa_mls.shadow_predictions TO lambda_sync" in migration
    assert "run_shadow_cycle()" in learning_job
    assert "shadow" in learning_job
    assert "active_formula_changed" in learning_job
