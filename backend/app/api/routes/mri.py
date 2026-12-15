from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.mri_image import MRIImage
from app.models.user import User
from app.schemas.mri import (
    MRIImageListResponse,
    MRIImageResponse,
)
from app.services.access_control import (
    require_mri_access,
    require_patient_access,
)
from app.services.mri_service import validate_and_store_mri
from app.services.mri_storage_backend import (
    delete_stored_mri,
    is_blomp_path,
    is_local_storage_path,
    read_mri_bytes,
)


router = APIRouter(
    prefix="/mri",
    tags=["MRI"],
)


def cleanup_stored_mri(file_path: str) -> None:
    """Menghapus file MRI dari backend storage yang didukung."""

    if not (
        is_blomp_path(file_path)
        or is_local_storage_path(file_path)
    ):
        raise ValueError(
            "MRI cleanup hanya mendukung URI storage yang valid."
        )

    delete_stored_mri(file_path)


@router.post(
    "/upload",
    response_model=MRIImageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_mri(
    patient_id: UUID = Form(...),
    slice_number: int = Form(1),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Upload MRI ke storage backend dikonfigurasi dan simpan metadata ke Neon.

    Alur:
        1. Validasi nomor slice.
        2. Periksa hak akses pasien.
        3. Validasi dan simpan file ke local storage atau Blomp.
        4. Pastikan hasil upload berupa URI storage yang valid.
        5. Simpan metadata dan pembuat ke Neon.
        6. Commit transaksi.
    """

    if slice_number < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nomor slice minimal 1.",
        )

    require_patient_access(
        db=db,
        user=current_user,
        patient_id=patient_id,
        action="manage",
    )

    stored = None
    committed = False

    try:
        stored = await validate_and_store_mri(file)

        file_path = stored.get("file_path")

        if not file_path or not (
            is_blomp_path(file_path)
            or is_local_storage_path(file_path)
        ):
            raise RuntimeError(
                "Upload MRI tidak menghasilkan URI storage yang valid."
            )

        # Set trusted ownership fields explicitly. These values override
        # any same-named keys returned by the storage service.
        mri_data = {
            **stored,
            "patient_id": patient_id,
            "slice_number": slice_number,
            "created_by_id": current_user.id,
        }
        mri = MRIImage(**mri_data)

        db.add(mri)
        db.commit()

        committed = True

        db.refresh(mri)

        return mri

    except Exception:
        db.rollback()

        if stored is not None and not committed:
            file_path = stored.get("file_path")

            if file_path and (
                is_blomp_path(file_path)
                or is_local_storage_path(file_path)
            ):
                try:
                    cleanup_stored_mri(file_path)
                except Exception:
                    # Pertahankan exception utama.
                    pass

        raise

    finally:
        await file.close()


@router.get(
    "/patient/{patient_id}",
    response_model=MRIImageListResponse,
)
def list_patient_mri(
    patient_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mengambil daftar MRI milik pasien.
    """

    require_patient_access(
        db=db,
        user=current_user,
        patient_id=patient_id,
        action="read",
    )

    items = db.scalars(
        select(MRIImage)
        .where(
            MRIImage.patient_id == patient_id,
        )
        .order_by(
            MRIImage.slice_number.asc(),
        )
    ).all()

    return {
        "items": items,
        "total": len(items),
    }


@router.get("/{image_id}/preview")
def preview_mri(
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mengambil preview MRI dari backend storage privat.
    """

    mri = require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="read",
    )

    if not (
        is_blomp_path(mri.file_path)
        or is_local_storage_path(mri.file_path)
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Lokasi MRI tidak menggunakan URI storage yang didukung.",
        )

    allowed_mime_types = {
        "image/png",
        "image/jpeg",
    }

    if mri.mime_type not in allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported MRI media type.",
        )

    try:
        content = read_mri_bytes(mri.file_path)

    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MRI file not found in configured storage.",
        ) from None

    except (RuntimeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MRI storage sedang tidak dapat diakses.",
        ) from None

    return Response(
        content=content,
        media_type=mri.mime_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Content-Disposition": "inline",
        },
    )
