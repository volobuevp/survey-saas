"""Фикстуры: приложение с тестовыми настройками, клиенты и готовые пользователи."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.base import Base, create_engine_for, create_session_factory
from app.factory import create_app


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        secret_key="test-secret-key-не-короче-32-байт-000000",
        database_url="sqlite://",
        https_only=False,
        log_dir=tmp_path / "logs",
        log_level="WARNING",
        scrypt_n=2**10,
        scrypt_r=8,
        scrypt_p=1,
    )


@pytest.fixture
def engine(settings):
    engine = create_engine_for(settings.database_url)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    return create_session_factory(engine)


@pytest.fixture
def db(session_factory):
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def auth_client(client):
    from tests.helpers import register

    return register(client)


@pytest.fixture
def second_client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
