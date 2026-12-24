"""HTML-маршруты авторизации: вход, регистрация, выход."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_session, set_flash
from app.errors import AppError
from app.rendering import render
from app.services import auth as auth_service

router = APIRouter(tags=["auth"])


def safe_next(target: str | None) -> str:
    """Защита от open redirect: только локальный путь."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return "/dashboard"
    return target


@router.get("/login")
def login_page(request: Request, session: Session = Depends(get_session)):
    if get_current_user(request, session):
        return RedirectResponse("/dashboard", status_code=303)
    return render(request, "auth/login.html", {"email": ""})


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    next_url: str = Form("", alias="next"),
    session: Session = Depends(get_session),
):
    settings = request.app.state.settings
    try:
        user = auth_service.authenticate(session, settings, email, password)
    except AppError as exc:
        return render(
            request,
            "auth/login.html",
            {"email": email, "error": exc.message},
            status_code=exc.status_code,
        )

    request.session.clear()  # новая сессия на каждый вход — старая не переиспользуется
    request.session["uid"] = user.id
    return RedirectResponse(safe_next(next_url), status_code=303)


@router.get("/register")
def register_page(request: Request, session: Session = Depends(get_session)):
    if get_current_user(request, session):
        return RedirectResponse("/dashboard", status_code=303)
    return render(request, "auth/register.html", {"email": ""})


@router.post("/register")
def register_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    password_repeat: str = Form(""),
    session: Session = Depends(get_session),
):
    settings = request.app.state.settings
    if password != password_repeat:
        return render(
            request,
            "auth/register.html",
            {"email": email, "error": "Пароли не совпадают."},
            status_code=422,
        )

    try:
        user = auth_service.register(session, settings, email, password)
    except AppError as exc:
        return render(
            request,
            "auth/register.html",
            {"email": email, "error": exc.message},
            status_code=exc.status_code,
        )

    request.session.clear()
    request.session["uid"] = user.id
    set_flash(request, "Аккаунт создан. Добро пожаловать!", "success")
    return RedirectResponse("/dashboard", status_code=303)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
