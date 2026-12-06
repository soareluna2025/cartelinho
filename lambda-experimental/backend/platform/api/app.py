"""FastAPI application for the isolated Lambda Experimental platform.

Importing this module performs no database access and starts no background jobs.
League engines are registered explicitly; MLS is the first learning engine.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

API_VERSION = "v1"

ENGINE = {
    "engine_id": "mls-usa",
    "league_id": "mls-usa",
    "display_name": "Major League Soccer",
    "country": "USA",
    "selected": True,
    "product_type": "lambda_learning_engine",
    "implementation_status": "source_recovery_available_lambda_engine_pending",
    "learning_status": "not_implemented",
    "prediction_features": False,
    "betting_features": False,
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
        "API for independent competition-specific Lambda calculation and "
        "continuous-learning engines. No database connection is opened at startup."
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
    """Process health only; this does not imply that an engine is learning."""
    return _envelope({"status": "ok", "service": "lambda-experimental"})


@app.get("/api/v1/engines", tags=["Engines"])
def list_engines() -> dict[str, Any]:
    """List selected engines without inventing operational metrics."""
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
        "learning_status": ENGINE["learning_status"],
        "last_started_at": None,
        "last_learning_run_at": None,
        "last_updated_at": None,
        "data_source_status": "unknown",
        "last_error": None,
        "implementation_status": ENGINE["implementation_status"],
    })
