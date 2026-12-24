"""Доменные исключения: сервисы не знают про HTTP, роутеры и обработчики — знают.

Внутри сервисов бросаем только эти классы. Дальше один обработчик решает,
отдать JSON-конверт (для /api/*) или HTML-страницу с понятным текстом.
"""

from __future__ import annotations


class AppError(Exception):
    status_code = 400
    code = "app_error"
    message = "Что-то пошло не так."

    def __init__(self, message: str | None = None, *, details: dict | None = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.details = details or {}


class ValidationFailed(AppError):
    status_code = 422
    code = "validation_error"
    message = "Проверьте заполнение полей."


class AuthRequired(AppError):
    status_code = 401
    code = "auth_required"
    message = "Нужно войти в систему."


class ForbiddenAction(AppError):
    status_code = 403
    code = "forbidden"
    message = "Нет доступа к этому ресурсу."


class NotFound(AppError):
    status_code = 404
    code = "not_found"
    message = "Не найдено."


class Conflict(AppError):
    status_code = 409
    code = "conflict"
    message = "Действие невозможно в текущем состоянии."


class ServiceUnavailable(AppError):
    status_code = 503
    code = "service_unavailable"
    message = "База данных занята, попробуйте через минуту."
