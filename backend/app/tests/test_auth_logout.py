
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.api.routes import auth


TEST_USER_ID = UUID(
    "00000000-0000-0000-0000-000000000001"
)

TEST_TOKEN_ID = "test-logout-token-001"


class FakeDatabase:
    def __init__(
        self,
        commit_error=None,
        existing_revocation=None,
    ):
        self.added = []
        self.commit_called = False
        self.rollback_called = False
        self.commit_error = commit_error
        self.existing_revocation = existing_revocation
        self.scalar_called = False

    def add(self, instance):
        self.added.append(instance)

    def commit(self):
        self.commit_called = True

        if self.commit_error:
            raise self.commit_error

    def rollback(self):
        self.rollback_called = True

    def scalar(self, statement):
        self.scalar_called = True
        return self.existing_revocation


@pytest.fixture
def current_user():
    return SimpleNamespace(
        id=TEST_USER_ID,
        role="researcher",
        is_active=True,
    )


@pytest.fixture
def valid_payload():
    return {
        "sub": str(TEST_USER_ID),
        "jti": TEST_TOKEN_ID,
        "exp": (
            datetime.now(timezone.utc)
            + timedelta(minutes=10)
        ).timestamp(),
    }


def test_logout_revokes_valid_token(
    monkeypatch,
    current_user,
    valid_payload,
):
    db = FakeDatabase()

    monkeypatch.setattr(
        auth,
        "decode_access_token",
        lambda token: valid_payload,
    )

    result = auth.logout(
        token="valid-test-token",
        current_user=current_user,
        db=db,
    )

    assert result == {
        "message": "Successfully logged out."
    }

    assert db.commit_called
    assert not db.rollback_called
    assert len(db.added) == 1

    revoked = db.added[0]

    assert revoked.jti == TEST_TOKEN_ID
    assert revoked.user_id == TEST_USER_ID
    assert revoked.expires_at > datetime.now(timezone.utc)


def test_logout_rejects_invalid_token(
    monkeypatch,
    current_user,
):
    db = FakeDatabase()

    def raise_invalid_token(token):
        raise jwt.InvalidTokenError()

    monkeypatch.setattr(
        auth,
        "decode_access_token",
        raise_invalid_token,
    )

    with pytest.raises(HTTPException) as exc:
        auth.logout(
            token="invalid-token",
            current_user=current_user,
            db=db,
        )

    assert exc.value.status_code == 401
    assert not db.commit_called
    assert not db.added


@pytest.mark.parametrize(
    "invalid_payload",
    [
        # Expired token.
        {
            "jti": TEST_TOKEN_ID,
            "exp": (
                datetime.now(timezone.utc)
                - timedelta(minutes=5)
            ).timestamp(),
        },

        # Empty jti.
        {
            "jti": "",
            "exp": (
                datetime.now(timezone.utc)
                + timedelta(minutes=10)
            ).timestamp(),
        },

        # Missing exp.
        {
            "jti": TEST_TOKEN_ID,
        },

        # Invalid exp type.
        {
            "jti": TEST_TOKEN_ID,
            "exp": "invalid-expiration",
        },
    ],
)
def test_logout_rejects_invalid_claims(
    monkeypatch,
    current_user,
    invalid_payload,
):
    db = FakeDatabase()

    monkeypatch.setattr(
        auth,
        "decode_access_token",
        lambda token: invalid_payload,
    )

    with pytest.raises(HTTPException) as exc:
        auth.logout(
            token="test-token",
            current_user=current_user,
            db=db,
        )

    assert exc.value.status_code == 401
    assert not db.commit_called
    assert not db.added


def test_logout_handles_duplicate_revocation(
    monkeypatch,
    current_user,
    valid_payload,
):
    existing_revocation = SimpleNamespace(
        jti=TEST_TOKEN_ID,
        user_id=TEST_USER_ID,
    )

    db = FakeDatabase(
        commit_error=IntegrityError(
            "INSERT",
            {},
            Exception("Duplicate jti"),
        ),
        existing_revocation=existing_revocation,
    )

    monkeypatch.setattr(
        auth,
        "decode_access_token",
        lambda token: valid_payload,
    )

    result = auth.logout(
        token="valid-test-token",
        current_user=current_user,
        db=db,
    )

    assert result == {
        "message": "Successfully logged out."
    }

    assert db.commit_called
    assert db.rollback_called
    assert db.scalar_called


def test_logout_rejects_unrelated_integrity_error(
    monkeypatch,
    current_user,
    valid_payload,
):
    db = FakeDatabase(
        commit_error=IntegrityError(
            "INSERT",
            {},
            Exception("Unrelated constraint violation"),
        ),
        existing_revocation=None,
    )

    monkeypatch.setattr(
        auth,
        "decode_access_token",
        lambda token: valid_payload,
    )

    with pytest.raises(IntegrityError):
        auth.logout(
            token="valid-test-token",
            current_user=current_user,
            db=db,
        )

    assert db.commit_called
    assert db.rollback_called
    assert db.scalar_called


def test_logout_rolls_back_on_database_error(
    monkeypatch,
    current_user,
    valid_payload,
):
    db = FakeDatabase(
        commit_error=RuntimeError("Database unavailable")
    )

    monkeypatch.setattr(
        auth,
        "decode_access_token",
        lambda token: valid_payload,
    )

    with pytest.raises(RuntimeError):
        auth.logout(
            token="valid-test-token",
            current_user=current_user,
            db=db,
        )

    assert db.commit_called
    assert db.rollback_called
