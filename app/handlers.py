"""Глобальные обработчики ошибок: ни один трейсбек не должен попасть пользователю."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from fastapi.responses import RedirectResponse

from app.errors import AppError, AuthRequired
from app.rendering import html_error, is_api_request, json_error

log = logging.getLogger("app.errors")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def _reply(request: Request, status_code: int, code: str, message: str, details: dict | None = None):
    if is_api_request(request):
        return json_error(request, status_code, code, message, details)
    return html_error(request, status_code, message, details)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        if isinstance(exc, AuthRequired) and not is_api_request(request):
            # Веб-страницы уводят на вход с возвратом обратно, а не показывают 401.
            target = request.url.path
            return RedirectResponse(f"/login?next={target}", status_code=303)
        log.info(
            "доменная ошибка %s: %s",
            exc.code,
            exc.message,
            extra={"request_id": _request_id(request)},
        )
        return _reply(request, exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError):
        details = {}
        for error in exc.errors():
            field = ".".join(str(part) for part in error.get("loc", []) if part != "body")
            details.setdefault(field or "body", []).append(_humanize(error))
        return _reply(request, 422, "validation_error", "Проверьте заполнение полей.", details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException):
        message = str(exc.detail) if exc.detail else "Запрос не может быть выполнен."
        return _reply(request, exc.status_code, "http_error", message)

    @app.exception_handler(IntegrityError)
    async def handle_integrity(request: Request, exc: IntegrityError):
        log.warning(
            "нарушение целостности БД: %s", exc.orig, extra={"request_id": _request_id(request)}
        )
        return _reply(
            request,
            409,
            "conflict",
            "Данные конфликтуют с уже сохранёнными — обновите страницу и повторите.",
        )

    @app.exception_handler(OperationalError)
    async def handle_operational(request: Request, exc: OperationalError):
        log.error(
            "ошибка БД: %s", exc.orig, extra={"request_id": _request_id(request)}, exc_info=True
        )
        return _reply(
            request, 503, "service_unavailable", "База данных занята, попробуйте через минуту."
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        # Полный трейсбек — только в лог. Пользователю — короткий текст и request_id.
        log.error(
            "необработанная ошибка: %s",
            exc,
            extra={"request_id": _request_id(request)},
            exc_info=True,
        )
        return _reply(
            request,
            500,
            "internal_error",
            f"Внутренняя ошибка. Код обращения: {_request_id(request)}",
        )


def _humanize(error: dict) -> str:
    """Короткий русский текст вместо английского сообщения Pydantic."""
    kind = error.get("type", "")
    mapping = {
        "missing": "Обязательное поле.",
        "string_too_short": "Слишком короткое значение.",
        "string_too_long": "Слишком длинное значение.",
        "value_error": "Недопустимое значение.",
        "int_parsing": "Ожидается число.",
        "bool_parsing": "Ожидается да/нет.",
        "too_short": "Слишком мало элементов.",
        "too_long": "Слишком много элементов.",
    }
    return mapping.get(kind, "Недопустимое значение.")
