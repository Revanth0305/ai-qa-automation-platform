from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import ensure_directories, settings
from .database import SessionLocal, init_db
from .models import TestRun, TestSuite
from .routers import api_routes, shopflow_routes
from .services.runner import create_and_start_run
from .services.seed import seed_initial_data


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_directories()
    init_db()
    db = SessionLocal()
    try:
        seed_initial_data(db)
        # Execute a fast baseline API suite run on fresh empty DB so the dashboard shows real data immediately.
        if db.query(TestRun).count() == 0:
            api_suite = db.query(TestSuite).filter(TestSuite.suite_type == "api").order_by(TestSuite.id).first()
            if api_suite:
                create_and_start_run(db, asgi_app=app, suite_id=api_suite.id, async_mode=False)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI-Assisted QA Automation Platform with Playwright UI Runner, httpx API Assertion Engine, ShopFlow Fault-Injection Target, and CI/CD Exports.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(shopflow_routes.router)
    app.include_router(api_routes.router)

    @app.get("/")
    def root():
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "shopflow_demo": "/shopflow",
            "health": "/api/health",
        }

    return app


app = create_app()
