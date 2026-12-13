
from types import SimpleNamespace
from uuid import UUID

import jwt
import pytest

from fastapi import HTTPException

import app.api.dependencies as dependencies


TEST_USER_ID = UUID(
    "00000000-0000-0000-0000-000000000001"
)

REVOKED_TOKEN_ID = UUID(
    "00000000-0000-0000-0000-000000000002"
)


class FakeDatabase:
    def __init__(
        self,
        user=None,
        revoked_token=None,
    ):
        self.user = user
        self.revoked_token = revoked_token

    def get(self, model, identity):
        if identity == TEST_USER_ID:
            return self.user

        return None

    def scalar(self, statement):
        return self.revoked_token


def create_user(
    role="researcher",
    is_active=True,
):
    return SimpleNamespace(
        id=TEST_USER_ID,
        email="researcher@example.com",
        role=role,
        is_active=is_active,
    )


def mock_decode(monkeypatch, payload):
    monkeypatch.setattr(
        dependencies,
        "decode_access_token",
        lambda token: payload,
    )


def valid_payload():
    return {
        "sub": str(TEST_USER_ID),
        "jti": "test-token-id",
        "role": "researcher",
    }


def test_get_current_user_returns_database_user(monkeypatch):
    user = create_user(role="admin")
    db = FakeDatabase(user=user)

    payload = valid_payload()
    payload["role"] = "viewer"

    mock_decode(monkeypatch, payload)

    result = dependencies.get_current_user(
        token="test-token",
        db=db,
    )

    assert result is user
    assert result.role == "admin"


def test_get_current_user_accepts_non_revoked_token(monkeypatch):
    user = create_user()
    db = FakeDatabase(user=user, revoked_token=None)

    mock_decode(monkeypatch, valid_payload())

    result = dependencies.get_current_user(
        token="test-token",
        db=db,
    )

    assert result is user


def test_get_current_user_rejects_revoked_token(monkeypatch):
    user = create_user()

    db = FakeDatabase(
        user=user,
        revoked_token=REVOKED_TOKEN_ID,
    )

    mock_decode(monkeypatch, valid_payload())

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="test-token",
            db=db,
        )

    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"] == "Bearer"


def test_get_current_user_rejects_missing_user(monkeypatch):
    mock_decode(monkeypatch, valid_payload())

    db = FakeDatabase(user=None)

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="test-token",
            db=db,
        )

    assert exc.value.status_code == 401


def test_get_current_user_rejects_inactive_user(monkeypatch):
    mock_decode(monkeypatch, valid_payload())

    db = FakeDatabase(
        user=create_user(is_active=False)
    )

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="test-token",
            db=db,
        )

    assert exc.value.status_code == 401


def test_get_current_user_rejects_invalid_role(monkeypatch):
    mock_decode(monkeypatch, valid_payload())

    db = FakeDatabase(
        user=create_user(role="superuser")
    )

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="test-token",
            db=db,
        )

    assert exc.value.status_code == 403


def test_get_current_user_rejects_invalid_uuid(monkeypatch):
    payload = valid_payload()
    payload["sub"] = "not-a-valid-uuid"

    mock_decode(monkeypatch, payload)

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="test-token",
            db=FakeDatabase(),
        )

    assert exc.value.status_code == 401


def test_get_current_user_rejects_missing_jti(monkeypatch):
    payload = valid_payload()
    payload.pop("jti")

    mock_decode(monkeypatch, payload)

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="test-token",
            db=FakeDatabase(),
        )

    assert exc.value.status_code == 401


def test_get_current_user_rejects_invalid_token(monkeypatch):
    def raise_invalid_token(token):
        raise jwt.InvalidTokenError("Invalid token")

    monkeypatch.setattr(
        dependencies,
        "decode_access_token",
        raise_invalid_token,
    )

    with pytest.raises(HTTPException) as exc:
        dependencies.get_current_user(
            token="invalid-token",
            db=FakeDatabase(),
        )

    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"] == "Bearer"
