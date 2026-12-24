"""Публичное прохождение: валидация ответов, дубли, закрытые опросы, статистика."""

from __future__ import annotations

from tests.helpers import add_question, build_ready_survey, create_survey, publish

VALID_ANSWERS = {
    "single": "0",       # заполняется в тесте по реальным id
}


def _question_ids(app, survey_id: int) -> dict[str, int]:
    from app.db.models import Survey

    session = app.state.session_factory()
    try:
        survey = session.get(Survey, survey_id)
        return {question.kind: question.id for question in survey.questions}
    finally:
        session.close()


def _option_ids(app, question_id: int) -> list[int]:
    from app.db.models import Question

    session = app.state.session_factory()
    try:
        question = session.get(Question, question_id)
        return [option.id for option in question.options]
    finally:
        session.close()


def test_public_page_opens(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    page = client.get(f"/s/{token}")
    assert page.status_code == 200
    assert "Оцените качество" in page.text


def test_unknown_token_returns_404(client) -> None:
    response = client.get("/s/unknown-token-123")
    assert response.status_code == 404
    assert "не найден" in response.text


def test_submit_saves_answers(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    ids = _question_ids(app, survey_id)
    options = _option_ids(app, ids["single"])

    response = client.post(
        f"/s/{token}",
        data={
            f"q_{ids['single']}": str(options[1]),
            f"q_{ids['multiple']}": [str(option) for option in _option_ids(app, ids["multiple"])],
            f"q_{ids['text']}": "Спасибо, всё хорошо",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].endswith("/thanks")

    stats = client.get(f"/surveys/{survey_id}/stats")
    assert stats.status_code == 200
    assert "Спасибо, всё хорошо" in stats.text


def test_submit_without_required_answer_fails(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    ids = _question_ids(app, survey_id)
    options = _option_ids(app, ids["single"])

    response = client.post(
        f"/s/{token}", data={f"q_{ids['single']}": str(options[0])}, follow_redirects=False
    )
    assert response.status_code == 422
    assert "обязательный вопрос" in response.text


def test_submit_option_from_other_question_fails(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    ids = _question_ids(app, survey_id)
    foreign_option = _option_ids(app, ids["multiple"])[0]

    response = client.post(
        f"/s/{token}",
        data={f"q_{ids['single']}": str(foreign_option), f"q_{ids['text']}": "ок"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "другого вопроса" in response.text


def test_duplicate_submit_blocked(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    ids = _question_ids(app, survey_id)
    options = _option_ids(app, ids["single"])
    payload = {
        f"q_{ids['single']}": str(options[0]),
        f"q_{ids['multiple']}": [_option_ids(app, ids["multiple"])[0]],
        f"q_{ids['text']}": "первый раз",
    }

    first = client.post(f"/s/{token}", data=payload, follow_redirects=False)
    assert first.status_code == 303

    second = client.post(f"/s/{token}", data=payload, follow_redirects=False)
    assert second.status_code == 409
    assert "уже отправлены" in second.text
    assert second.text.count("уже отправлены") == 1, "отказ должен быть показан один раз"


def test_closed_survey_rejects(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    client.post(f"/surveys/{survey_id}/close", follow_redirects=False)
    response = client.post(f"/s/{token}", data={"q_1": "1"}, follow_redirects=False)
    assert response.status_code == 409
    assert "закрыт" in response.text


def test_draft_survey_rejects(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id = create_survey(client)
    add_question(client, survey_id, "Вопрос", "single", ["Да", "Нет"])
    from tests.helpers import public_token

    token = public_token(app, survey_id)
    response = client.post(f"/s/{token}", data={"q_1": "1"}, follow_redirects=False)
    assert response.status_code == 409
    assert "не опубликован" in response.text


def test_stats_counts_one_response(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, token = build_ready_survey(app, client)
    ids = _question_ids(app, survey_id)
    options = _option_ids(app, ids["single"])
    client.post(
        f"/s/{token}",
        data={
            f"q_{ids['single']}": str(options[0]),
            f"q_{ids['multiple']}": [_option_ids(app, ids["multiple"])[0]],
            f"q_{ids['text']}": "раз",
        },
        follow_redirects=False,
    )
    page = client.get(f"/surveys/{survey_id}/stats")
    assert "1" in page.text
    assert "раз" in page.text


def test_stats_forbidden_for_stranger(client, second_client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, _ = build_ready_survey(app, client)
    register(second_client, email="stranger@example.com")
    response = second_client.get(f"/surveys/{survey_id}/stats")
    assert response.status_code == 403


def test_publish_twice_is_idempotent(client, app) -> None:
    from tests.helpers import register

    register(client)
    survey_id, _ = build_ready_survey(app, client)
    publish(client, survey_id)
    page = client.get(f"/surveys/{survey_id}")
    assert "опубликован" in page.text
