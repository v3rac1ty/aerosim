"""FastAPI application factory for AeroSim Pro."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import runs
from .config import Settings, get_settings
from .db import init_db


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    init_db()

    app = FastAPI(
        title="AeroSim Pro API",
        version=__version__,
        description="Browser-based aerodynamic simulation platform for motorsport.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(runs.router)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        from .worker import celery_app

        return {
            "status": "ok",
            "version": __version__,
            "solver_backend": settings.solver_backend,
            "queue": "celery" if celery_app is not None else "thread",
        }

    return app


app = create_app()
