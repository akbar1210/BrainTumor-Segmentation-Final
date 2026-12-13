from __future__ import annotations

import secrets
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings
from app.services.mri_storage_backend import (
    BLOMP_URI_PREFIX,
    _get_s3_client,
    _get_object_prefix,
    _get_error_code,
    _raise_storage_error,
)


ALLOWED_NAMESPACES = {"mri", "segmentations"}

SEGMENTATION_PREFIX = "segmentations"
LOCAL_URI_PREFIX = "local://"


def _validate_name(namespace: str, filename: str) -> None:
    if namespace not in ALLOWED_NAMESPACES:
        raise ValueError("Storage namespace tidak valid.")

    if (
        not filename
        or filename in {".", ".."}
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
    ):
        raise ValueError("Nama file storage tidak valid.")


def _local_object_path(namespace: str, filename: str) -> Path:
    _validate_name(namespace, filename)

    root = settings.storage_path.resolve()
    directory = (root / namespace).resolve()
    destination = (directory / filename).resolve()

    if not directory.is_relative_to(root):
        raise ValueError("Direktori storage tidak valid.")

    if destination.parent != directory:
        raise ValueError("Lokasi file tidak valid.")

    return destination


def store_object_bytes(
    content: bytes,
    namespace: str,
    filename: str,
    mime_type: str,
) -> str:
    if not isinstance(content, bytes) or not content:
        raise ValueError("Konten file kosong atau tidak valid.")

    _validate_name(namespace, filename)

    if not mime_type:
        raise ValueError("MIME type wajib diisi.")

    if settings.mri_storage_backend == "local":
        destination = _local_object_path(namespace, filename)
        destination.parent.mkdir(parents=True, exist_ok=True)

        temporary = destination.with_name(
            f".{destination.name}.{secrets.token_hex(8)}.tmp"
        )

        try:
            with temporary.open("xb") as file:
                file.write(content)

            temporary.replace(destination)
        finally:
            if temporary.exists():
                temporary.unlink()

        return f"local://{namespace}/{filename}"

    if settings.mri_storage_backend == "blomp":
        key = f"{_get_object_prefix()}/{namespace}/{filename}"

        try:
            _get_s3_client().put_object(
                Bucket=settings.blomp_bucket,
                Key=key,
                Body=content,
                ContentType=mime_type,
            )
        except ClientError as error:
            _raise_storage_error(error, "mengunggah")
        except BotoCoreError as error:
            raise RuntimeError("Koneksi ke Blomp gagal.") from error

        return f"{BLOMP_URI_PREFIX}{key}"

    raise RuntimeError("Storage backend tidak didukung.")


def _split_segmentation_uri(uri: str) -> tuple[str, str]:
    """Pisahkan URI local://segmentations/<file> jadi namespace & filename."""
    remainder = uri[len(LOCAL_URI_PREFIX):]
    parts = remainder.split("/")

    if len(parts) != 2 or parts[0] != SEGMENTATION_PREFIX:
        raise ValueError("Local segmentation URI tidak valid.")

    return parts[0], parts[1]


def _validate_blomp_segmentation_key(key: str) -> None:
    """Validasi key Blomp agar hanya untuk namespace segmentation."""
    expected_prefix = (
        f"{_get_object_prefix()}/{SEGMENTATION_PREFIX}/"
    )

    if (
        not key.startswith(expected_prefix)
        or "\\" in key
        or any(part in {"", ".", ".."} for part in key.split("/"))
    ):
        raise ValueError(
            "Object bukan bagian dari penyimpanan "
            "segmentation."
        )


def _resolve_local_segmentation_path(path: Path) -> Path:
    """Pastikan path lokal berada di direktori penyimpanan segmentation."""
    expected_directory = (
        settings.storage_path.resolve() / SEGMENTATION_PREFIX
    ).resolve()

    if path.parent != expected_directory:
        raise ValueError(
            "Path lokal bukan bagian dari penyimpanan "
            "segmentation."
        )

    return path


