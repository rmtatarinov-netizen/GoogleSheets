from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .database import init_db
from .routers import clients, deals, reports, tasks


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title="Mini CRM API",
        version="1.0.0",
        description=(
            "Мини-CRM: клиенты, сделки и задачи. "
            "Данные хранятся в SQLite, отчёты выгружаются в Google Drive."
        ),
        lifespan=lifespan,
    )
    application.include_router(clients.router)
    application.include_router(deals.router)
    application.include_router(tasks.router)
    application.include_router(reports.router)

    @application.get("/", tags=["Служебные"])
    def index() -> dict[str, str]:
        return {
            "name": "Mini CRM API",
            "docs": "/docs",
            "health": "/health",
        }

    @application.get("/health", tags=["Служебные"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
