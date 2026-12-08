from pathlib import Path


def test_isolated_postgres_setup_keeps_cluster_only_after_bootstrap_succeeds():
    script = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "setup-isolated-postgres.sh"
    ).read_text(encoding="utf-8")

    keep_markers = [
        index
        for index, line in enumerate(script.splitlines(), start=1)
        if line.strip() == "KEEP_CLUSTER=1"
    ]
    lines = script.splitlines()

    assert len(keep_markers) == 1
    keep_line = keep_markers[0]
    assert keep_line > next(
        index
        for index, line in enumerate(lines, start=1)
        if line.strip() == "systemctl daemon-reload"
    )
    assert keep_line > max(
        index
        for index, line in enumerate(lines, start=1)
        if 'cluster_state 14 main' in line
    )
    assert keep_line < next(
        index
        for index, line in enumerate(lines, start=1)
        if line.startswith("printf 'Isolated Lambda PostgreSQL database bootstrap finished.")
    )


def test_isolated_postgres_setup_exit_trap_restores_failed_cluster_configuration():
    script = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "setup-isolated-postgres.sh"
    ).read_text(encoding="utf-8")

    assert 'if [[ "$rc" -ne 0 && "$CONFIG_CHANGED" -eq 1 && "$KEEP_CLUSTER" -eq 0 ]]' in script
    assert 'pg_ctlcluster "$PG_VERSION" "$PG_CLUSTER" stop || true' in script
    assert 'cp -a "$BACKUP_DIR/postgresql.conf" "$CONFIG"' in script



def test_isolated_postgres_setup_restores_systemd_units_and_timer_on_failure():
    script = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "setup-isolated-postgres.sh"
    ).read_text(encoding="utf-8")

    assert 'SYSTEMD_CHANGED=1' in script
    assert 'BACKUP_TIMER_WAS_ACTIVE=1' in script
    assert 'BACKUP_TIMER_WAS_ENABLED=1' in script
    assert 'cp -a "$BACKUP_DIR/$unit" "/etc/systemd/system/$unit"' in script
    assert 'rm -f "/etc/systemd/system/$unit"' in script
    assert 'systemctl daemon-reload >/dev/null 2>&1 || true' in script
    assert 'systemctl start lambda-db-backup.timer' in script
    assert 'systemctl stop lambda-db-backup.timer' in script



def test_systemd_rollback_does_not_undo_intentional_partial_bootstrap():
    script = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "setup-isolated-postgres.sh"
    ).read_text(encoding="utf-8")

    assert 'if [[ "$rc" -ne 0 && "$SYSTEMD_CHANGED" -eq 1 && "$KEEP_CLUSTER" -eq 0' in script



def test_isolated_postgres_setup_has_valid_bash_syntax():
    import subprocess

    script = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "setup-isolated-postgres.sh"
    )
    result = subprocess.run(
        ["bash", "-n", str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr



def test_update_and_manual_rollback_scripts_have_valid_bash_syntax():
    import subprocess

    deploy = Path(__file__).resolve().parents[2] / "deploy"
    for name in ("update-existing-install.sh", "rollback-existing-install.sh"):
        result = subprocess.run(
            ["bash", "-n", str(deploy / name)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"{name}: {result.stderr}"


def test_updater_creates_recovery_snapshot_before_switching_release():
    updater = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "update-existing-install.sh"
    ).read_text(encoding="utf-8")

    assert 'BACKUP_DIR=$(mktemp -d "$UPDATE_BACKUPS/$COMMIT.XXXXXX")' in updater
    assert 'ln -sfn "$BACKUP_DIR" "$UPDATE_BACKUPS/latest"' in updater
    assert 'SWITCH_STARTED=1' in updater
    assert updater.index('ln -sfn "$BACKUP_DIR" "$UPDATE_BACKUPS/latest"') < updater.index(
        "SWITCH_STARTED=1"
    )
    assert 'if [[ "$rc" -ne 0 && "$SWITCH_STARTED" -eq 1 ]]' in updater
    assert "rollback_now ||" in updater


def test_manual_rollback_validates_backup_and_restores_release_pointer():
    rollback = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "rollback-existing-install.sh"
    ).read_text(encoding="utf-8")

    assert '[[ -L "$BACKUP_DIR" ]]' in rollback
    assert '[[ -f "$BACKUP_DIR/web-was-active" ]]' in rollback
    assert 'case "$target" in "$ROOT"/releases/*)' in rollback
    assert 'ln -sfn "$target" "$CURRENT_LINK"' in rollback
    assert 'systemctl daemon-reload' in rollback
