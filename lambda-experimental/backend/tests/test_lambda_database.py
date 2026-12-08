from unittest.mock import MagicMock

import pytest

from backend.platform.db import lambda_database


def _passfile(tmp_path, monkeypatch, filename, env_name):
    path = tmp_path / "secrets" / filename
    path.parent.mkdir(exist_ok=True)
    path.write_text("not-a-real-secret\n")
    path.chmod(0o600)
    monkeypatch.setattr(lambda_database, "LAMBDA_ROOT", tmp_path)
    monkeypatch.setenv(env_name, str(path))
    return path


@pytest.mark.parametrize(
    ("connector", "expected_role", "expected_mode", "application_name", "filename", "env_name"),
    [
        (lambda_database.connect_lambda_read_only, "lambda_web", "on",
         "lambda-mls-web", "lambda-web.pgpass", "LAMBDA_WEB_PGPASSFILE"),
        (lambda_database.connect_lambda_writer, "lambda_sync", "off",
         "lambda-daily-sync", "lambda-sync.pgpass", "LAMBDA_SYNC_PGPASSFILE"),
    ],
)
def test_lambda_connections_use_separate_roles_and_private_database(
    tmp_path, monkeypatch, connector, expected_role, expected_mode,
    application_name, filename, env_name
):
    passfile = _passfile(tmp_path, monkeypatch, filename, env_name)
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (expected_mode,)
    connect = MagicMock(return_value=connection)
    monkeypatch.setattr(lambda_database.psycopg2, "connect", connect)

    assert connector() is connection
    kwargs = connect.call_args.kwargs
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 5433
    assert kwargs["dbname"] == "lambda"
    assert kwargs["user"] == expected_role
    assert kwargs["passfile"] == str(passfile.resolve())
    assert kwargs["application_name"] == application_name
    assert f"default_transaction_read_only={expected_mode}" in kwargs["options"]
    connection.rollback.assert_called_once()


@pytest.mark.parametrize(
    ("filename", "env_name"),
    [("lambda-web.pgpass", "LAMBDA_WEB_PGPASSFILE"),
     ("lambda-sync.pgpass", "LAMBDA_SYNC_PGPASSFILE")],
)
def test_lambda_passfile_must_be_inside_project(tmp_path, monkeypatch, filename, env_name):
    root = tmp_path / "lambda"
    root.mkdir()
    outside = tmp_path / "outside.pgpass"
    outside.write_text("not-a-real-secret\n")
    outside.chmod(0o600)
    monkeypatch.setattr(lambda_database, "LAMBDA_ROOT", root)
    monkeypatch.setenv(env_name, str(outside))
    with pytest.raises(RuntimeError, match="inside Lambda"):
        lambda_database._passfile(env_name, filename)


@pytest.mark.parametrize(
    ("filename", "env_name"),
    [("lambda-web.pgpass", "LAMBDA_WEB_PGPASSFILE"),
     ("lambda-sync.pgpass", "LAMBDA_SYNC_PGPASSFILE")],
)
def test_lambda_passfile_requires_mode_0600(tmp_path, monkeypatch, filename, env_name):
    path = _passfile(tmp_path, monkeypatch, filename, env_name)
    path.chmod(0o644)
    with pytest.raises(RuntimeError, match="mode 0600"):
        lambda_database._passfile(env_name, filename)
