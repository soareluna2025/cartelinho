from pathlib import Path
import subprocess


PROJECT = Path(__file__).resolve().parents[1]
DEPLOY = PROJECT / "deploy"


def test_install_and_rollback_scripts_have_valid_bash_syntax():
    for name in ("install-lambda.sh", "rollback-lambda.sh"):
        result = subprocess.run(
            ["bash", "-n", str(DEPLOY / name)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr


def test_installer_is_scoped_and_contains_no_firewall_or_alohascan_actions():
    installer = (DEPLOY / "install-lambda.sh").read_text().lower()
    for forbidden in (
        "/root/scannerv2", "scannerv2", "pm2", "nginx",
        "iptables", "ip6tables", "ufw", "firewall-cmd",
    ):
        assert forbidden not in installer
    assert ' archive "$commit" lambda-experimental' in installer
    assert "-m backend.leagues.mls.preflight" in installer
    assert "lambda-web" in installer
    assert "lambda-mls-api.service" in installer
    assert "curl --silent --show-error --fail http://127.0.0.1:8502/health" in installer
    assert "lambda-mls-learning.timer" in installer


def test_systemd_units_use_non_root_user_limits_and_port_8502():
    web = (DEPLOY / "systemd" / "lambda-mls-web.service").read_text()
    learning = (DEPLOY / "systemd" / "lambda-mls-learning.service").read_text()
    timer = (DEPLOY / "systemd" / "lambda-mls-learning.timer").read_text()
    for unit in (web, learning):
        assert "User=lambda-web" in unit
        assert "Group=lambda-web" in unit
        assert "CPUQuota=50%" in unit
        assert "MemoryMax=384M" in unit
        assert "NoNewPrivileges=true" in unit
        assert "ProtectSystem=strict" in unit
        assert "ReadWritePaths=@RELEASE@/data" in unit
        assert "LAMBDA_PGPASSFILE=@RELEASE@/.pgpass" in unit
    assert "--port 8502" in web
    assert "OnCalendar=*-*-* 04:15:00" in timer
    assert "Persistent=true" in timer


def test_rollback_restores_old_service_and_does_not_remove_release():
    rollback = (DEPLOY / "rollback-lambda.sh").read_text()
    assert "lambda-mls-api.service" in rollback
    assert "systemctl start" in rollback
    assert 'rm -rf "$RELEASE"' not in rollback
    assert "lambda-mls-learning.timer" in rollback
    assert "LEARNING_BACKUP" in rollback
    assert "PREV_TIMER_ENABLED" in rollback
    assert "install -o root -g root -m 0644" in rollback
    installer = (DEPLOY / "install-lambda.sh").read_text()
    assert "lambda-mls-previous-units-" in installer
    assert 'systemctl disable --now "$LEARNING_TIMER"' in installer
    assert "PREV_SERVICE_ACTIVE" in installer
