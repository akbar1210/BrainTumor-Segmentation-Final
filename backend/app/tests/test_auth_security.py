
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.auth_security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.core.config import settings


def create_test_token(
    overrides=None,
    remove_claims=None,
    algorithm=None,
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
        settings.jwt_secret_key,
        algorithm=algorithm or settings.jwt_algorithm,
    )


def test_password_hash_and_verify():
    password = "Strong-Test-Password-2026!"

    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_contains_required_claims():
    token = create_access_token(
        subject="00000000-0000-0000-0000-000000000001",
        role="researcher",
    )

    payload = decode_access_token(token)

    assert payload["sub"] == (
        "00000000-0000-0000-0000-000000000001"
    )
    assert payload["role"] == "researcher"
    assert payload["iss"] == settings.jwt_issuer
    assert payload["aud"] == settings.jwt_audience
    assert payload["jti"]


def test_access_tokens_have_unique_jti():
    first = create_access_token(
        subject="00000000-0000-0000-0000-000000000001",
        role="researcher",
    )

    second = create_access_token(
        subject="00000000-0000-0000-0000-000000000001",
        role="researcher",
    )

    assert decode_access_token(first)["jti"] != (
        decode_access_token(second)["jti"]
    )


def test_invalid_token_is_rejected():
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("invalid.token.value")


def test_tampered_token_is_rejected():
    token = create_access_token(
        subject="00000000-0000-0000-0000-000000000001",
        role="researcher",
    )

    tampered_token = token[:-5] + "abcde"

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered_token)


def test_expired_token_is_rejected():
    token = create_test_token(
        overrides={
            "exp": datetime.now(timezone.utc)
            - timedelta(minutes=1)
        }
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_missing_required_jti_is_rejected():
    token = create_test_token(
        remove_claims=["jti"]
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)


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
        algorithm="HS384"
    )

    with pytest.raises(jwt.InvalidAlgorithmError):
        decode_access_token(token)
