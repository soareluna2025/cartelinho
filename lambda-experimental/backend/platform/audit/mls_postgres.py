"""Read-only PostgreSQL audit for the MLS engine.

This module deliberately uses only the approved columns on fixtures,
fixtures_history and match_stats. It performs SELECT statements only.
The caller must supply a connection made with cartelinho_reader.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import psycopg2


@dataclass(frozen=True)
class MLSAuditConfig:
    # The PostgreSQL league_id is an internal DB key and must be discovered,
    # never assumed to equal an external provider's league identifier.
    league_id: int
    # Inventory all confirmed historical MLS seasons; recent seasons remain
    # separately visible in the report and are prioritized during modelling.
    first_season: int = 2018
    last_season: int = 2026


def _dict_rows(cursor) -> list[dict[str, Any]]:
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _percent(numerator: int | float, denominator: int | float) -> float | None:
    if not denominator:
        return None
    return round(100.0 * numerator / denominator, 2)


def _safe_int(value: Any) -> int:
    return int(value or 0)


def run_mls_postgres_audit(
    connection: psycopg2.extensions.connection,
    config: MLSAuditConfig,
) -> dict[str, Any]:
    """Run the audit and always close its read-only transaction with ROLLBACK."""
    if connection.closed:
        raise RuntimeError("PostgreSQL connection is closed")
    try:
        return _run_mls_postgres_audit_in_transaction(connection, config)
    finally:
        if not connection.closed:
            connection.rollback()


def _run_mls_postgres_audit_in_transaction(
    connection: psycopg2.extensions.connection,
    config: MLSAuditConfig,
) -> dict[str, Any]:
    """Run one MLS inventory and reconciliation pass in a read-only transaction.

    The function does not commit, write files, change schema, or mutate data.
    The caller owns connection lifecycle and report persistence.
    """
    if connection.closed:
        raise RuntimeError("PostgreSQL connection is closed")

    with connection.cursor() as cursor:
        # This must be the first statement in the transaction.
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("SHOW transaction_read_only")
        if cursor.fetchone()[0] != "on":
            raise RuntimeError("PostgreSQL transaction is not read-only")

        params = (config.league_id, config.first_season, config.last_season)

        cursor.execute(
            """
            SELECT season,
                   COUNT(*) AS rows,
                   COUNT(DISTINCT fixture_id) AS unique_fixtures,
                   COUNT(*) - COUNT(DISTINCT fixture_id) AS duplicate_id_rows,
                   COUNT(*) FILTER (WHERE home_team_name IS NOT NULL
                                     AND away_team_name IS NOT NULL
                                     AND match_date IS NOT NULL) AS identity_complete,
                   COUNT(*) FILTER (WHERE home_goals IS NOT NULL
                                     AND away_goals IS NOT NULL) AS score_complete
            FROM public.fixtures_history
            WHERE league_id = %s AND season BETWEEN %s AND %s
            GROUP BY season
            ORDER BY season
            """,
            params,
        )
        history_by_season = _dict_rows(cursor)

        cursor.execute(
            """
            SELECT season,
                   COUNT(*) AS rows,
                   COUNT(DISTINCT fixture_id) AS unique_fixtures,
                   COUNT(*) - COUNT(DISTINCT fixture_id) AS duplicate_id_rows,
                   COUNT(*) FILTER (WHERE home_team_name IS NOT NULL
                                     AND away_team_name IS NOT NULL
                                     AND match_date IS NOT NULL) AS identity_complete,
                   COUNT(*) FILTER (WHERE home_goals IS NOT NULL
                                     AND away_goals IS NOT NULL) AS score_complete
            FROM public.fixtures
            WHERE league_id = %s AND season BETWEEN %s AND %s
            GROUP BY season
            ORDER BY season
            """,
            params,
        )
        fixtures_by_season = _dict_rows(cursor)

        cursor.execute(
            """
            WITH mls_matches AS (
                SELECT fixture_id, season
                FROM public.fixtures_history
                WHERE league_id = %s AND season BETWEEN %s AND %s
            ),
            stats_per_match AS (
                SELECT s.fixture_id,
                       COUNT(*) AS team_rows,
                       COUNT(*) FILTER (WHERE s.expected_goals IS NOT NULL) AS xg_rows
                FROM public.match_stats s
                JOIN mls_matches m ON m.fixture_id = s.fixture_id
                GROUP BY s.fixture_id
            )
            SELECT m.season,
                   COUNT(*) AS matches,
                   COUNT(*) FILTER (WHERE COALESCE(s.team_rows, 0) = 2) AS two_team_stats,
                   COUNT(*) FILTER (WHERE COALESCE(s.team_rows, 0) = 0) AS no_stats,
                   COUNT(*) FILTER (WHERE COALESCE(s.team_rows, 0) NOT IN (0, 2)) AS incomplete_team_stats,
                   COUNT(*) FILTER (WHERE COALESCE(s.xg_rows, 0) = 2) AS xg_both_teams,
                   COUNT(*) FILTER (WHERE COALESCE(s.xg_rows, 0) = 1) AS xg_one_team,
                   COUNT(*) FILTER (WHERE COALESCE(s.xg_rows, 0) = 0) AS xg_missing
            FROM mls_matches m
            LEFT JOIN stats_per_match s ON s.fixture_id = m.fixture_id
            GROUP BY m.season
            ORDER BY m.season
            """,
            params,
        )
        stats_by_season = _dict_rows(cursor)

        cursor.execute(
            """
            SELECT COUNT(*) FILTER (WHERE f.fixture_id IS NOT NULL AND h.fixture_id IS NOT NULL) AS id_matched,
                   COUNT(*) FILTER (
                       WHERE f.fixture_id IS NOT NULL AND h.fixture_id IS NOT NULL
                         AND (f.home_team_name IS DISTINCT FROM h.home_team_name
                           OR f.away_team_name IS DISTINCT FROM h.away_team_name
                           OR f.match_date IS DISTINCT FROM h.match_date)
                   ) AS identity_field_mismatches,
                   COUNT(*) FILTER (
                       WHERE f.fixture_id IS NOT NULL AND h.fixture_id IS NOT NULL
                         AND (f.home_goals IS DISTINCT FROM h.home_goals
                           OR f.away_goals IS DISTINCT FROM h.away_goals)
                   ) AS score_mismatches,
                   COUNT(*) FILTER (
                       WHERE f.fixture_id IS NOT NULL AND h.fixture_id IS NOT NULL
                         AND f.status_short IS DISTINCT FROM h.status_short
                   ) AS status_mismatches,
                   COUNT(*) FILTER (WHERE f.fixture_id IS NULL) AS history_only,
                   COUNT(*) FILTER (WHERE h.fixture_id IS NULL) AS fixtures_only
            FROM public.fixtures_history h
            FULL OUTER JOIN public.fixtures f
              ON f.fixture_id = h.fixture_id
             AND f.league_id = h.league_id
            WHERE COALESCE(h.league_id, f.league_id) = %s
              AND COALESCE(h.season, f.season) BETWEEN %s AND %s
            """,
            params,
        )
        comparison = _dict_rows(cursor)[0]

        cursor.execute(
            """
            WITH matches AS (
                SELECT 'fixtures_history' AS source,
                       lower(trim(home_team_name)) AS home,
                       lower(trim(away_team_name)) AS away,
                       match_date::date AS match_day
                FROM public.fixtures_history
                WHERE league_id = %s AND season BETWEEN %s AND %s
                UNION ALL
                SELECT 'fixtures' AS source,
                       lower(trim(home_team_name)) AS home,
                       lower(trim(away_team_name)) AS away,
                       match_date::date AS match_day
                FROM public.fixtures
                WHERE league_id = %s AND season BETWEEN %s AND %s
            )
            SELECT source, COUNT(*) AS duplicate_identity_groups
            FROM (
                SELECT source, home, away, match_day
                FROM matches
                GROUP BY source, home, away, match_day
                HAVING COUNT(*) > 1
            ) duplicates
            GROUP BY source
            ORDER BY source
            """,
            params + params,
        )
        identity_duplicates = _dict_rows(cursor)

    history_total = sum(_safe_int(row["unique_fixtures"]) for row in history_by_season)
    history_scores = sum(_safe_int(row["score_complete"]) for row in history_by_season)
    history_identity = sum(_safe_int(row["identity_complete"]) for row in history_by_season)
    stats_total = sum(_safe_int(row["matches"]) for row in stats_by_season)
    stats_complete = sum(_safe_int(row["two_team_stats"]) for row in stats_by_season)
    xg_complete = sum(_safe_int(row["xg_both_teams"]) for row in stats_by_season)

    history_identity_pct = _percent(history_identity, history_total)
    score_pct = _percent(history_scores, history_total)
    stats_pct = _percent(stats_complete, stats_total)
    xg_pct = _percent(xg_complete, stats_total)

    # Provisional inventory score: completeness/consistency only, not model skill.
    components = [
        (history_identity_pct, 0.25),
        (score_pct, 0.25),
        (stats_pct, 0.30),
        (xg_pct, 0.10),
    ]
    mismatch_count = (
        _safe_int(comparison["identity_field_mismatches"])
        + _safe_int(comparison["score_mismatches"])
        + _safe_int(comparison["status_mismatches"])
    )
    consistency_pct = _percent(max(history_total - mismatch_count, 0), history_total)
    components.append((consistency_pct, 0.10))
    available = [(value, weight) for value, weight in components if value is not None]
    quality_score = (
        round(sum(value * weight for value, weight in available) / sum(weight for _, weight in available))
        if available else None
    )

    issues: list[dict[str, str]] = []
    for row in stats_by_season:
        if _safe_int(row["no_stats"]):
            issues.append({
                "severity": "high",
                "code": "MATCH_STATS_MISSING",
                "season": str(row["season"]),
                "count": str(row["no_stats"]),
                "recommendation": "Inspect the existing raw archive and ingestion coverage for these fixtures before considering any external download.",
            })
        if _safe_int(row["incomplete_team_stats"]):
            issues.append({
                "severity": "medium",
                "code": "MATCH_STATS_INCOMPLETE",
                "season": str(row["season"]),
                "count": str(row["incomplete_team_stats"]),
                "recommendation": "Check whether both team rows exist; preserve missing values and source provenance.",
            })
        if _safe_int(row["xg_missing"]) or _safe_int(row["xg_one_team"]):
            issues.append({
                "severity": "informational",
                "code": "XG_INCOMPLETE",
                "season": str(row["season"]),
                "count": str(_safe_int(row["xg_missing"]) + _safe_int(row["xg_one_team"])),
                "recommendation": "Treat xG as optional; do not replace missing xG with zero or discard the match.",
            })

    if mismatch_count:
        issues.append({
            "severity": "high",
            "code": "FIXTURE_TABLE_MISMATCH",
            "season": f"{config.first_season}-{config.last_season}",
            "count": str(mismatch_count),
            "recommendation": "Review the conflicting fields and source timestamps; do not auto-correct either table.",
        })

    return {
        "audit_type": "mls_postgres_inventory",
        "engine_id": "mls-usa",
        "league_id": config.league_id,
        "scope": {"first_season": config.first_season, "last_season": config.last_season},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "database_access": {"mode": "read_only", "verified_transaction_read_only": True},
        "quality_score": quality_score,
        "quality_score_note": "Provisional completeness/consistency score; not prediction accuracy or model validation.",
        "coverage": {
            "history_unique_matches": history_total,
            "history_identity_complete_pct": history_identity_pct,
            "history_score_complete_pct": score_pct,
            "match_stats_complete_pct": stats_pct,
            "xg_both_teams_pct": xg_pct,
        },
        "fixtures_history_by_season": history_by_season,
        "fixtures_by_season": fixtures_by_season,
        "match_stats_by_season": stats_by_season,
        "fixtures_vs_history": comparison,
        "duplicate_identity_groups": identity_duplicates,
        "issues": issues,
        "recommendation": (
            "Review the listed data gaps and discrepancies before model development."
            if issues else
            "The inspected tables show no detected blocking gaps; proceed to the next data-validation stage."
        ),
        "limitations": [
            "The first audit pass uses the approved PostgreSQL columns only.",
            "It does not inspect raw archive payloads or external MLS/ASA sources.",
            "Fixture-ID comparison is a reconciliation aid; team/date identity and kickoff changes require a separate canonical matching review.",
            "The quality score weights are provisional and must be reviewed against the observed data before being treated as a release gate.",
        ],
    }
