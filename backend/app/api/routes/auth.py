
from datetime import datetime, timezone
import math

import jwt

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_current_user,
    oauth2_scheme,
)

from app.core.auth_security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_dummy_password,
    verify_password,
)

from app.core.config import settings
from app.db.session import get_db

from app.models.revoked_token import RevokedToken
from app.models.user import User

from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)


router = APIRouter()


# ============================================================
# AUTHENTICATION ERROR
# ============================================================

def authentication_error(
    detail: str = "Invalid or expired authentication token.",
) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


# ============================================================
# SHARED AUTHENTICATION
# ============================================================

def authenticate_user(
    email: str,
    password: str,
    db: Session,
) -> TokenResponse:

    email = email.strip().lower()

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if user is None:
        verify_dummy_password(password)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    password_valid = verify_password(
        password,
        user.password_hash,
    )

    if not password_valid or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        subject=str(user.id),
        role=user.role,
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
    )


# ============================================================
# REGISTER
# ============================================================

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"],
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
):

    if not settings.public_registration_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is disabled.",
        )

    email = str(payload.email).strip().lower()
    full_name = payload.full_name.strip()

    if len(full_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Nama lengkap minimal 2 karakter.",
        )

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(payload.password),
        role="examiner",
        is_active=True,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        ) from None

    except Exception:
        db.rollback()
        raise

    return user


# ============================================================
# LOGIN JSON - REACT FRONTEND
# ============================================================

@router.post(
    "/login",
    response_model=TokenResponse,
    tags=["Authentication"],
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):

    return authenticate_user(
        email=str(payload.email),
        password=payload.password,
        db=db,
    )


# ============================================================
# LOGIN OAUTH2 - SWAGGER AUTHORIZE
# ============================================================

@router.post(
    "/login/oauth2",
    response_model=TokenResponse,
    tags=["Authentication"],
    include_in_schema=False,
)
def login_oauth2(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):

    return authenticate_user(
        email=form_data.username,
        password=form_data.password,
        db=db,
    )


# ============================================================
# LOGOUT
# ============================================================

@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    tags=["Authentication"],
)
def logout(
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    # Validate JWT.

    try:
        payload = decode_access_token(token)

        if not isinstance(payload, dict):
            raise authentication_error()

        subject = payload.get("sub")
        token_id = payload.get("jti")
        expires_at_timestamp = payload.get("exp")

        if (
            not isinstance(subject, str)
            or subject != str(current_user.id)
        ):
            raise authentication_error()

        if (
            not isinstance(token_id, str)
            or not token_id.strip()
        ):
            raise authentication_error()

        if (
            isinstance(expires_at_timestamp, bool)
            or not isinstance(expires_at_timestamp, (int, float))
            or not math.isfinite(expires_at_timestamp)
        ):
            raise authentication_error()

        expires_at = datetime.fromtimestamp(
            expires_at_timestamp,
            tz=timezone.utc,
        )

        if expires_at <= datetime.now(timezone.utc):
            raise authentication_error()

    except HTTPException:
        raise

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        OverflowError,
        OSError,
    ):
        raise authentication_error() from None

    # Revoke token.

    revoked_token = RevokedToken(
        jti=token_id,
        user_id=current_user.id,
        expires_at=expires_at,
    )

    try:
        db.add(revoked_token)
        db.commit()

    except IntegrityError:
        db.rollback()

        existing_revocation = db.scalar(
            select(RevokedToken).where(
                RevokedToken.jti == token_id
            )
        )

        if existing_revocation is None:
            raise

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Successfully logged out.",
    }


# ============================================================
# CURRENT USER
# ============================================================

@router.get(
    "/me",
    response_model=UserResponse,
    tags=["Authentication"],
)
def get_me(
    current_user: User = Depends(get_current_user),
):
    return current_user
