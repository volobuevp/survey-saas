"""Авторизация, сессии и защита редиректов."""

from __future__ import annotations

from tests.helpers import PASSWORD, login, logout, register


def test_dashboard_redirects_anonymous_to_login(client) -> None:
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login")


def test_register_creates_session(auth_client) -> None:
    page = auth_client.get("/dashboard")
    assert page.status_code == 200
    assert "Мои опросы" in page.text


def test_register_duplicate_email(client) -> None:
    register(client)
    logout(client)
    second = client.post(
        "/register",
        data={"email": "owner@example.com", "password": PASSWORD, "password_repeat": PASSWORD},
        follow_redirects=False,
    )
    assert second.status_code == 409
    assert "уже зарегистрирован" in second.text


def test_register_short_password(client) -> None:
    response = client.post(
        "/register",
        data={"email": "short@example.com", "password": "123", "password_repeat": "123"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "Пароль короче" in response.text or "символов" in response.text


def test_register_password_mismatch(client) -> None:
    response = client.post(
        "/register",
        data={"email": "mismatch@example.com", "password": PASSWORD, "password_repeat": "other12345"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "не совпадают" in response.text


def test_register_invalid_email(client) -> None:
    response = client.post(
        "/register",
        data={"email": "not-an-email", "password": PASSWORD, "password_repeat": PASSWORD},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "email" in response.text.lower()


def test_login_wrong_password(client) -> None:
    register(client)
    logout(client)
    response = client.post(
        "/login", data={"email": "owner@example.com", "password": "wrong-pass"}, follow_redirects=False
    )
    assert response.status_code == 401
    assert "Неверный email или пароль" in response.text


def test_login_unknown_user_same_message(client) -> None:
    response = client.post(
        "/login", data={"email": "ghost@example.com", "password": PASSWORD}, follow_redirects=False
    )
    assert response.status_code == 401
    assert "Неверный email или пароль" in response.text


def test_login_next_url_is_validated(client) -> None:
    register(client)
    logout(client)
    response = client.post(
        "/login",
        data={"email": "owner@example.com", "password": PASSWORD, "next": "//evil.example.com"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"


def test_logout_clears_session(auth_client) -> None:
    logout(auth_client)
    response = auth_client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303


def test_tampered_session_cookie_is_anonymous(auth_client, second_client) -> None:
    token = auth_client.cookies.get("session")
    assert token

    # Свежий клиент без cookie-jar: подсовываем испорченную куку заголовком.
    response = second_client.get(
        "/dashboard", headers={"Cookie": f"session={token}x"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login")


def test_session_cookie_flags(auth_client) -> None:
    # Перелогиниваемся, чтобы поймать сам Set-Cookie.
    logout(auth_client)
    response = auth_client.post(
        "/login", data={"email": "owner@example.com", "password": PASSWORD}, follow_redirects=False
    )
    set_cookie = response.headers.get("set-cookie", "")
    assert "httponly" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()
