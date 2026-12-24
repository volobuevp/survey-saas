"""Точка входа uvicorn: uvicorn app.main:app --reload.

Фабрика живёт в app/factory.py, чтобы тесты импортировали её без побочных эффектов.
"""

from app.factory import create_app

app = create_app()
