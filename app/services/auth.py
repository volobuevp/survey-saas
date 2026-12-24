"""Бизнес-логика регистрации и входа. Никаких RedirectResponse — только домен."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.constants import EMAIL_MAX
from app.db.models import User
from app.errors import AuthRequired, Conflict, ValidationFailed
from app.security import dummy_verify, hash_password, verify_password

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-zА-Яа-я]{2,}$")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_email(email: str) -> str:
    normalized = normalize_email(email)
    if not normalized:
        raise ValidationFailed("Укажите email.", details={"email": ["Обязательное поле."]})
    if len(normalized) > EMAIL_MAX or not EMAIL_RE.match(normalized):
        raise ValidationFailed("Похоже, в email опечатка.", details={"email": ["Неверный формат."]})
    return normalized


def validate_password(password: str, settings: Settings) -> str:
    if not password or len(password) < settings.password_min_length:
        raise ValidationFailed(
            f"Пароль короче {settings.password_min_length} символов.",
            details={"password": [f"Минимум {settings.password_min_length} символов."]},
        )
    if len(password) > settings.password_max_length:
        raise ValidationFailed(
            "Слишком длинный пароль.", details={"password": ["Максимум 128 символов."]}
        )
    return password


def find_by_email(session: Session, email: str) -> User | None:
    return session.execute(select(User).where(User.email == normalize_email(email))).scalar_one_or_none()


def register(session: Session, settings: Settings, email: str, password: str) -> User:
    normalized = validate_email(email)
    validate_password(password, settings)
    if find_by_email(session, normalized) is not None:
        raise Conflict("Пользователь с таким email уже зарегистрирован.")

    user = User(
        email=normalized,
        password_hash=hash_password(password, n=settings.scrypt_n, r=settings.scrypt_r, p=settings.scrypt_p),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate(session: Session, settings: Settings, email: str, password: str) -> User:
    user = find_by_email(session, email)
    if user is None:
        # Тратим столько же времени, сколько на реальную проверку: не выдаём существование email.
        dummy_verify(password, n=settings.scrypt_n, r=settings.scrypt_r, p=settings.scrypt_p)
        raise AuthRequired("Неверный email или пароль.")

    if not verify_password(password, user.password_hash):
        raise AuthRequired("Неверный email или пароль.")
    return user
