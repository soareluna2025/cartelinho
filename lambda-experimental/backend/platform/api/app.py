"""Standalone Lambda screens with an explicitly requested, read-only ASA source adapter."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from typing import Any
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from backend.leagues.mls.screens import router as screens_router
from backend.leagues.mls.asa_api import router as asa_router

API_VERSION = "v1"
FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend"

def _meta() -> dict[str, str]:
    return {"api_version": API_VERSION, "generated_at": datetime.now(timezone.utc).isoformat(),
            "request_id": str(uuid4())}

app = FastAPI(title="Lambda", version=API_VERSION,
              description="Independent league engines. Read-only data presentation; no tips or betting.")
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code,
        content={"data": None, "meta": _meta(),
                 "error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}})

@app.get("/health")
def health() -> dict[str, Any]:
    return {"data": {"status": "ok", "service": "lambda"}, "meta": _meta(), "error": None}

app.include_router(screens_router)
app.include_router(asa_router)
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
