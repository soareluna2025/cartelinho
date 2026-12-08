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
