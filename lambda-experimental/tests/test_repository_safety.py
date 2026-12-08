"""Repository guardrails for prohibited sources, source DB writes, and committed secrets."""
from __future__ import annotations

import re
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCANNED_SUFFIXES = {
    ".py", ".sql", ".sh", ".yml", ".yaml", ".toml", ".ini", ".cfg",
    ".js", ".html", ".json",
}
SKIP_PARTS = {".git", ".venv", "node_modules", "__pycache__", "artifacts"}

# Split tokens so the guard does not match its own source.
PROHIBITED_SOURCE = "mls" + "soccer" + ".com"
DIRECT_API_HOSTS = ("v3.football." + "api-sports.io", "api-" + "football.com")
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)postgres(?:ql)?://[^\s:/]+:[^\s@/]+@"),
)


def repository_text_files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SCANNED_SUFFIXES:
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        try:
            yield path, path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue


def test_repository_contains_no_prohibited_official_mls_source_or_direct_api_host():
    violations = []
    for path, content in repository_text_files():
        lowered = content.lower()
        if PROHIBITED_SOURCE in lowered:
            violations.append(f"{path.relative_to(ROOT)}: prohibited MLS source")
        if any(host in lowered for host in DIRECT_API_HOSTS):
            violations.append(f"{path.relative_to(ROOT)}: direct API-Football endpoint")
    assert not violations, "\\n".join(violations)


def test_fixed_source_reader_is_read_only_and_uses_only_the_reader_identity():
    source = ROOT / "lambda-experimental" / "backend" / "core" / "read_only_db.py"
    content = source.read_text(encoding="utf-8")
    assert 'dbname="elefant"' in content
    assert 'user="cartelinho_reader"' in content
    assert 'options="-c default_transaction_read_only=on"' in content
    assert "connect_read_only" in content
    assert "lambda_app" not in content


def test_shared_database_helper_rejects_non_select_statements():
    source = ROOT / "lambda-experimental" / "backend" / "platform" / "db" / "read_only.py"
    content = source.read_text(encoding="utf-8")
    assert 'statement.startswith("select ")' in content
    assert 'statement.startswith("with ")' in content
    assert "Custom database DSNs are prohibited" in content
    for forbidden in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "ALTER", "DROP", "GRANT", "REVOKE"):
        assert forbidden not in content.upper()


def test_repository_has_no_common_committed_secret_formats():
    violations = []
    for path, content in repository_text_files():
        # The CI PostgreSQL service uses a documented disposable test password.
        test_dsn = "postgresql://" + "lambda_test:lambda_test_ci_password@"
        content = content.replace(test_dsn, "postgresql://lambda_test@")
        for pattern in SECRET_PATTERNS:
            if pattern.search(content):
                violations.append(str(path.relative_to(ROOT)))
                break
    assert not violations, "Possible committed secrets: " + ", ".join(violations)
