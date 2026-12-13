
from app.core.auth_security import (
    hash_password as hash_password,
    verify_password as verify_password,
    decode_access_token as decode_access_token,
    create_access_token as _create_access_token,
)


def create_access_token(
    subject: str,
    role: str = "researcher",
) -> str:
    return _create_access_token(
        subject=subject,
        role=role,
    )


__all__ = [
    "hash_password",
    "verify_password",
    "decode_access_token",
    "create_access_token",
]
