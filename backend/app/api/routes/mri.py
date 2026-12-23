from uuid import UUID
import io

import numpy as np
from PIL import Image, UnidentifiedImageError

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
from app.services.audit_log_service import record_activity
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


def prepare_mri_preview(
    content: bytes,
    mime_type: str,
) -> tuple[bytes, str]:
    """Prepare supported MRI raster formats for browser preview.

    PNG, JPEG, WEBP and BMP are browser-displayable and are streamed
    unchanged. TIFF is converted to PNG because browser TIFF support is
    inconsistent. Sixteen/32-bit grayscale TIFF data is normalized for
    display while the original stored MRI remains unchanged.
    """

    allowed_mime_types = {
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/bmp",
        "image/tiff",
    }

    if mime_type not in allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported MRI media type.",
        )

    if mime_type != "image/tiff":
        return content, mime_type

    try:
        with Image.open(io.BytesIO(content)) as source:
            source.load()

            if source.mode in {"I", "I;16", "I;16B", "I;16L"}:
                pixels = np.asarray(source).astype(np.float32)
                minimum = float(np.min(pixels))
                maximum = float(np.max(pixels))

                if maximum > minimum:
                    pixels = (pixels - minimum) * (255.0 / (maximum - minimum))
                else:
                    pixels = np.zeros_like(pixels)

                preview = Image.fromarray(
                    np.clip(pixels, 0, 255).astype(np.uint8),
                    mode="L",
                )
            else:
                preview = source.convert("RGB")

            output = io.BytesIO()
            preview.save(output, format="PNG")
            return output.getvalue(), "image/png"

    except (UnidentifiedImageError, OSError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MRI preview tidak dapat diproses dari storage.",
        ) from None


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
        record_activity(
            db,
            actor_id=current_user.id,
            action="mri.uploaded",
            entity_type="mri_image",
            entity_id=mri.id,
            description="Pengguna mengunggah file MRI.",
            details={
                "patient_id": str(patient_id),
                "file_size": mri.file_size,
                "mime_type": mri.mime_type,
                "width": mri.width,
                "height": mri.height,
            },
        )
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

    content, preview_mime_type = prepare_mri_preview(
        content,
        mri.mime_type,
    )

    return Response(
        content=content,
        media_type=preview_mime_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Content-Disposition": "inline",
        },
    )
