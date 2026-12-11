from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.admin import router as admin_router
from app.history import router as history_router
from app.api import router
from app.auth import SupabaseAuth
from app.config import Settings
from app.db import Database
from app.money import router as money_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            if app.state.db is not None:
                app.state.db.engine.dispose()

    app = FastAPI(title="PaySplit API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = Database(settings.database_url) if settings.database_url else None
    app.state.auth = (
        SupabaseAuth(settings.supabase_url, settings.supabase_audience)
        if settings.supabase_url
        else None
    )
    origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
    if "*" in origins:
        raise ValueError("CORS origins must be explicit")
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_error(_request: Request, error: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"detail": [
                {"loc": issue["loc"], "msg": issue["msg"], "type": issue["type"]}
                for issue in error.errors()
            ]},
        )

    @app.get("/health", tags=["system"])
    def health():
        return {"status": "ok"}

    @app.get("/ready", tags=["system"], responses={503: {"description": "Database unavailable"}})
    def ready(request: Request):
        database = request.app.state.db
        if database is not None:
            try:
                with database.engine.connect() as connection:
                    connection.execute(text("SELECT 1"))
            except SQLAlchemyError:
                pass
            else:
                return {"status": "ready"}
        return JSONResponse(status_code=503, content={"status": "not_ready"})

    app.include_router(router, prefix="/api/v1")
    app.include_router(money_router, prefix="/api/v1")
    app.include_router(history_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    return app


app = create_app()
