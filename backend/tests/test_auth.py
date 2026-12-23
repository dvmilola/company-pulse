from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _email() -> str:
    return f"user-{uuid4().hex}@example.com"


def test_register_login_and_me() -> None:
    email = _email()
    password = "correct-horse"

    created = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["user"]["email"] == email
    assert "password" not in body["user"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == email

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200
    assert logged_in.json()["user"]["email"] == email


def test_login_rejects_wrong_password() -> None:
    email = _email()
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse"},
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_refresh_rotates_token_and_logout_revokes_it() -> None:
    email = _email()
    created = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse"},
    )
    refresh_token = created.json()["refresh_token"]

    rotated = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]
    assert new_refresh != refresh_token

    reused = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert reused.status_code == 401

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_refresh},
    )
    assert logout.status_code == 204

    after_logout = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert after_logout.status_code == 401
