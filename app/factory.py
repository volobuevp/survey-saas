"""Сборка приложения: фабрика create_app(settings) — так тесты подменяют БД, секрет и логи."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.config import PROJECT_ROOT, Settings
from app.db.base import Base, create_engine_for, create_session_factory
from app.handlers import register_error_handlers
from app.logging_config import configure_logging

log = logging.getLogger("app")


class RequestContextMiddleware:
    """Даёт каждому запросу request_id и пишет строку доступа с длительностью."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex[:12]
        request = Request(scope)
        request.state.request_id = request_id
        started = time.perf_counter()
        status_holder = {"code": 0}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_holder["code"] = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                is_static = scope.get("path", "").startswith("/static")
                has_cache_header = any(name.lower() == b"cache-control" for name, _ in headers)
                if not is_static and not has_cache_header:
                    # Динамика (HTML и JSON) не кэшируется; статику пусть кэширует браузер.
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = (time.perf_counter() - started) * 1000
            log.info(
                "%s %s → %s за %.1f мс",
                scope.get("method", "?"),
                scope.get("path", "?"),
                status_holder["code"] or "-",
                duration_ms,
                extra={"request_id": request_id},
            )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings)

    app = FastAPI(
        title=settings.app_name,
        description="Сервис опросов: конструктор, публичные ссылки, статистика.",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    engine = create_engine_for(settings.database_url)
    Base.metadata.create_all(engine)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.templates = Jinja2Templates(directory=str(PROJECT_ROOT / "app" / "templates"))

    app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "app" / "static")), name="static")
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        max_age=settings.session_max_age,
        same_site="lax",
        https_only=settings.https_only,
    )

    register_error_handlers(app)

    from app.api import surveys as api_surveys
    from app.api.public import analytics_router, public_router
    from app.web import auth as web_auth
    from app.web import dashboard as web_dashboard
    from app.web import public as web_public

    app.include_router(web_auth.router)
    app.include_router(web_dashboard.router)
    app.include_router(web_public.router)
    app.include_router(api_surveys.router)
    app.include_router(public_router)
    app.include_router(analytics_router)

    @app.get("/health", tags=["service"], summary="Проверка живости")
    def health() -> dict:
        return {"status": "ok"}

    log.info(
        "приложение запущено: %s, БД %s",
        settings.app_name,
        "в памяти" if settings.is_test else settings.database_url,
    )
    return app


