"""FastAPI application for the isolated Lambda Experimental platform.

Importing this module performs no database access and starts no background jobs.
The MLS audit router opens a read-only PostgreSQL connection only when its
explicit POST endpoint is called.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from backend.platform.api.mls_audit_routes import router as mls_audit_router

API_VERSION = "v1"

ENGINE = {
    "engine_id": "mls-usa",
    "league_id": "mls",
    "display_name": "Major League Soccer",
    "country": "USA",
    "selected": True,
    "implementation_status": "foundation",
}


def _meta() -> dict[str, str]:
    return {
        "api_version": API_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "request_id": str(uuid4()),
    }


def _envelope(data: Any) -> dict[str, Any]:
    return {"data": data, "meta": _meta(), "error": None}


app = FastAPI(
    title="Lambda Experimental API",
    version=API_VERSION,
    description=(
        "Private serving API for independently validated league engines. "
        "No database connection is opened during application startup."
    ),
)


@app.exception_handler(HTTPException)
async def http_exception_handler(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "data": None,
            "meta": _meta(),
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": str(exc.detail),
            },
        },
        headers=exc.headers,
    )


@app.get("/health", tags=["Platform"])
def health() -> dict[str, Any]:
    """Process health only; this does not imply that a league engine is live."""
    return _envelope({"status": "ok", "service": "lambda-experimental"})


@app.get("/api/v1/engines", tags=["Engines"])
def list_engines() -> dict[str, Any]:
    """List explicitly selected engines without inventing operational metrics."""
    return _envelope([ENGINE.copy()])


@app.get("/api/v1/engines/{engine_id}", tags=["Engines"])
def get_engine(engine_id: str) -> dict[str, Any]:
    if engine_id != ENGINE["engine_id"]:
        raise HTTPException(status_code=404, detail="Engine not found")
    return _envelope(ENGINE.copy())


@app.get("/api/v1/engines/{engine_id}/status", tags=["Engines"])
def get_engine_status(engine_id: str) -> dict[str, Any]:
    if engine_id != ENGINE["engine_id"]:
        raise HTTPException(status_code=404, detail="Engine not found")
    return _envelope({
        "engine_id": ENGINE["engine_id"],
        "league_id": ENGINE["league_id"],
        "status": "stopped",
        "last_started_at": None,
        "last_updated_at": None,
        "data_source_status": "unknown",
        "last_error": None,
        "implementation_status": ENGINE["implementation_status"],
    })


app.include_router(mls_audit_router)