def _read_blomp_object(uri: str) -> bytes:
    key = uri[len(BLOMP_URI_PREFIX):]
    prefix = _get_object_prefix()

    if (
        not key
        or key.startswith("/")
        or "\\" in key
        or any(part in {"", ".", ".."} for part in key.split("/"))
        or not key.startswith(f"{prefix}/")
    ):
        raise ValueError("Blomp object key tidak valid.")

    try:
        response = _get_s3_client().get_object(
            Bucket=settings.blomp_bucket,
            Key=key,
        )

        body = response["Body"]
        try:
            content = body.read()
        finally:
            body.close()

        if not content:
            raise ValueError("File storage kosong.")

        return content

    except ClientError as error:
        if _get_error_code(error) in {"NoSuchKey", "404", "NotFound"}:
            raise FileNotFoundError(
                "File storage tidak ditemukan."
            ) from error

        _raise_storage_error(error, "membaca")
    except BotoCoreError as error:
        raise RuntimeError("Koneksi ke Blomp gagal.") from error


def read_object_bytes(location: str | Path) -> bytes:
    value = str(location).strip()

    if not value:
        raise ValueError("Lokasi file kosong.")

    if value.startswith(BLOMP_URI_PREFIX):
        key = value[len(BLOMP_URI_PREFIX):]
        expected_prefix = (
            f"{_get_object_prefix()}/{SEGMENTATION_PREFIX}/"
        )
        if not key.startswith(expected_prefix):
            raise ValueError(
                "Object bukan bagian dari penyimpanan "
                "segmentation."
            )
        return _read_blomp_object(value)

    if value.startswith(LOCAL_URI_PREFIX):
        namespace, filename = _split_segmentation_uri(value)
        path = _local_object_path(namespace, filename)

    else:
        # Kompatibilitas dengan path lokal lama.
        path = _resolve_local_segmentation_path(Path(value).resolve())

    if not path.is_file():
        raise FileNotFoundError("File storage tidak ditemukan.")

    content = path.read_bytes()

    if not content:
        raise ValueError("File storage kosong.")

    return content


def delete_object(location: str | Path) -> None:
    value = str(location).strip()

    if value.startswith(BLOMP_URI_PREFIX):
        key = value[len(BLOMP_URI_PREFIX):]
        _validate_blomp_segmentation_key(key)

        try:
            _get_s3_client().delete_object(
                Bucket=settings.blomp_bucket,
                Key=key,
            )
        except ClientError as error:
            _raise_storage_error(error, "menghapus")
        except BotoCoreError as error:
            raise RuntimeError("Koneksi ke Blomp gagal.") from error

        return

    if value.startswith(LOCAL_URI_PREFIX):
        namespace, filename = _split_segmentation_uri(value)
        path = _local_object_path(namespace, filename)
    else:
        path = _resolve_local_segmentation_path(Path(value).resolve())

    if path.is_file():
        path.unlink()


def storage_object_exists(location: str | Path) -> bool:
    value = str(location).strip()

    if value.startswith(BLOMP_URI_PREFIX):
        key = value[len(BLOMP_URI_PREFIX):]
        _validate_blomp_segmentation_key(key)

        try:
            _get_s3_client().head_object(
                Bucket=settings.blomp_bucket,
                Key=key,
            )
            return True
        except ClientError as error:
            if _get_error_code(error) in {"NoSuchKey", "404", "NotFound"}:
                return False
            _raise_storage_error(error, "memeriksa keberadaan")
        except BotoCoreError as error:
            raise RuntimeError("Koneksi ke Blomp gagal.") from error

    try:
        if value.startswith(LOCAL_URI_PREFIX):
            namespace, filename = _split_segmentation_uri(value)
            path = _local_object_path(namespace, filename)
        else:
            path = _resolve_local_segmentation_path(Path(value).resolve())

        return path.is_file()
    except FileNotFoundError:
        return False
