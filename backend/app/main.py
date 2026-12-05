"""FastAPI application entry point for the agricultural decision-support API."""

import os
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes import admin, auth, crop, history, prices
from app.db.session import get_db


def get_allowed_origins() -> list[str]:
    """Read explicit frontend origins from the environment."""
    configured_origins = os.getenv(
        "MEROKRISHI_CORS_ORIGINS",
        "http://localhost:5173",
    )
    origins = [origin.strip().rstrip("/") for origin in configured_origins.split(",")]
    return list(dict.fromkeys(origin for origin in origins if origin and origin != "*"))


app = FastAPI(
    title="MeroKrishi API",
    description="Crop recommendation and vegetable price forecasting for Nepali farmers.",
    version="0.1.0",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
app.include_router(crop.router, prefix="/api/v1")
app.include_router(history.router, prefix="/api/v1")
app.include_router(prices.router, prefix="/api/v1")


@app.get("/api/v1/health/ready", tags=["system"])
def readiness_check(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Report whether the API can reach its configured database."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from exc
    return {"status": "ok", "database": "connected", "service": "merokrishi-api"}


@app.get("/api/v1/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a lightweight liveness response."""
    return {"status": "ok", "service": "merokrishi-api", "version": app.version}
