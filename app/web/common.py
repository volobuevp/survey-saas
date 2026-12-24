"""Мелкие помощники веб-слоя."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, require_user


def current_user(request: Request, session: Session) -> User | None:
    user = get_current_user(request, session)
    request.state.current_user = user
    return user


def user_or_401(request: Request, session: Session) -> User:
    user = require_user(request, session)
    request.state.current_user = user
    return user


def public_url(request: Request, token: str) -> str:
    base = str(request.base_url).rstrip("/")
    return f"{base}/s/{token}"
