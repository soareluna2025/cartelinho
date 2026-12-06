"""Read-only MLS presentation API. No Lambda calculations or external MLS sources."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter
from backend.platform.api.mls_audit_routes import _connect_read_only

router = APIRouter(prefix="/api/v1", tags=["League screens"])
LEAGUE = {"id": "mls", "name": "Major League Soccer (MLS)", "country": "USA"}

def _empty(value: Any = None) -> Any:
    return value if value is not None else "—"

def _schema() -> dict[str, set[str]]:
    connection = _connect_read_only()
    try:
        with connection.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""SELECT table_name, column_name FROM information_schema.columns
                           WHERE table_schema='public' AND table_name IN
                           ('fixtures_history','standings','teams')
                           ORDER BY table_name, ordinal_position""")
            result: dict[str, set[str]] = {}
            for table, column in cur.fetchall():
                result.setdefault(table, set()).add(column)
            return result
    finally:
        if not connection.closed:
            connection.rollback()
            connection.close()

def _base() -> dict[str, Any]:
    try:
        schema = _schema()
        return {"database": "connected_read_only", "tables": {k: sorted(v) for k,v in schema.items()}}
    except Exception:
        return {"database": "unavailable", "tables": {}}

@router.get("/leagues")
def leagues() -> dict[str, Any]:
    return {"data": [LEAGUE]}

@router.get("/mls/overview")
def overview() -> dict[str, Any]:
    return {"data": {"league": LEAGUE, "lambda_total": "—", "sections": [
        {"id": "west", "name": "MLS Vest"}, {"id": "east", "name": "MLS Est"},
        {"id": "cup", "name": "MLS Cup"}]}, "source": _base()}

@router.get("/mls/standings/{conference}")
def standings(conference: str) -> dict[str, Any]:
    if conference not in ("west", "east"):
        return {"data": [], "error": "unknown_conference"}
    # Team rows are deliberately withheld until the actual schema is verified.
    return {"data": [], "lambda": "—", "source": _base()}

@router.get("/mls/cup")
def cup() -> dict[str, Any]:
    # No fabricated bracket, series, scores, or teams.
    return {"data": {"west": [], "final": None, "east": []}, "lambda": "—",
            "source": _base()}

@router.get("/mls/teams/{team_id}")
def team(team_id: str) -> dict[str, Any]:
    return {"data": {"team_id": team_id, "name": "—", "lambda": "—", "last_five": []},
            "source": _base()}
