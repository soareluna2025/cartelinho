"""Read-only preflight for the isolated Lambda PostgreSQL database."""
from __future__ import annotations

import json
from typing import Any, Callable

from backend.platform.db.lambda_database import connect_lambda_read_only


def run_lambda_preflight(connection_factory: Callable[[], Any] = connect_lambda_read_only) -> dict[str, Any]:
    connection = connection_factory()
    report: dict[str, Any] = {"database": "lambda", "role": "lambda_web"}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            report["transaction_read_only"] = cursor.fetchone()[0] == "on"

            cursor.execute("""
                SELECT
                    (SELECT count(*) FROM usa_mls.matches WHERE league_id = 253 AND status_short = 'FT'),
                    (SELECT count(*) FROM usa_mls.schedule WHERE league_id = 253),
                    (SELECT count(*) FROM usa_mls.standings WHERE league_id = 253),
                    (SELECT count(*) FROM usa_mls.teams),
                    (SELECT count(*) FROM usa_mls.match_xg),
                    (SELECT count(*) FROM usa_mls.lambda_snapshots)
            """)
            (report["finished_matches"], report["scheduled_matches"],
             report["standing_rows"], report["teams"], report["xg_rows"],
             report["lambda_snapshots"]) = map(int, cursor.fetchone())

            cursor.execute("""
                SELECT status, details->>'source_match_count',
                       details->>'lambda_match_count'
                FROM common.sync_journal
                ORDER BY sync_id DESC
                LIMIT 1
            """)
            journal = cursor.fetchone()
            if journal:
                report["latest_sync"] = {
                    "status": journal[0],
                    "source_matches": int(journal[1]) if journal[1] is not None else None,
                    "lambda_matches": int(journal[2]) if journal[2] is not None else None,
                }
            else:
                report["latest_sync"] = None

            cursor.execute("""
                SELECT
                    has_table_privilege(current_user, 'usa_mls.matches', 'SELECT'),
                    has_table_privilege(current_user, 'usa_mls.matches', 'INSERT'),
                    has_table_privilege(current_user, 'usa_mls.matches', 'UPDATE'),
                    has_table_privilege(current_user, 'usa_mls.matches', 'DELETE')
            """)
            select_ok, insert_ok, update_ok, delete_ok = cursor.fetchone()
            report["web_permissions"] = {
                "select": bool(select_ok), "insert": bool(insert_ok),
                "update": bool(update_ok), "delete": bool(delete_ok),
            }
            cursor.execute("""
                SELECT has_schema_privilege(current_user, 'common', 'USAGE'),
                       has_schema_privilege(current_user, 'usa_mls', 'USAGE'),
                       has_schema_privilege(current_user, 'public', 'CREATE'),
                       has_function_privilege(current_user,
                           'usa_mls.guard_lambda_snapshot_immutability()', 'EXECUTE')
            """)
            common_usage, mls_usage, public_create, function_execute = cursor.fetchone()
            report["schema_permissions"] = {
                "common_usage": bool(common_usage),
                "usa_mls_usage": bool(mls_usage),
                "public_create": bool(public_create),
                "function_execute": bool(function_execute),
            }

        latest = report["latest_sync"]
        count_matches = (
            latest is not None
            and latest["status"] in {"completed", "partial"}
            and latest["source_matches"] == report["finished_matches"]
            and latest["lambda_matches"] == report["finished_matches"]
        )
        report["ready"] = bool(
            report["transaction_read_only"]
            and report["finished_matches"] > 0
            and report["scheduled_matches"] > 0
            and report["standing_rows"] > 0
            and report["teams"] > 0
            and count_matches
            and report["web_permissions"]["select"]
            and not any(report["web_permissions"][key] for key in ("insert", "update", "delete"))
            and report["schema_permissions"]["common_usage"]
            and report["schema_permissions"]["usa_mls_usage"]
            and not report["schema_permissions"]["public_create"]
            and not report["schema_permissions"]["function_execute"]
        )
        return report
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()


def main() -> int:
    report = run_lambda_preflight()
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
