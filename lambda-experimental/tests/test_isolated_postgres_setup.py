from pathlib import Path
import subprocess

PROJECT = Path(__file__).resolve().parents[1]
DEPLOY = PROJECT / "deploy"


def test_isolated_postgres_setup_and_backup_scripts_have_valid_bash_syntax():
    for path in (
        DEPLOY / "setup-isolated-postgres.sh",
        DEPLOY / "backup-lambda-db.sh",
    ):
        result = subprocess.run(
            ["bash", "-n", str(path)], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stderr


def test_isolated_postgres_setup_never_reconfigures_main_cluster():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    assert "PG_VERSION=14" in script
    assert "PG_CLUSTER=lambda" in script
    assert '"shared_buffers": "64MB"' in script
    assert '"max_connections": "20"' in script
    assert "listen_addresses" in script and "127.0.0.1" in script
    assert '"port": "5433"' in script
    assert "-C max_connections" in script and "grep -qx '20'" in script
    assert "-C port" in script and "grep -qx '5433'" in script
    assert "pg_conftool 14 main" not in script
    assert "pg_ctlcluster 14 main" not in script
    assert "systemctl restart postgresql@14-main" not in script
    assert "MAIN_BEFORE" in script


def test_elefant_change_is_one_column_level_select_grant_block_only():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    block = script.split("runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p \"$SOURCE_PORT\" -d elefant <<'SQL'", 1)[1].split("\nSQL", 1)[0]
    assert block.count("GRANT SELECT") == 4
    assert "INSERT INTO public." not in block
    assert "UPDATE public." not in block
    assert "DELETE FROM public." not in block
    assert "cartelinho_reader" in block
    assert "public.match_stats" in block
    assert "public.venues" in block
    assert "venue_id" in block


def test_isolated_postgres_setup_creates_separate_roles_and_database():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    assert "lambda_sync" in script and "lambda_web" in script
    assert "GRANT CONNECT, CREATE ON DATABASE lambda TO lambda_sync" in script
    assert "GRANT CONNECT ON DATABASE lambda TO lambda_web" in script
    assert "default_transaction_read_only = on" in script
    assert "default_transaction_read_only = off" in script
    assert "lambda_app" not in script


def test_daily_sync_and_backup_units_are_separate_and_backup_is_enabled():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    sync_unit = (DEPLOY / "systemd" / "lambda-sync.service").read_text()
    sync_timer = (DEPLOY / "systemd" / "lambda-sync.timer").read_text()
    backup_unit = (DEPLOY / "systemd" / "lambda-db-backup.service").read_text()
    backup_timer = (DEPLOY / "systemd" / "lambda-db-backup.timer").read_text()
    backup_script = (DEPLOY / "backup-lambda-db.sh").read_text()
    assert "systemctl enable --now lambda-db-backup.timer" in script
    assert "lambda-sync.timer" in script and "installed but intentionally disabled" in script
    assert "User=lambda-sync" in sync_unit
    assert "Group=lambda-web" in sync_unit
    assert "03:00:00" in sync_timer
    assert "User=postgres" in backup_unit
    assert "05:30:00" in backup_timer
    assert "pg_dump" in backup_script and "pg_restore --list" in backup_script
    assert "-mtime +14" in backup_script
