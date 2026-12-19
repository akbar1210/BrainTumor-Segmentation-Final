
import io
import secrets
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.core.config import settings


ALLOWED_FORMATS = {
    "PNG": {
        "extension": ".png",
        "mime_type": "image/png",
    },
    "JPEG": {
        "extension": ".jpg",
        "mime_type": "image/jpeg",
    },
    "WEBP": {
        "extension": ".webp",
        "mime_type": "image/webp",
    },
    "BMP": {
        "extension": ".bmp",
        "mime_type": "image/bmp",
    },
    "TIFF": {
        "extension": ".tiff",
        "mime_type": "image/tiff",
    },
}


class MRIValidationError(Exception):
    pass


def validate_mri_image(
    content: bytes,
) -> tuple[str, str, int, int]:
    if not content:
        raise MRIValidationError("File gambar kosong.")

    if len(content) > settings.max_upload_bytes:
        raise MRIValidationError(
            f"Ukuran file melebihi batas "
            f"{settings.max_upload_size_mb} MB."
        )

    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = image.format

            if image_format not in ALLOWED_FORMATS:
                raise MRIValidationError(
                    "Format gambar harus PNG, JPEG, WEBP, BMP, atau TIFF."
                )

            width, height = image.size

            if (
                width <= 0
                or height <= 0
                or width * height > settings.max_image_pixels
            ):
                raise MRIValidationError(
                    "Resolusi gambar tidak valid atau melebihi batas."
                )

            if getattr(image, "n_frames", 1) != 1:
                raise MRIValidationError(
                    "Gambar multi-frame tidak didukung."
                )

            image.verify()

        with Image.open(io.BytesIO(content)) as image:
            image.load()

        return (
            image_format,
            ALLOWED_FORMATS[image_format]["mime_type"],
            width,
            height,
        )

    except MRIValidationError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise MRIValidationError(
            "File bukan gambar yang valid atau file rusak."
        ) from exc


def save_mri_file(
    content: bytes,
    image_format: str,
) -> tuple[str, str]:
    if image_format not in ALLOWED_FORMATS:
        raise MRIValidationError("Format gambar tidak didukung.")

    extension = ALLOWED_FORMATS[image_format]["extension"]
    filename = f"{secrets.token_hex(24)}{extension}"

    storage_directory = settings.storage_path.resolve()
    storage_directory.mkdir(parents=True, exist_ok=True)

    destination = (storage_directory / filename).resolve()

    if destination.parent != storage_directory:
        raise MRIValidationError("Lokasi penyimpanan tidak valid.")

    try:
        with destination.open("xb") as file:
            file.write(content)
    except OSError as exc:
        raise MRIValidationError(
            "Gagal menyimpan file MRI."
        ) from exc

    return filename, str(destination)


def delete_mri_file(storage_path: str) -> None:
    storage_directory = settings.storage_path.resolve()
    target = Path(storage_path).resolve()

    if target.parent != storage_directory:
        raise ValueError(
            "Lokasi file berada di luar direktori MRI."
        )

    if target.exists() and target.is_file():
        target.unlink()
