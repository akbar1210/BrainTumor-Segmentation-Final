
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db

from app.models.user import User
from app.models.segmentation_version import SegmentationVersion

from app.schemas.segmentation import (
    SegmentationCreate,
    SegmentationUpdate,
    SegmentationResponse,
    SegmentationDetailResponse,
)

from app.services.access_control import (
    require_mri_access,
    require_segmentation_access,
)

from app.services.segmentation_service import (
    create_segmentation,
    list_segmentation_results,
    read_mask_file,
    update_segmentation,
)

from app.services.storage_service import delete_object


router = APIRouter(
    prefix="/segmentation",
    tags=["Segmentation"],
)


@router.post(
    "/results",
    response_model=SegmentationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_result(
    payload: SegmentationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.result_type == "prediction":
        require_mri_access(
            db=db,
            user=current_user,
            image_id=payload.image_id,
            action="inference",
        )

        if payload.model_name == "manual":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Prediction tidak boleh menggunakan model manual.",
            )

    elif payload.result_type in {"manual", "edited"}:
        require_mri_access(
            db=db,
            user=current_user,
            image_id=payload.image_id,
            action="annotate",
        )

        if payload.model_name != "manual":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Anotasi manual harus menggunakan model_name 'manual'.",
            )

    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Jenis hasil segmentasi tidak valid.",
        )

    try:
        return create_segmentation(
            db=db,
            user=current_user,
            payload=payload,
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        ) from error

    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error


@router.get(
    "/image/{image_id}",
    response_model=list[SegmentationResponse],
)
def get_image_results(
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="read",
    )

    return list_segmentation_results(
        db=db,
        image_id=image_id,
    )


@router.get(
    "/results/{result_id}",
    response_model=SegmentationDetailResponse,
)
def get_result_detail(
    result_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = require_segmentation_access(
        db=db,
        user=current_user,
        result_id=result_id,
        action="read",
    )

    try:
        mask = read_mask_file(result.mask_path)

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    # Validasi data ORM menggunakan schema dasar.
    # SegmentationResponse tidak membutuhkan mask_png_base64.
    base_response = SegmentationResponse.model_validate(result)

    # Gabungkan seluruh field dasar dengan mask yang dibaca dari storage.
    response_data = base_response.model_dump()
    response_data["mask_png_base64"] = mask

    return SegmentationDetailResponse(**response_data)


@router.put(
    "/results/{result_id}",
    response_model=SegmentationResponse,
)
def edit_result(
    result_id: UUID,
    payload: SegmentationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = require_segmentation_access(
        db=db,
        user=current_user,
        result_id=result_id,
        action="annotate",
    )

    try:
        return update_segmentation(
            db=db,
            result=result,
            payload=payload,
            user=current_user,
        )

    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error


@router.delete("/results/{result_id}")
def delete_result(
    result_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a segmentation record and all of its stored mask versions.

    Admin, researcher, and examiner users have manage permission.
    Evaluation snapshots are retained because the evaluation FK uses SET NULL.
    """

    result = require_segmentation_access(
        db=db,
        user=current_user,
        result_id=result_id,
        action="manage",
    )

    try:
        versions = db.scalars(
            select(SegmentationVersion).where(
                SegmentationVersion.segmentation_result_id == result.id
            )
        ).all()

        # Kumpulkan path mask utama dan seluruh versi.
        all_mask_paths = [
            result.mask_path,
            *(version.mask_path for version in versions),
        ]

        mask_paths = {
            path for path in all_mask_paths if path
        }

        db.delete(result)
        db.commit()

    except Exception as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gagal menghapus data hasil segmentasi.",
        ) from error

    cleanup_failures = 0

    for mask_path in mask_paths:
        try:
            delete_object(mask_path)

        except Exception:
            cleanup_failures += 1

    return {
        "success": True,
        "storage_cleanup_warning": cleanup_failures > 0,
        "deleted_mask_objects": len(mask_paths) - cleanup_failures,
        "failed_mask_objects": cleanup_failures,
        "message": (
            "Data segmentasi berhasil dihapus."
            if cleanup_failures == 0
            else (
                "Data segmentasi berhasil dihapus, tetapi sebagian "
                "file mask perlu dibersihkan manual."
            )
        ),
    }
