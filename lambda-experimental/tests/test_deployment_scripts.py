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
    assert "BRANCH=feat/lambda-stage2-isolated-db" in updater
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
    assert "ReadWritePaths=$PERSISTENT_DATA" in updater
    assert "ln -sfn \"$RELEASE\" \"$CURRENT_LINK\"" in updater
    assert "systemctl enable --now \"$SYNC_TIMER\"" in updater
    assert "CALIBRATION_SERVICE=lambda-mls-calibration.service" in updater
    assert "CALIBRATION_TIMER=lambda-mls-calibration.timer" in updater
    assert "systemctl enable --now \"$CALIBRATION_TIMER\"" in updater
    assert "calibration-service.absent" in updater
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
    assert "OnCalendar=Mon *-*-* 05:15:00" in timer
    assert "run_database_benchmarks()" in job
    assert "run_database_feature_benchmarks()" in job
    assert '"active_formula_changed": False' in job
    assert '"automatic_promotion": False' in job
