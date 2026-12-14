
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.auth_security import (
    decode_access_token,
    hash_password,
    verify_password,
)
from app.core.config import settings


def create_test_token(
    overrides=None,
    remove_claims=None,
    algorithm=None,
    secret_key=None,
):
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "00000000-0000-0000-0000-000000000001",
        "role": "researcher",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=5),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "jti": "test-token-id",
    }

    if overrides:
        payload.update(overrides)

    if remove_claims:
        for claim in remove_claims:
            payload.pop(claim, None)

    return jwt.encode(
        payload,
        secret_key or settings.jwt_secret_key,
        algorithm=algorithm or settings.jwt_algorithm,
    )


def test_password_hash_and_verify():
    password = "Strong-Test-Password-2026!"

    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong-password", hashed)


def test_wrong_issuer_is_rejected():
    token = create_test_token(
        overrides={"iss": "untrusted-issuer"}
    )

    with pytest.raises(jwt.InvalidIssuerError):
        decode_access_token(token)


def test_wrong_audience_is_rejected():
    token = create_test_token(
        overrides={"aud": "untrusted-client"}
    )

    with pytest.raises(jwt.InvalidAudienceError):
        decode_access_token(token)


def test_wrong_algorithm_is_rejected():
    token = create_test_token(
        algorithm="HS384",
        secret_key="x" * 48,
    )

    with pytest.raises(jwt.InvalidAlgorithmError):
        decode_access_token(token)


def test_missing_issuer_is_rejected():
    token = create_test_token(
        remove_claims=["iss"]
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)


def test_missing_audience_is_rejected():
    token = create_test_token(
        remove_claims=["aud"]
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)


def test_missing_expiration_is_rejected():
    token = create_test_token(
        remove_claims=["exp"]
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)


def test_expired_token_is_rejected():
    token = create_test_token(
        overrides={
            "exp": datetime.now(timezone.utc) - timedelta(minutes=5)
        }
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)
