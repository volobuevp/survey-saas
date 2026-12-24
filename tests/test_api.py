"""JSON API: контракт, авторизация, публичная отправка ответов."""

from __future__ import annotations

from tests.helpers import build_ready_survey, register

SURVEY_BODY = {
    "title": "NPS опрос",
    "description": "Оценка клиентов",
    "questions": [
        {"text": "Насколько вероятно, что порекомендуете?", "kind": "single", "options": [
            {"text": "Высоко"}, {"text": "Средне"}, {"text": "Низко"}]},
        {"text": "Что улучшить?", "kind": "text"},
    ],
}


def test_create_survey_requires_auth(client) -> None:
    response = client.post("/api/surveys", json=SURVEY_BODY)
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "auth_required"
    assert body["request_id"]


def test_create_survey_via_api(auth_client) -> None:
    response = auth_client.post("/api/surveys", json=SURVEY_BODY)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert len(body["questions"]) == 2
    assert response.headers.get("x-request-id")


def test_create_survey_validation_error(auth_client) -> None:
    bad = {**SURVEY_BODY, "title": ""}
    response = auth_client.post("/api/surveys", json=bad)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_create_survey_text_question_with_options(auth_client) -> None:
    bad = {
        "title": "Плохой",
        "questions": [{"text": "Текст", "kind": "text", "options": [{"text": "Лишний"}]}],
    }
    response = auth_client.post("/api/surveys", json=bad)
    assert response.status_code == 422


def test_list_surveys(auth_client) -> None:
    auth_client.post("/api/surveys", json=SURVEY_BODY)
    response = auth_client.get("/api/surveys")
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["title"] == "NPS опрос"


def test_foreign_survey_returns_403(client, second_client) -> None:
    register(client, email="api-first@example.com")
    survey_id = client.post("/api/surveys", json=SURVEY_BODY).json()["id"]
    register(second_client, email="api-second@example.com")
    response = second_client.get(f"/api/surveys/{survey_id}")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_api_publish_and_stats(auth_client) -> None:
    created = auth_client.post("/api/surveys", json=SURVEY_BODY).json()
    publish = auth_client.post(f"/api/surveys/{created['id']}/publish")
    assert publish.status_code == 200
    assert publish.json()["status"] == "published"

    stats = auth_client.get(f"/api/surveys/{created['id']}/stats")
    assert stats.status_code == 200
    assert stats.json()["total_responses"] == 0


def test_public_submit_via_api(client, app) -> None:
    register(client)
    survey_id, token = build_ready_survey(app, client)

    from app.db.models import Survey

    session = app.state.session_factory()
    survey = session.get(Survey, survey_id)
    questions = {question.kind: question for question in survey.questions}
    option_id = questions["single"].options[0].id
    payload = {
        "answers": [
            {"question_id": questions["single"].id, "option_ids": [option_id]},
            {"question_id": questions["multiple"].id, "option_ids": [questions["multiple"].options[0].id]},
            {"question_id": questions["text"].id, "text": "Хорошо"},
        ]
    }
    session.close()

    first = client.post(f"/api/s/{token}/responses", json=payload)
    assert first.status_code == 201
    assert first.json()["submission_id"] > 0

    second = client.post(f"/api/s/{token}/responses", json=payload)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"


def test_public_submit_missing_required(client, app) -> None:
    register(client)
    survey_id, token = build_ready_survey(app, client)
    response = client.post(f"/api/s/{token}/responses", json={"answers": [
        {"question_id": 999, "text": "не тот вопрос"}
    ]})
    assert response.status_code == 422


def test_api_unknown_survey(auth_client) -> None:
    response = auth_client.get("/api/surveys/9999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_api_invalid_json_body(auth_client) -> None:
    response = auth_client.post(
        "/api/surveys", content="{не json".encode("utf-8"), headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
