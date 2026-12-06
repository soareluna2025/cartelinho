"""FastAPI application for the isolated Lambda Experimental platform."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.platform.api.mls_audit_routes import router as mls_audit_router
from backend.platform.api.mls_lambda_routes import _data_dir, router as mls_lambda_router

API_VERSION = "v1"
FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend"

ENGINE = {
    "engine_id": "mls-usa",
    "league_id": "mls-usa",
    "display_name": "Major League Soccer",
    "country": "USA",
    "selected": True,
    "product_type": "lambda_learning_engine",
    "implementation_status": "lambda_engine_and_dashboard_implemented",
    "learning_status": "daily_job_code_ready_timer_not_installed",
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
        "Independent competition-specific Lambda calculation and learning. "
        "No predictions, betting features, or database writes."
    ),
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "data": None,
            "meta": _meta(),
            "error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)},
        },
        headers=exc.headers,
    )


@app.get("/health", tags=["Platform"])
def health() -> dict[str, Any]:
    return _envelope({"status": "ok", "service": "lambda-experimental"})


@app.get("/api/v1/engines", tags=["Engines"])
def list_engines() -> dict[str, Any]:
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
    report_path = _data_dir() / "latest.json"
    last_run = None
    data_status = "not_yet_checked"
    learning_status = "ready_to_run"
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            last_run = report.get("generated_at")
            data_status = "verified_read_only_on_last_run"
            learning_status = report.get("learning", {}).get("learning_status", "completed")
        except (OSError, ValueError, TypeError):
            data_status = "latest_report_invalid"
            learning_status = "report_error"
    return _envelope({
        "engine_id": ENGINE["engine_id"],
        "league_id": ENGINE["league_id"],
        "status": "available",
        "learning_status": learning_status,
        "last_started_at": None,
        "last_learning_run_at": last_run,
        "last_updated_at": last_run,
        "data_source_status": data_status,
        "last_error": None,
        "scheduled_automation": "configured_in_repository_not_installed",
        "implementation_status": ENGINE["implementation_status"],
    })


@app.websocket("/ws")
async def dashboard_websocket(websocket: WebSocket) -> None:
    """Push latest MLS learning-run changes to connected dashboards."""
    await websocket.accept()
    report_path = _data_dir() / "latest.json"
    last_signature: tuple[int, int] | None = None
    last_tick = 0.0

    try:
        while True:
            try:
                if report_path.is_file():
                    stat = report_path.stat()
                    signature = (stat.st_mtime_ns, stat.st_size)
                    if signature != last_signature:
                        report = json.loads(report_path.read_text(encoding="utf-8"))
                        await websocket.send_json({
                            "type": "LAMBDA_UPDATE",
                            "payload": {
                                "generated_at": report.get("generated_at"),
                                "engine_id": report.get("engine_id", "mls-usa"),
                            },
                        })
                        last_signature = signature

                now = time.monotonic()
                if now - last_tick >= 10:
                    await websocket.send_json({
                        "type": "TICK",
                        "payload": {"ts": int(time.time() * 1000)},
                    })
                    last_tick = now

                try:
                    message = await asyncio.wait_for(
                        websocket.receive_json(), timeout=1.0
                    )
                    if isinstance(message, dict):
                        if message.get("type") == "SYNC":
                            last_signature = None
                        elif message.get("type") == "PING":
                            await websocket.send_json({
                                "type": "PONG",
                                "payload": {"ts": int(time.time() * 1000)},
                            })
                except asyncio.TimeoutError:
                    pass
            except (OSError, ValueError, TypeError):
                # A partially written or temporarily unavailable report is retried.
                pass
    except WebSocketDisconnect:
        return


app.include_router(mls_audit_router)
app.include_router(mls_lambda_router)

# Static dashboard is mounted last so it cannot shadow API routes.
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
