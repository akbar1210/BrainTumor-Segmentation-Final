from collections.abc import Callable
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth_security import decode_access_token
from app.db.session import get_db
from app.models.revoked_token import RevokedToken
from app.models.user import User


oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login/oauth2"
)


def unauthorized_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_access_token(token)

        if not isinstance(payload, dict):
            raise unauthorized_error()

        subject = payload.get("sub")
        token_id = payload.get("jti")

        if (
            not isinstance(subject, str)
            or not subject.strip()
            or not isinstance(token_id, str)
            or not token_id.strip()
        ):
            raise unauthorized_error()

        user_id = UUID(subject)

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        KeyError,
    ):
        raise unauthorized_error() from None

    # Periksa apakah token sudah dicabut.
    revoked_token = db.scalar(
        select(RevokedToken.id).where(
            RevokedToken.jti == token_id
        )
    )

    if revoked_token is not None:
        raise unauthorized_error()

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise unauthorized_error()

    if user.role not in {
        "admin",
        "researcher",
        "examiner",
        "annotator",
        "viewer",
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User role is invalid.",
        )

    return user


def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator permission required.",
        )

    return current_user


def require_roles(*allowed_roles: str) -> Callable:
    normalized_roles = {
        role.strip().lower()
        for role in allowed_roles
        if isinstance(role, str) and role.strip()
    }

    def role_checker(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.role not in normalized_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )

        return current_user

    return role_checker
