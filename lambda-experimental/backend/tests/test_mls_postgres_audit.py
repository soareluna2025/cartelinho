"""Offline tests for the MLS PostgreSQL audit; no database or network required."""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest


MODULE_PATH = pathlib.Path(__file__).parents[1] / "platform" / "audit" / "mls_postgres.py"
fake_psycopg2 = types.ModuleType("psycopg2")
fake_psycopg2.extensions = types.SimpleNamespace(connection=object)
sys.modules.setdefault("psycopg2", fake_psycopg2)

spec = importlib.util.spec_from_file_location("mls_postgres_audit", MODULE_PATH)
audit = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = audit
spec.loader.exec_module(audit)


class FakeCursor:
    def __init__(self, scenarios):
        self.scenarios = iter(scenarios)
        self.description = None
        self.current_rows = []
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=None):
        self.executed.append((query, params))
        normalized = " ".join(query.split())
        if normalized.startswith("SET TRANSACTION READ ONLY"):
            return
        if normalized.startswith("SHOW transaction_read_only"):
            self.current_rows = [("on",)]
            self.description = [("transaction_read_only",)]
            return
        columns, rows = next(self.scenarios)
        self.description = [(column,) for column in columns]
        self.current_rows = rows

    def fetchone(self):
        return self.current_rows[0]

    def fetchall(self):
        return self.current_rows


class FakeConnection:
    def __init__(self, scenarios):
        self.closed = 0
        self.cursor_instance = FakeCursor(scenarios)
        self.rollback_called = False

    def cursor(self):
        return self.cursor_instance

    def rollback(self):
        self.rollback_called = True


def scenario(columns, *rows):
    return (columns, list(rows))


class MLSAuditOfflineTests(unittest.TestCase):
    def test_default_audit_scope_covers_all_confirmed_mls_history(self):
        config = audit.MLSAuditConfig(league_id=253)
        self.assertEqual(config.first_season, 2018)
        self.assertEqual(config.last_season, 2026)

    def test_complete_inventory_returns_score_and_no_issues(self):
        connection = FakeConnection([
            scenario(
                ("season", "rows", "unique_fixtures", "duplicate_id_rows",
                 "identity_complete", "score_complete"),
                (2025, 2, 2, 0, 2, 2),
            ),
            scenario(
                ("season", "rows", "unique_fixtures", "duplicate_id_rows",
                 "identity_complete", "score_complete"),
                (2025, 2, 2, 0, 2, 2),
            ),
            scenario(
                ("season", "matches", "two_team_stats", "no_stats",
                 "incomplete_team_stats", "xg_both_teams", "xg_one_team", "xg_missing"),
                (2025, 2, 2, 0, 0, 2, 0, 0),
            ),
            scenario(
                ("id_matched", "identity_field_mismatches", "score_mismatches",
                 "status_mismatches", "history_only", "fixtures_only"),
                (2, 0, 0, 0, 0, 0),
            ),
            scenario(("source", "duplicate_identity_groups")),
        ])

        report = audit.run_mls_postgres_audit(connection, audit.MLSAuditConfig(league_id=9001))

        self.assertEqual(report["engine_id"], "mls-usa")
        self.assertEqual(report["quality_score"], 100)
        self.assertEqual(report["issues"], [])
        self.assertTrue(report["database_access"]["verified_transaction_read_only"])
        self.assertTrue(connection.rollback_called)
        self.assertTrue(all(
            params is None or 9001 not in params or params[0] == 9001
            for _, params in connection.cursor_instance.executed
        ))
        self.assertTrue(all(
            query.lstrip().upper().startswith(("SET TRANSACTION", "SHOW", "SELECT", "WITH"))
            for query, _ in connection.cursor_instance.executed
        ))

    def test_missing_stats_and_xg_are_reported_without_fabricating_values(self):
        connection = FakeConnection([
            scenario(
                ("season", "rows", "unique_fixtures", "duplicate_id_rows",
                 "identity_complete", "score_complete"),
                (2026, 2, 2, 0, 2, 2),
            ),
            scenario(
                ("season", "rows", "unique_fixtures", "duplicate_id_rows",
                 "identity_complete", "score_complete"),
                (2026, 2, 2, 0, 2, 2),
            ),
            scenario(
                ("season", "matches", "two_team_stats", "no_stats",
                 "incomplete_team_stats", "xg_both_teams", "xg_one_team", "xg_missing"),
                (2026, 2, 0, 1, 1, 0, 0, 2),
            ),
            scenario(
                ("id_matched", "identity_field_mismatches", "score_mismatches",
                 "status_mismatches", "history_only", "fixtures_only"),
                (2, 0, 0, 0, 0, 0),
            ),
            scenario(("source", "duplicate_identity_groups")),
        ])

        report = audit.run_mls_postgres_audit(connection, audit.MLSAuditConfig(league_id=9001))
        codes = {issue["code"] for issue in report["issues"]}

        self.assertIn("MATCH_STATS_MISSING", codes)
        self.assertIn("MATCH_STATS_INCOMPLETE", codes)
        self.assertIn("XG_INCOMPLETE", codes)
        self.assertEqual(report["coverage"]["xg_both_teams_pct"], 0.0)
        self.assertTrue(connection.rollback_called)

    def test_read_only_transaction_is_rolled_back_when_audit_fails(self):
        class FailingCursor(FakeCursor):
            def execute(self, query, params=None):
                if "SHOW transaction_read_only" in query:
                    self.current_rows = [("off",)]
                    self.description = [("transaction_read_only",)]
                    return
                super().execute(query, params)

        connection = FakeConnection([])
        connection.cursor_instance = FailingCursor([])
        with self.assertRaises(RuntimeError):
            audit.run_mls_postgres_audit(connection, audit.MLSAuditConfig(league_id=9001))
        self.assertTrue(connection.rollback_called)


if __name__ == "__main__":
    unittest.main()
