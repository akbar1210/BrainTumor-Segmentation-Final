
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

from app.core.auth_security import (
    create_access_token,
    hash_password,
)

from app.db.session import get_db

from app.models.revoked_token import RevokedToken
from app.models.user import User


class AuthFakeDatabase:
    def __init__(self):
        self.users = {}
        self.revoked_tokens = {}
        self.pending = []
        self.closed = False

    def scalar(self, statement):
        description = str(statement).lower()
        parameters = statement.compile().params

        if "revoked_tokens" in description:
            token_id = next(
                (
                    value
                    for value in parameters.values()
                    if isinstance(value, str)
                    and len(value) == 36
                ),
                None,
            )

            if token_id:
                return self.revoked_tokens.get(token_id)

            return None

        if "users" in description:
            email = next(
                (
                    value
                    for value in parameters.values()
                    if isinstance(value, str)
                    and "@" in value
                ),
                None,
            )

            if email is not None:
                for user in self.users.values():
                    if user.email.lower() == email.lower():
                        return user

        return None

    def get(self, model, identity):
        if model is User:
            return self.users.get(str(identity))

        if model is RevokedToken:
            for token in self.revoked_tokens.values():
                if str(token.id) == str(identity):
                    return token

        return None

    def add(self, instance):
        self.pending.append(instance)

    def commit(self):
        for instance in self.pending:
            if isinstance(instance, RevokedToken):
                if instance.jti in self.revoked_tokens:
                    raise RuntimeError(
                        "Duplicate revoked token."
                    )

                self.revoked_tokens[instance.jti] = instance

            elif isinstance(instance, User):
                if instance.id is None:
                    from uuid import uuid4

                    instance.id = uuid4()

                self.users[str(instance.id)] = instance

        self.pending.clear()

    def refresh(self, instance):
        return None

    def rollback(self):
        self.pending.clear()

    def close(self):
        self.closed = True


@pytest.fixture
def auth_db():
    db = AuthFakeDatabase()

    user = User(
        id=None,
        email="auth-test@example.com",
        full_name="Authentication Test",
        password_hash=hash_password(
            "StrongTestPassword123!"
        ),
        role="researcher",
        is_active=True,
    )

    from uuid import uuid4

    user.id = uuid4()

    db.users[str(user.id)] = user

    return db


@pytest.fixture
def auth_client(auth_db, monkeypatch):
    # Test-only configuration.
    # Production settings are not modified.
    monkeypatch.setattr(
        settings,
        "public_registration_enabled",
        True,
    )

    # TestClient uses a local client IP.
    # Prevent Vercel proxy verification from rejecting test requests.
    monkeypatch.setattr(
        settings,
        "client_ip_source",
        "local",
    )

    def override_get_db():
        yield auth_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(
            app,
            raise_server_exceptions=True,
            client=("127.0.0.1", 50000),
        ) as client:
            yield client

    finally:
        app.dependency_overrides.clear()


def create_test_token(user):
    return create_access_token(
        subject=str(user.id),
        role=user.role,
    )


def bearer(token):
    return {
        "Authorization": f"Bearer {token}",
    }


def test_public_registration_creates_examiner_and_ignores_requested_role(
    auth_client,
    auth_db,
):
    response = auth_client.post(
        "/api/auth/register",
        json={
            "email": "new-examiner@example.com",
            "full_name": "New Examiner",
            "password": "StrongExaminerPassword123!",
            "role": "admin",
        },
    )

    assert response.status_code == 201

    body = response.json()

    assert body["role"] == "examiner"
    assert body["is_active"] is True

    created = next(
        user
        for user in auth_db.users.values()
        if user.email == "new-examiner@example.com"
    )

    assert created.role == "examiner"


def test_login_returns_valid_access_token(
    auth_client,
    auth_db,
):
    response = auth_client.post(
        "/api/auth/login",
        json={
            "email": "AUTH-TEST@example.com",
            "password": "StrongTestPassword123!",
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["token_type"].lower() == "bearer"
    assert isinstance(body["access_token"], str)
    assert len(body["access_token"]) > 20


def test_login_rejects_wrong_password(auth_client):
    response = auth_client.post(
        "/api/auth/login",
        json={
            "email": "auth-test@example.com",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401


def test_login_rejects_unknown_email(auth_client):
    response = auth_client.post(
        "/api/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "StrongTestPassword123!",
        },
    )

    assert response.status_code == 401


def test_me_accepts_valid_token(
    auth_client,
    auth_db,
):
    user = next(iter(auth_db.users.values()))
    token = create_test_token(user)

    response = auth_client.get(
        "/api/auth/me",
        headers=bearer(token),
    )

    assert response.status_code == 200
    assert response.json()["email"] == user.email
    assert response.json()["role"] == "researcher"


def test_me_rejects_missing_token(auth_client):
    response = auth_client.get("/api/auth/me")

    assert response.status_code == 401


def test_logout_revokes_token_and_me_rejects_it(
    auth_client,
    auth_db,
):
    user = next(iter(auth_db.users.values()))
    token = create_test_token(user)
    headers = bearer(token)

    me_before = auth_client.get(
        "/api/auth/me",
        headers=headers,
    )

    assert me_before.status_code == 200

    logout_response = auth_client.post(
        "/api/auth/logout",
        headers=headers,
    )

    assert logout_response.status_code == 200

    assert logout_response.json()["message"] == (
        "Successfully logged out."
    )

    assert len(auth_db.revoked_tokens) == 1

    me_after = auth_client.get(
        "/api/auth/me",
        headers=headers,
    )

    assert me_after.status_code == 401


def test_logout_rejects_missing_token(auth_client):
    response = auth_client.post("/api/auth/logout")

    assert response.status_code == 401


def test_logout_rejects_token_belonging_to_another_user(
    auth_client,
):
    from types import SimpleNamespace
    from uuid import uuid4

    another_user = SimpleNamespace(
        id=uuid4(),
        email="another@example.com",
        role="researcher",
        is_active=True,
    )

    token = create_test_token(another_user)

    response = auth_client.post(
        "/api/auth/logout",
        headers=bearer(token),
    )

    assert response.status_code == 401


def test_logout_rejects_already_revoked_token(
    auth_client,
    auth_db,
):
    user = next(iter(auth_db.users.values()))
    token = create_test_token(user)
    headers = bearer(token)

    first_response = auth_client.post(
        "/api/auth/logout",
        headers=headers,
    )

    assert first_response.status_code == 200

    second_response = auth_client.post(
        "/api/auth/logout",
        headers=headers,
    )

    assert second_response.status_code == 401
