"""Конструктор опроса: создание, вопросы, публикация, права владельца."""

from __future__ import annotations

from tests.helpers import add_question, create_survey, publish, register


def test_create_survey_redirects_to_editor(auth_client) -> None:
    response = auth_client.post(
        "/surveys", data={"title": "Новый опрос", "description": "Описание"}, follow_redirects=False
    )
    assert response.status_code == 303
    page = auth_client.get(response.headers["location"])
    assert "Новый опрос" in page.text
    assert "черновик" in page.text


def test_create_survey_requires_title(auth_client) -> None:
    response = auth_client.post(
        "/surveys", data={"title": "   ", "description": ""}, follow_redirects=False
    )
    assert response.status_code == 422


def test_add_single_choice_question(auth_client) -> None:
    survey_id = create_survey(auth_client)
    add_question(auth_client, survey_id, "Оцените сроки", "single", ["Быстро", "Медленно"])
    page = auth_client.get(f"/surveys/{survey_id}")
    assert "Оцените сроки" in page.text
    assert "Быстро" in page.text


def test_add_text_question_with_options_is_rejected(auth_client) -> None:
    survey_id = create_survey(auth_client)
    add_question(auth_client, survey_id, "Комментарий", "text", ["Лишний вариант"])
    page = auth_client.get(f"/surveys/{survey_id}")
    assert "Комментарий" not in page.text
    assert "не должно быть вариантов" in page.text


def test_choice_question_requires_two_options(auth_client) -> None:
    survey_id = create_survey(auth_client)
    add_question(auth_client, survey_id, "Вопрос с единственным вариантом", "single", ["Единственный"])
    page = auth_client.get(f"/surveys/{survey_id}")
    assert "Вопрос с единственным вариантом" not in page.text
    assert "от 2 до 20" in page.text


def test_publish_without_questions_fails(auth_client) -> None:
    survey_id = create_survey(auth_client)
    publish(auth_client, survey_id)
    page = auth_client.get(f"/surveys/{survey_id}")
    assert "черновик" in page.text
    assert "нет ни одного вопроса" in page.text


def test_publish_sets_link(auth_client) -> None:
    survey_id = create_survey(auth_client)
    add_question(auth_client, survey_id, "Вопрос", "single", ["Да", "Нет"])
    publish(auth_client, survey_id)
    page = auth_client.get(f"/surveys/{survey_id}")
    assert "опубликован" in page.text
    assert "/s/" in page.text


def test_structure_is_locked_after_publish(auth_client, app) -> None:
    from app.db.models import Survey

    survey_id = create_survey(auth_client)
    add_question(auth_client, survey_id, "Вопрос", "single", ["Да", "Нет"])
    publish(auth_client, survey_id)

    session = app.state.session_factory()
    question_id = session.get(Survey, survey_id).questions[0].id
    session.close()

    response = auth_client.post(
        f"/surveys/{survey_id}/questions/{question_id}/delete", follow_redirects=True
    )
    assert "только в черновике" in response.text


def test_close_published_survey(auth_client) -> None:
    survey_id = create_survey(auth_client)
    add_question(auth_client, survey_id, "Вопрос", "single", ["Да", "Нет"])
    publish(auth_client, survey_id)
    auth_client.post(f"/surveys/{survey_id}/close", follow_redirects=False)
    page = auth_client.get(f"/surveys/{survey_id}")
    assert "закрыт" in page.text


def test_foreign_survey_forbidden(client, second_client) -> None:
    register(client, email="first@example.com")
    survey_id = create_survey(client)
    register(second_client, email="second@example.com")
    response = second_client.get(f"/surveys/{survey_id}")
    assert response.status_code == 403
    assert "другому аккаунту" in response.text


def test_unknown_survey_not_found(auth_client) -> None:
    response = auth_client.get("/surveys/9999")
    assert response.status_code == 404
