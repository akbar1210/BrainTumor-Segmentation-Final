
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.auth_security import (
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.profile import (
    ChangePasswordRequest,
    ProfileActivityResponse,
    ProfileResponse,
    ProfileUpdateRequest,
)


router = APIRouter(
    tags=["Profile"],
)


# ============================================================
# GET MY PROFILE
# GET /api/profile/me
# ============================================================

@router.get(
    "/me",
    response_model=ProfileResponse,
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user


# ============================================================
# UPDATE MY PROFILE
# PATCH /api/profile/me
# ============================================================

@router.patch(
    "/me",
    response_model=ProfileResponse,
)
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    new_name = payload.full_name.strip()

    if new_name == current_user.full_name:
        return current_user

    old_name = current_user.full_name

    try:
        current_user.full_name = new_name

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="profile.updated",
                entity_type="user",
                entity_id=str(current_user.id),
                description=(
                    "Pengguna memperbarui informasi profil."
                ),
                details={
                    "field": "full_name",
                    "old_value": old_name,
                    "new_value": new_name,
                },
            )
        )

        db.commit()
        db.refresh(current_user)

    except Exception:
        db.rollback()
        raise

    return current_user


# ============================================================
# CHANGE MY PASSWORD
# POST /api/profile/change-password
# ============================================================

@router.post(
    "/change-password",
    status_code=status.HTTP_200_OK,
)
def change_my_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    password_valid = verify_password(
        payload.current_password,
        current_user.password_hash,
    )

    if not password_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password saat ini tidak benar.",
        )

    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Password baru harus berbeda "
                "dari password saat ini."
            ),
        )

    try:
        current_user.password_hash = hash_password(
            payload.new_password
        )

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="profile.password_changed",
                entity_type="user",
                entity_id=str(current_user.id),
                description=(
                    "Pengguna mengubah password akunnya."
                ),
                details=None,
            )
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Password berhasil diperbarui."
    }


# ============================================================
# MY RECENT ACTIVITIES
# GET /api/profile/activity
# ============================================================

@router.get(
    "/activity",
    response_model=list[ProfileActivityResponse],
)
def get_my_activities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    activities = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.actor_id == current_user.id
        )
        .order_by(
            AuditLog.created_at.desc()
        )
        .limit(10)
    ).all()

    return list(activities)
