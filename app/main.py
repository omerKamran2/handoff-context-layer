"""FastAPI application entry point for the Handoff Intelligence Layer."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app import config
from app.routes import handoff, health

# Configure logging once, at import time, so records reach stdout/journald whether
# the app is launched via uvicorn (dev) or gunicorn + systemd (prod).
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger("app")

app = FastAPI(
    title="Handoff Intelligence Layer",
    description=(
        "CRM-agnostic middleware that enriches chatbot→human handoffs and "
        "delivers a structured brief to the agent's helpdesk."
    ),
    version="0.1.0",
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all so any unexpected error returns a clean JSON 500 (no stack trace
    leaked to the caller). The full traceback is logged server-side."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    detail = "Internal server error"
    if config.DEBUG_ERRORS:
        detail = f"{type(exc).__name__}: {exc}"
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": detail},
    )


app.include_router(health.router)
app.include_router(handoff.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=config.PORT, reload=True)
