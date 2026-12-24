"""Логирование: консоль + app.log + errors.log (только ошибки и трейсбеки)."""

from __future__ import annotations

import logging
import logging.handlers
import sys

from app.config import Settings

FORMAT = "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s: %(message)s"
DATE_FORMAT = "%d.%m %H:%M:%S"


class RequestIdFilter(logging.Filter):
    """Подставляет request_id в каждую запись, даже вне запроса."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003 — API logging
        if not hasattr(record, "request_id"):
            record.request_id = getattr(record, "request_id", "-")
        return True


def configure_logging(settings: Settings) -> None:
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    formatter = logging.Formatter(FORMAT, datefmt=DATE_FORMAT)
    request_filter = RequestIdFilter()

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    console.addFilter(request_filter)

    app_handler = logging.handlers.RotatingFileHandler(
        settings.log_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    app_handler.setFormatter(formatter)
    app_handler.addFilter(request_filter)

    error_handler = logging.handlers.RotatingFileHandler(
        settings.log_dir / "errors.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    error_handler.addFilter(request_filter)

    root = logging.getLogger()
    root.setLevel(level)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    root.addHandler(console)
    root.addHandler(app_handler)
    root.addHandler(error_handler)

    # Логи httpx/uvicorn на уровне INFO шумят на каждый запрос — приглушаем.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
