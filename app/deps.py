"""Зависимости FastAPI: сессия БД, текущий пользователь, flash-сообщения."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.models import User
from app.errors import AuthRequired, ForbiddenAction

FLASH_KEY = "flash"


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()


def get_current_user(request: Request, session: Session) -> User | None:
    uid = request.session.get("uid")
    if not uid:
        return None
    user = session.get(User, int(uid))
    if user is None:
        # Пользователя удалили — сессию пора забыть.
        request.session.pop("uid", None)
    return user


def require_user(request: Request, session: Session) -> User:
    user = get_current_user(request, session)
    if user is None:
        raise AuthRequired()
    return user


def require_owner(user: User, owner_id: int) -> None:
    if user.id != owner_id:
        raise ForbiddenAction()


def set_flash(request: Request, message: str, level: str = "error") -> None:
    request.session[FLASH_KEY] = {"message": message, "level": level}


def pop_flash(request: Request) -> dict | None:
    return request.session.pop(FLASH_KEY, None)
