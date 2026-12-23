import hashlib
import io
import logging
import re
import uuid
import warnings

from pathlib import Path

from PIL import (
    Image,
    UnidentifiedImageError,
)

from fastapi import (
    HTTPException,
    UploadFile,
    status,
)

from app.core.config import settings

from app.services.mri_storage_backend import (
    store_mri_bytes,
)

logger = logging.getLogger(__name__)


# ============================================================
# SUPPORTED IMAGE FORMATS
# ============================================================

ALLOWED_FORMATS = {
    "PNG": {"mime_type": "image/png", "extension": ".png"},
    "JPEG": {"mime_type": "image/jpeg", "extension": ".jpg"},
    "WEBP": {"mime_type": "image/webp", "extension": ".webp"},
    "BMP": {"mime_type": "image/bmp", "extension": ".bmp"},
    "TIFF": {"mime_type": "image/tiff", "extension": ".tiff"},
}


# ============================================================
# FILENAME SANITIZATION
# ============================================================

def sanitize_original_filename(
    filename: str | None,
) -> str:
    """
    Membersihkan nama file asli yang diunggah pengguna.

    Nama ini hanya digunakan sebagai metadata,
    bukan sebagai nama object storage.
    """

    raw_name = Path(
        filename or "mri_image"
    ).name

    raw_name = re.sub(
        r"[\x00-\x1f\x7f]",
        "",
        raw_name,
    )

    raw_name = (
        raw_name
        .replace("/", "_")
        .replace("\\", "_")
    )

    raw_name = raw_name.strip(" .")

    if not raw_name:
        raw_name = "mri_image"

    return raw_name[:255]


# ============================================================
# IMAGE CONTENT VALIDATION
# ============================================================

def validate_image_content(
    content: bytes,
) -> tuple[str, int, int]:
    """
    Memvalidasi format, dimensi, dan integritas gambar MRI.

    Format yang didukung:
        - PNG, JPEG, WEBP, BMP, TIFF

    Tidak menyimpan file ke disk.

    Returns:
        (image_format, width, height)
    """

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File MRI kosong.",
        )

    try:

        with warnings.catch_warnings():

            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            # ------------------------------------------------
            # 1. Inspect image metadata
            # ------------------------------------------------

            with Image.open(
                io.BytesIO(content)
            ) as image:

                image_format = image.format

                if image_format not in ALLOWED_FORMATS:

                    raise HTTPException(
                        status_code=(
                            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
                        ),
                        detail=(
                            "Format yang didukung: "
                            "PNG, JPG/JPEG, WEBP, BMP, TIFF."
                        ),
                    )

                width, height = image.size

                if width < 32 or height < 32:

                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Resolusi gambar terlalu kecil.",
                    )

                if width > 10000 or height > 10000:

                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Resolusi gambar terlalu besar.",
                    )

                if (
                    width * height
                    > settings.max_image_pixels
                ):

                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            "Jumlah piksel gambar melebihi batas."
                        ),
                    )

                if getattr(image, "n_frames", 1) != 1:

                    raise HTTPException(
                        status_code=(
                            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
                        ),
                        detail="Gambar animasi tidak didukung.",
                    )

                image.verify()

            # ------------------------------------------------
            # 2. Reopen and verify image decoding
            # ------------------------------------------------

            with Image.open(
                io.BytesIO(content)
            ) as image:

                image.load()

                if image.size != (
                    width,
                    height,
                ):

                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Dimensi gambar tidak valid.",
                    )

        return (
            image_format,
            width,
            height,
        )

    except HTTPException:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "File bukan gambar valid atau file rusak."
            ),
        ) from None


# ============================================================
# MRI UPLOAD AND STORAGE
# ============================================================

async def validate_and_store_mri(
    upload: UploadFile,
) -> dict:
    """
    Memvalidasi dan menyimpan MRI melalui storage backend.

    Mendukung:
        - Local storage
        - Blomp S3-compatible storage

    Alur:
        1. Membaca file dengan batas ukuran.
        2. Memvalidasi format dan integritas gambar.
        3. Menghasilkan nama file unik.
        4. Mengunggah bytes ke storage backend.
        5. Menghasilkan metadata untuk database.

    Tidak menyimpan MRI secara langsung ke filesystem
    aplikasi ketika menggunakan Blomp.
    """

    # --------------------------------------------------------
    # 1. Validate upload size configuration
    # --------------------------------------------------------

    max_bytes = settings.max_upload_bytes

    if max_bytes <= 0:

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Konfigurasi batas upload tidak valid.",
        )

    # --------------------------------------------------------
    # 2. Read uploaded file with size limit
    # --------------------------------------------------------

    content = await upload.read(
        max_bytes + 1
    )

    if not content:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File MRI kosong.",
        )

    if len(content) > max_bytes:

        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Ukuran file melebihi batas upload.",
        )

    # --------------------------------------------------------
    # 3. Validate image content
    # --------------------------------------------------------

    image_format, width, height = validate_image_content(
        content
    )

    # --------------------------------------------------------
    # 4. Generate unique storage filename
    # --------------------------------------------------------

    format_metadata = ALLOWED_FORMATS[image_format]
    extension = format_metadata["extension"]
    stored_filename = f"{uuid.uuid4().hex}{extension}"
    mime_type = format_metadata["mime_type"]

    # --------------------------------------------------------
    # 5. Store MRI through configured storage backend
    # --------------------------------------------------------

    try:

        file_path = store_mri_bytes(
            content=content,
            stored_filename=stored_filename,
            mime_type=mime_type,
        )

    except HTTPException:
        raise

    except (
        RuntimeError,
        ValueError,
        OSError,
    ) as error:
        # Log only the sanitized storage-layer message;
        # never log credentials.
        logger.exception(
            "MRI storage upload failed (%s).",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MRI storage sedang tidak dapat diakses.",
        ) from None

    except Exception as error:
        logger.exception(
            "Unexpected MRI storage upload failure (%s).",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gagal mengunggah file MRI ke storage.",
        ) from None

    # --------------------------------------------------------
    # 6. Validate storage result
    # --------------------------------------------------------

    if not file_path:

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Storage tidak mengembalikan lokasi file."
            ),
        )

    file_path = str(file_path)

    if not (
        file_path.startswith("blomp://")
        or file_path.startswith("local://")
    ):

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Storage menghasilkan URI yang tidak valid."
            ),
        )

    # --------------------------------------------------------
    # 7. Return metadata for database
    # --------------------------------------------------------

    return {
        "original_filename": sanitize_original_filename(
            upload.filename
        ),
        "stored_filename": stored_filename,
        "file_path": file_path,
        "mime_type": mime_type,
        "file_size": len(content),
        "width": width,
        "height": height,
        "sha256": hashlib.sha256(
            content
        ).hexdigest(),
    }
