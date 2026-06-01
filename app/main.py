"""FastAPI application entry point for the Handoff Intelligence Layer."""

from __future__ import annotations

from fastapi import FastAPI

from app.routes import health
from app.routes import handoff

app = FastAPI(
    title="Handoff Intelligence Layer",
    description=(
        "CRM-agnostic middleware that enriches chatbot→human handoffs and "
        "delivers a structured brief to the agent's helpdesk."
    ),
    version="0.1.0",
)

app.include_router(health.router)
app.include_router(handoff.router)


if __name__ == "__main__":
    import uvicorn

    from app import config

    uvicorn.run("app.main:app", host="0.0.0.0", port=config.PORT, reload=True)
