"""Помощники тестов: регистрация, создание опроса, публикация — через реальные маршруты."""

from __future__ import annotations

from fastapi.testclient import TestClient

PASSWORD = "password123"


def register(client: TestClient, email: str = "owner@example.com", password: str = PASSWORD) -> TestClient:
    response = client.post(
        "/register",
        data={"email": email, "password": password, "password_repeat": password},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    return client


def login(client: TestClient, email: str = "owner@example.com", password: str = PASSWORD) -> TestClient:
    response = client.post(
        "/login", data={"email": email, "password": password}, follow_redirects=False
    )
    assert response.status_code == 303, response.text
    return client


def logout(client: TestClient) -> None:
    client.post("/logout", follow_redirects=False)


def create_survey(client: TestClient, title: str = "Оценка поставщика", description: str = "") -> int:
    response = client.post(
        "/surveys", data={"title": title, "description": description}, follow_redirects=False
    )
    assert response.status_code == 303, response.text
    location = response.headers["location"]
    return int(location.rstrip("/").split("/")[-1])


def add_question(
    client: TestClient,
    survey_id: int,
    text: str = "Оцените качество",
    kind: str = "single",
    options: list[str] | None = None,
) -> None:
    payload = {"text": text, "kind": kind, "options": "\n".join(options or [])}
    response = client.post(
        f"/surveys/{survey_id}/questions", data=payload, follow_redirects=False
    )
    assert response.status_code == 303, response.text


def publish(client: TestClient, survey_id: int) -> None:
    response = client.post(f"/surveys/{survey_id}/publish", follow_redirects=False)
    assert response.status_code == 303, response.text


def public_token(app, survey_id: int) -> str:
    """Токен берём из БД, а не из HTML: тест не должен зависеть от вёрстки."""
    from app.db.models import Survey

    session = app.state.session_factory()
    try:
        survey = session.get(Survey, survey_id)
        assert survey is not None
        return survey.public_token
    finally:
        session.close()


def build_ready_survey(app, client: TestClient, title: str = "Оценка поставщика") -> tuple[int, str]:
    """Опрос с тремя вопросами (один/несколько/текст), опубликован. Возвращает id и токен."""
    survey_id = create_survey(client, title=title)
    add_question(client, survey_id, "Оцените качество", "single", ["Отлично", "Хорошо", "Плохо"])
    add_question(client, survey_id, "Что стоит улучшить", "multiple", ["Сроки", "Цена", "Документы"])
    add_question(client, survey_id, "Комментарий", "text")
    publish(client, survey_id)
    return survey_id, public_token(app, survey_id)
