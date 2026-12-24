"""Рендер шаблонов и единый конверт ошибок.

Правило: `/api/*` всегда отвечает JSON, остальное — HTML-страницей.
Ветвление по пути, а не по заголовку Accept: предсказуемее и проще тестировать.
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

STATUS_TITLES = {
    400: "Некорректный запрос",
    401: "Нужно войти",
    403: "Нет доступа",
    404: "Страница не найдена",
    409: "Действие невозможно",
    422: "Проверьте данные",
    429: "Слишком много запросов",
    500: "Внутренняя ошибка",
    503: "Сервис временно недоступен",
}

STATUS_HINTS = {
    401: "Войдите в систему и повторите попытку.",
    403: "Этот опрос принадлежит другому аккаунту.",
    404: "Проверьте ссылку — возможно, в ней опечатка.",
    409: "Обновите страницу: данные уже изменились.",
    422: "Исправьте отмеченные поля и отправьте снова.",
    500: "Мы уже записали ошибку в лог. Попробуйте позже.",
    503: "База данных занята. Подождите минуту и обновите страницу.",
}


def is_api_request(request: Request) -> bool:
    return request.url.path.startswith("/api/")


def render(
    request: Request,
    template: str,
    context: dict | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    from app.deps import pop_flash

    payload = {
        "request": request,
        "flash": pop_flash(request),
        "current_user": getattr(request.state, "current_user", None),
        "settings": request.app.state.settings,
        **(context or {}),
    }
    response = request.app.state.templates.TemplateResponse(
        request=request, name=template, context=payload, status_code=status_code
    )
    # Динамические страницы не кэшируем: иначе после изменения данных браузер
    # показывает старую статистику и старые списки.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Vary"] = "Cookie"
    return response


def json_error(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "-")
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {"code": code, "message": message, "details": details or {}},
            "request_id": request_id,
        },
        headers={"Cache-Control": "no-store"},
    )


def html_error(
    request: Request,
    status_code: int,
    message: str,
    details: dict | None = None,
) -> HTMLResponse:
    try:
        return render(
            request,
            "errors/error.html",
            {
                "status_code": status_code,
                "title": STATUS_TITLES.get(status_code, "Ошибка"),
                "message": message,
                "hint": STATUS_HINTS.get(status_code, ""),
                "details": details or {},
                "request_id": getattr(request.state, "request_id", "-"),
            },
            status_code=status_code,
        )
    except Exception:  # pragma: no cover — шаблон сломан, отдаём хоть что-то
        return HTMLResponse(
            f"<h1>{status_code}</h1><p>{message}</p>", status_code=status_code
        )
