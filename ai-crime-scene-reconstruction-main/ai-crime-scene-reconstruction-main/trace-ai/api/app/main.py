"""FastAPI application factory."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .database import make_engine, make_session_factory
from .db_init import create_schema
from .routers import audit_log, auth, cases, evidence, users

log = logging.getLogger("trace_ai")

# Multipart framing adds a little overhead on top of the file itself.
_MULTIPART_OVERHEAD = 1024 * 1024


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="Trace AI API", version="0.25.0")

    engine = make_engine(settings.database_url)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    settings.evidence_dir.mkdir(parents=True, exist_ok=True)
    if settings.auto_create_schema:
        create_schema(engine)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Reject oversized uploads from the declared length before reading the body.
        if request.method == "POST" and request.url.path.endswith("/evidence"):
            declared = request.headers.get("content-length")
            if declared and declared.isdigit():
                if int(declared) > settings.max_upload_bytes + _MULTIPART_OVERHEAD:
                    return JSONResponse(
                        {"detail": "File exceeds the size limit"}, status_code=413
                    )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception):
        # Technical detail goes to server logs only (SR8).
        log.exception("unhandled error", exc_info=exc)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    for module in (auth, users, cases, evidence, audit_log):
        app.include_router(module.router)

    @app.get("/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    return app


def app_from_env() -> FastAPI:
    """Entry point for uvicorn: `uvicorn app.main:app_from_env --factory`."""
    return create_app()
