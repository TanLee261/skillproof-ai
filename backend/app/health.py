"""Local liveness and database/vector readiness checks."""

import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse
import psycopg

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def readiness() -> JSONResponse:
    settings = {
        "host": os.environ.get("POSTGRES_HOST", ""),
        "dbname": os.environ.get("POSTGRES_DB", ""),
        "user": os.environ.get("POSTGRES_USER", ""),
        "password": os.environ.get("POSTGRES_PASSWORD", ""),
    }
    ready = False
    if all(settings.values()):
        try:
            with psycopg.connect(
                **settings,
                port=int(os.environ.get("POSTGRES_PORT", "5432")),
                connect_timeout=3,
                options="-c statement_timeout=3000",
                autocommit=True,
            ) as connection:
                row = connection.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')"
                ).fetchone()
                ready = row is not None and row[0] is True
        except (psycopg.Error, ValueError, OSError):
            # Never expose DSNs, passwords or driver exception text.
            ready = False
    return JSONResponse(
        {"status": "ok" if ready else "unavailable"},
        status_code=200 if ready else 503,
    )
