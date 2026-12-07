from unittest.mock import MagicMock

import pytest

from backend.core import read_only_db


def test_reader_uses_lambda_local_passfile_and_fixed_read_only_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(read_only_db, "LAMBDA_ROOT", tmp_path)
    release = tmp_path / "releases" / "mls-test"
    release.mkdir(parents=True)
    passfile = release / ".pgpass"
    passfile.write_text("not-a-real-secret\n")
    passfile.chmod(0o600)
    monkeypatch.setenv("LAMBDA_SOURCE_PGPASSFILE", str(passfile))

    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = ("on",)
    connect = MagicMock(return_value=connection)
    monkeypatch.setattr(read_only_db.psycopg2, "connect", connect)

    assert read_only_db.connect_read_only() is connection
    kwargs = connect.call_args.kwargs
    assert kwargs["user"] == "cartelinho_reader"
    assert kwargs["dbname"] == "elefant"
    assert kwargs["passfile"] == str(passfile.resolve())
    assert kwargs["options"] == "-c default_transaction_read_only=on"
    cursor.execute.assert_called_once_with("SHOW transaction_read_only")
    connection.rollback.assert_called_once()


def test_reader_rejects_passfile_outside_lambda(tmp_path, monkeypatch):
    monkeypatch.setattr(read_only_db, "LAMBDA_ROOT", tmp_path / "lambda")
    (tmp_path / "lambda").mkdir()
    outside = tmp_path / "outside.pgpass"
    outside.write_text("not-a-real-secret\n")
    outside.chmod(0o600)
    monkeypatch.setenv("LAMBDA_SOURCE_PGPASSFILE", str(outside))
    with pytest.raises(RuntimeError, match="inside Lambda"):
        read_only_db._passfile()


def test_reader_rejects_unsafe_passfile_permissions(tmp_path, monkeypatch):
    monkeypatch.setattr(read_only_db, "LAMBDA_ROOT", tmp_path)
    passfile = tmp_path / "secrets" / "source.pgpass"
    passfile.parent.mkdir()
    passfile.write_text("not-a-real-secret\n")
    passfile.chmod(0o644)
    monkeypatch.delenv("LAMBDA_SOURCE_PGPASSFILE", raising=False)
    with pytest.raises(RuntimeError, match="mode 0600"):
        read_only_db._passfile()
