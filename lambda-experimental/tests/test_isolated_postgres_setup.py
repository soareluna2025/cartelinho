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
    assert "validate_setting max_connections 20" in script
    assert "validate_setting shared_buffers 8192" in script
    assert "64 MB / 8 KB = 8192" in script
    assert "validate_setting port 5433" in script
    assert "validate_setting listen_addresses 127.0.0.1" in script
    assert "pg_conftool 14 main" not in script
    assert "pg_ctlcluster 14 main" not in script
    assert "systemctl restart postgresql@14-main" not in script
    assert "MAIN_BEFORE" in script


def test_elefant_reader_acl_blocks_persistent_writes_without_changing_public_privileges():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    block = script.split("runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -p \"$SOURCE_PORT\" -d elefant <<'SQL'", 1)[1].split("\nSQL", 1)[0]
    assert "GRANT CONNECT ON DATABASE elefant TO cartelinho_reader" in block
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA %I TO cartelinho_reader" in block
    assert "GRANT SELECT ON ALL SEQUENCES IN SCHEMA %I TO cartelinho_reader" in block
    assert "REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER" in block
    assert "REVOKE USAGE, UPDATE ON ALL SEQUENCES" in block
    assert "REVOKE INSERT (%1$s), UPDATE (%1$s), REFERENCES (%1$s)" in block
    assert "REVOKE CREATE, TEMPORARY ON DATABASE elefant FROM cartelinho_reader" in block
    assert "REVOKE CREATE ON SCHEMA %I FROM cartelinho_reader" in block
    assert "cartelinho_reader" in block
    assert "PUBLIC" not in block
    assert "INSERT INTO public." not in block
    assert "UPDATE public." not in block
    assert "DELETE FROM public." not in block
    assert "ALTER DATABASE elefant" not in block
    assert "DROP DATABASE elefant" not in block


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
    assert "systemctl disable --now lambda-db-backup.timer" in script
    assert "systemctl start lambda-db-backup.service" not in script
    assert "lambda-sync.timer" in script and "installed but intentionally disabled" in script
    assert "User=lambda-sync" in sync_unit
    assert "Group=lambda-web" in sync_unit
    assert "06:30:00 UTC" in sync_timer
    assert "User=root" in backup_unit
    assert "OnSuccess=lambda-mls-calibration.service" in backup_unit
    assert "OnCalendar=*-*-* 00:00:00" in backup_timer
    assert "systemctl disable --now lambda-db-backup.timer" in script
    assert "pg_dump" in backup_script and "pg_restore --list" in backup_script
    assert "-mtime +14" in backup_script


def test_postgresql_auto_conf_cannot_override_managed_lambda_settings(tmp_path):
    import re

    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    python_block = script.split('python3 - "$CONFIG" "$AUTO_CONFIG" <<\'PYCONFIG\'\n', 1)[1].split("\nPYCONFIG", 1)[0]
    config = tmp_path / "postgresql.conf"
    auto = tmp_path / "postgresql.auto.conf"
    config.write_text(
        "shared_buffers = 256MB\nport = 5432\n# max_connections = 99\ninclude_dir = 'conf.d'\n",
        encoding="utf-8",
    )
    auto.write_text(
        "shared_buffers = '512MB'\nmax_connections = 100\nlog_min_duration_statement = 500\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        ["python3", "-c", python_block, str(config), str(auto)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    config_text = config.read_text(encoding="utf-8")
    auto_text = auto.read_text(encoding="utf-8")
    assert re.search(r"^shared_buffers = 64MB$", config_text, re.MULTILINE)
    assert re.search(r"^port = 5433$", config_text, re.MULTILINE)
    assert re.search(r"^max_connections = 20$", config_text, re.MULTILINE)
    assert "shared_buffers" not in auto_text
    assert "max_connections" not in auto_text
    assert "log_min_duration_statement = 500" in auto_text


def test_postgresql_auto_conf_is_backed_up_and_restored_on_setup_failure():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    assert 'AUTO_CONFIG=/var/lib/postgresql/14/lambda/postgresql.auto.conf' in script
    assert 'cp -a "$AUTO_CONFIG" "$BACKUP_DIR/postgresql.auto.conf"' in script
    assert 'cp -a "$BACKUP_DIR/postgresql.auto.conf" "$AUTO_CONFIG"' in script
    # postgres -C reports shared_buffers as 8 KB blocks: 64 MB / 8 KB = 8192.
    assert "validate_setting shared_buffers 8192" in script


def test_shared_buffers_postgres_config_output_uses_8kb_block_units():
    script = (DEPLOY / "setup-isolated-postgres.sh").read_text()
    assert "validate_setting shared_buffers 8192" in script
    assert "64 MB / 8 KB = 8192" in script
