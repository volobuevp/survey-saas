"""Ошибки: страницы, конверт для API, request-id и запись трейсбека в лог."""

from __future__ import annotations

import pytest

from tests.helpers import build_ready_survey, register


def test_unknown_page_returns_html_404(client) -> None:
    response = client.get("/нет-такой-страницы")
    assert response.status_code == 404
    assert "Страница не найдена" in response.text
    assert "Код обращения:" in response.text
    assert response.headers.get("x-request-id")


def test_unknown_api_returns_json_404(client) -> None:
    response = client.get("/api/unknown-endpoint")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_error"
    assert body["request_id"]


def test_500_hides_traceback_and_logs(settings, app, auth_client, monkeypatch) -> None:
    survey_id, _ = build_ready_survey(app, auth_client)

    def boom(session, survey):
        raise RuntimeError("специально сломанный агрегат")

    monkeypatch.setattr("app.services.stats.survey_stats", boom)

    response = auth_client.get(f"/surveys/{survey_id}/stats")
    assert response.status_code == 500
    assert "Traceback" not in response.text
    assert "Внутренняя ошибка" in response.text

    error_log = settings.log_dir / "errors.log"
    assert error_log.exists()
    assert "специально сломанный агрегат" in error_log.read_text(encoding="utf-8")


def test_500_for_api_returns_json(settings, app, auth_client, monkeypatch) -> None:
    survey_id, _ = build_ready_survey(app, auth_client)
    monkeypatch.setattr(
        "app.services.stats.survey_stats",
        lambda session, survey: (_ for _ in ()).throw(RuntimeError("сбой статистики")),
    )
    response = auth_client.get(f"/api/surveys/{survey_id}/stats")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "Traceback" not in response.text


def test_validation_error_html_page(client) -> None:
    response = client.post(
        "/register",
        data={"email": "bad", "password": "12345678", "password_repeat": "12345678"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "email" in response.text.lower() or "формат" in response.text.lower()


def test_dynamic_pages_are_not_cached(auth_client) -> None:
    page = auth_client.get("/dashboard")
    assert page.headers["cache-control"].startswith("no-store")

    api = auth_client.get("/api/surveys")
    assert api.headers["cache-control"] == "no-store"


def test_static_files_may_be_cached(client) -> None:
    static = client.get("/static/style.css")
    assert static.status_code == 200
    assert "no-store" not in static.headers.get("cache-control", "")


def test_request_id_header_present_on_success(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("x-request-id")


@pytest.mark.parametrize("path", ["/api/surveys", "/api/surveys/1", "/api/surveys/1/stats"])
def test_api_requires_auth_everywhere(client, path) -> None:
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"
