"""Настройки приложения: значения из .env, для тестов подменяются конструктором."""

from __future__ import annotations

import secrets
import sys
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.constants import PASSWORD_MAX, PASSWORD_MIN

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Survey SaaS"
    debug: bool = False

    secret_key: str = ""
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'survey.db').as_posix()}"
    https_only: bool = False
    session_max_age: int = 14 * 24 * 3600

    log_dir: Path = PROJECT_ROOT / "logs"
    log_level: str = "INFO"

    # Параметры scrypt: в тестах занижаются, чтобы фабрики пользователей не тормозили.
    scrypt_n: int = Field(default=2**14, ge=2**10)
    scrypt_r: int = 8
    scrypt_p: int = 1
    password_min_length: int = PASSWORD_MIN
    password_max_length: int = PASSWORD_MAX

    def model_post_init(self, __context: object) -> None:  # noqa: D401 — pydantic hook
        """Если секрет не задан, генерируем временный и честно об этом предупреждаем."""
        if not self.secret_key:
            object.__setattr__(self, "secret_key", secrets.token_urlsafe(32))
            print(
                "ВНИМАНИЕ: SECRET_KEY не задан в .env — сгенерирован временный. "
                "После перезапуска все сессии станут недействительны.",
                file=sys.stderr,
            )

    @property
    def is_test(self) -> bool:
        return self.database_url in {"sqlite://", "sqlite:///:memory:"}
