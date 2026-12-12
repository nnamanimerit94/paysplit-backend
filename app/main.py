from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError, TimeoutError as DatabasePoolTimeout
from starlette.types import ASGIApp, Receive, Scope, Send

from app.admin import router as admin_router
from app.history import router as history_router
from app.api import router
from app.auth import SupabaseAuth
from app.config import Settings
from app.db import Database
from app.money import router as money_router


class ApiRequestBodyLimit:
    """Bound API mutation bodies before the framework buffers and parses them."""

    limit = 64 * 1024

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if (
            scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}
            or not path.startswith("/api/v1/")
            or path.startswith("/api/v1/webhooks/")
            or path == "/api/v1/internal/dispatch"
        ):
            await self.app(scope, receive, send)
            return

        error = JSONResponse(status_code=413, content={"detail": "Request body too large"})
        for name, value in scope["headers"]:
            if name == b"content-length" and value.isdigit():
                digits = value.lstrip(b"0") or b"0"
                if len(digits) > len(str(self.limit)) or int(digits) > self.limit:
                    await error(scope, receive, send)
                    return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            part = message.get("body", b"")
            if len(body) + len(part) > self.limit:
                await error(scope, receive, send)
                return
            body.extend(part)
            if not message.get("more_body", False):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            message = {"type": "http.request", "body": bytes(body), "more_body": False}
            body = None
            return message

        await self.app(scope, replay, send)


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
    app.add_middleware(ApiRequestBodyLimit)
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

    @app.exception_handler(DatabasePoolTimeout)
    async def database_pool_timeout(_request: Request, _error: DatabasePoolTimeout):
        return JSONResponse(status_code=503, content={"detail": "Database temporarily busy"})

    @app.get("/", tags=["system"], response_class=HTMLResponse, summary="PaySplit API links")
    def index():
        return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PaySplit API</title>
</head>
<body>
  <main>
    <h1>PaySplit API</h1>
    <nav aria-label="API resources">
      <ul>
        <li><a href="/docs">API documentation</a></li>
        <li><a href="/health">Service health</a></li>
        <li><a href="/ready">Database readiness</a></li>
      </ul>
    </nav>
  </main>
</body>
</html>"""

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
