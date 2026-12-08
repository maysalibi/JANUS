from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.cases import router as cases_router
from app.api.dashboards import router as dashboards_router
from app.api.enhancement import router as enhancement_router
from app.api.evidence import router as evidence_router
from app.api.imports import router as imports_router
from app.api.persons import router as persons_router
from app.api.recognition import router as recognition_router
from app.api.reports import router as reports_router
from app.api.video_analysis import router as video_router
from app.core.config import settings
from app.database.init_db import init_database
from app.database.session import SessionLocal


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    db = SessionLocal()
    try:
        init_database(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        description=settings.APP_FULL_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(auth_router)
    api_v1.include_router(persons_router)
    api_v1.include_router(imports_router)
    api_v1.include_router(cases_router)
    api_v1.include_router(evidence_router)
    api_v1.include_router(video_router)
    api_v1.include_router(enhancement_router)
    api_v1.include_router(recognition_router)
    api_v1.include_router(admin_router)
    api_v1.include_router(dashboards_router)
    api_v1.include_router(reports_router)

    @api_v1.get("/health", tags=["System"])
    def health_check():
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "tagline": settings.APP_TAGLINE,
        }

    app.include_router(api_v1)
    return app


app = create_app()
