
from __future__ import annotations

from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


BLOMP_URI_PREFIX = "blomp://"
LOCAL_URI_PREFIX = "local://"

NOT_FOUND_CODES = {
    "NoSuchKey",
    "404",
    "NotFound",
}


def _get_s3_client():
    """
    Membuat koneksi S3-compatible ke Blomp.

    Kredensial:
    - BLOMP_S3_ACCESS_KEY_ID
    - BLOMP_S3_SECRET_ACCESS_KEY
    """

    if settings.mri_storage_backend != "blomp":
        raise RuntimeError(
            "MRI_STORAGE_BACKEND wajib menggunakan blomp "
            "untuk operasi S3."
        )

    required_settings = {
        "BLOMP_ENDPOINT_URL": settings.blomp_endpoint_url,
        "BLOMP_REGION": settings.blomp_region,
        "BLOMP_BUCKET": settings.blomp_bucket,
        "BLOMP_S3_ACCESS_KEY_ID": settings.blomp_access_key,
        "BLOMP_S3_SECRET_ACCESS_KEY": settings.blomp_secret_key,
    }

    missing = [
        name
        for name, value in required_settings.items()
        if not value
    ]

    if missing:
        raise RuntimeError(
            "Konfigurasi Blomp belum lengkap: "
            + ", ".join(missing)
        )

    return boto3.client(
        "s3",
        endpoint_url=settings.blomp_endpoint_url,
        region_name=settings.blomp_region,
        aws_access_key_id=settings.blomp_access_key,
        aws_secret_access_key=settings.blomp_secret_key,
        config=Config(
            signature_version="s3v4",
            s3={
                "addressing_style": "path",
            },
            connect_timeout=10,
            read_timeout=60,
            retries={
                "max_attempts": 3,
                "mode": "standard",
            },
        ),
    )


def is_blomp_path(file_path: str | Path) -> bool:
    """Memeriksa apakah lokasi merupakan Blomp URI."""

    return str(file_path).startswith(BLOMP_URI_PREFIX)


def is_local_storage_path(file_path: str | Path) -> bool:
    """Memeriksa apakah lokasi merupakan local storage URI."""

    return str(file_path).startswith(LOCAL_URI_PREFIX)


def _get_object_prefix() -> str:
    """Mengambil dan memvalidasi prefix penyimpanan Blomp."""

    prefix = str(
        settings.blomp_object_prefix or ""
    ).strip().strip("/")

    if not prefix:
        raise RuntimeError(
            "BLOMP_OBJECT_PREFIX belum dikonfigurasi."
        )

    if (
        "\\" in prefix
        or any(
            part in {"", ".", ".."}
            for part in prefix.split("/")
        )
    ):
        raise ValueError(
            "BLOMP_OBJECT_PREFIX tidak valid."
        )

    return prefix


def _get_blomp_key(file_path: str | Path) -> str:
    """
    Mengambil object key dari Blomp URI.

    Contoh:
        blomp://original/mri/image.png

    Menghasilkan:
        original/mri/image.png
    """

    value = str(file_path)

    if not value.startswith(BLOMP_URI_PREFIX):
        raise ValueError(
            "Lokasi file harus menggunakan Blomp URI."
        )

    key = value[len(BLOMP_URI_PREFIX):]

    if (
        not key
        or key.startswith("/")
        or "\\" in key
        or any(
            part in {"", ".", ".."}
            for part in key.split("/")
        )
    ):
        raise ValueError(
            "Blomp object key tidak valid."
        )

    prefix = _get_object_prefix()

    if not key.startswith(f"{prefix}/"):
        raise ValueError(
            "Blomp object key berada di luar prefix penyimpanan."
        )

    return key


def _validate_filename(stored_filename: str) -> None:
    """Memastikan nama file tidak mengandung path traversal."""

    if (
        not stored_filename
        or stored_filename in {".", ".."}
        or Path(stored_filename).name != stored_filename
        or "/" in stored_filename
        or "\\" in stored_filename
    ):
        raise ValueError(
            "Nama file MRI tidak valid."
        )


def _get_error_code(error: ClientError) -> str:
    """Mengambil kode error dari respons S3."""

    return str(
        error.response.get(
            "Error", {}
        ).get("Code", "")
    )


def _raise_storage_error(
    error: ClientError,
    operation: str,
) -> None:
    """Menerjemahkan error Blomp menjadi pesan internal."""

    code = _get_error_code(error)

    if code == "NoSuchBucket":
        raise RuntimeError(
            "Blomp bucket tidak ditemukan. "
            "Periksa BLOMP_BUCKET."
        ) from error

    if code in {
        "AccessDenied",
        "InvalidAccessKeyId",
        "SignatureDoesNotMatch",
    }:
        raise RuntimeError(
            "Autentikasi atau izin akses Blomp gagal. "
            "Periksa konfigurasi kredensial dan izin bucket."
        ) from error

    # Include provider error code/status for backend logs. Never include
    # request headers, signed URLs, access keys, or secret keys.
    metadata = error.response.get("ResponseMetadata", {})
    status_code = metadata.get("HTTPStatusCode")
    request_id = metadata.get("RequestId")
    details = [f"kode={code or 'Unknown'}"]
    if status_code is not None:
        details.append(f"http={status_code}")
    if request_id:
        details.append(f"request_id={request_id}")

    raise RuntimeError(
        f"Gagal {operation} file MRI di Blomp ({', '.join(details)})."
    ) from error


def _get_local_mri_path(stored_filename: str) -> Path:
    """
    Membuat lokasi file MRI pada local storage.

    Semua file MRI disimpan di:
        settings.storage_path/mri/
    """

    _validate_filename(stored_filename)

    root = settings.storage_path.resolve()
    directory = (root / "mri").resolve()
    destination = (directory / stored_filename).resolve()

    if not directory.is_relative_to(root):
        raise ValueError(
            "Direktori local storage tidak valid."
        )

    if destination.parent != directory:
        raise ValueError(
            "Lokasi file MRI tidak valid."
        )

    return destination


def _get_local_path_from_uri(file_path: str | Path) -> Path:
    """
    Mengubah local://mri/filename.png menjadi path lokal.

    Path lama yang berada di dalam settings.storage_path
    juga didukung untuk kompatibilitas.
    """

    value = str(file_path)

    if value.startswith(LOCAL_URI_PREFIX):
        remainder = value[len(LOCAL_URI_PREFIX):]
        parts = remainder.split("/")

        if len(parts) != 2 or parts[0] != "mri":
            raise ValueError(
                "Local MRI URI tidak valid."
            )

        return _get_local_mri_path(parts[1])

    path = Path(value).resolve()
    root = settings.storage_path.resolve()

    if not path.is_relative_to(root):
        raise ValueError(
            "Path lokal berada di luar direktori storage."
        )

    return path


def store_mri_bytes(
    content: bytes,
    stored_filename: str,
    mime_type: str,
) -> str:
    """
    Menyimpan bytes MRI sesuai konfigurasi storage.

    Local:
        local://mri/filename.png

    Blomp:
        blomp://original/mri/filename.png
    """

    if not isinstance(content, bytes):
        raise TypeError(
            "Konten MRI harus berupa bytes."
        )

    if not content:
        raise ValueError(
            "Konten MRI kosong."
        )

    _validate_filename(stored_filename)

    if not mime_type or not mime_type.strip():
        raise ValueError(
            "MIME type MRI wajib diisi."
        )

    if settings.mri_storage_backend == "local":
        destination = _get_local_mri_path(stored_filename)
        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary = destination.with_name(
            f".{destination.name}.tmp"
        )

        try:
            with temporary.open("wb") as file:
                file.write(content)

            temporary.replace(destination)

        finally:
            if temporary.exists():
                temporary.unlink()

        return f"{LOCAL_URI_PREFIX}mri/{stored_filename}"

    if settings.mri_storage_backend == "blomp":
        prefix = _get_object_prefix()
        key = f"{prefix}/mri/{stored_filename}"

        try:
            client = _get_s3_client()

            client.put_object(
                Bucket=settings.blomp_bucket,
                Key=key,
                Body=content,
                ContentType=mime_type,
            )

        except ClientError as error:
            _raise_storage_error(
                error,
                "mengunggah",
            )

        except BotoCoreError as error:
            raise RuntimeError(
                "Koneksi ke Blomp gagal saat mengunggah MRI "
                f"({type(error).__name__})."
            ) from error

        return f"{BLOMP_URI_PREFIX}{key}"

    raise RuntimeError(
        "MRI_STORAGE_BACKEND tidak didukung. "
        "Gunakan local atau blomp."
    )


def read_mri_bytes(file_path: str | Path) -> bytes:
    """
    Membaca file MRI dari local storage atau Blomp.
    """

    value = str(file_path)

    if value.startswith(BLOMP_URI_PREFIX):
        key = _get_blomp_key(value)

        try:
            client = _get_s3_client()

            response = client.get_object(
                Bucket=settings.blomp_bucket,
                Key=key,
            )

            body = response["Body"]

            try:
                content = body.read()
            finally:
                body.close()

            if not content:
                raise ValueError(
                    "File MRI di Blomp kosong."
                )

            return content

        except ClientError as error:
            if _get_error_code(error) in NOT_FOUND_CODES:
                raise FileNotFoundError(
                    "File MRI tidak ditemukan di Blomp."
                ) from error

            _raise_storage_error(
                error,
                "membaca",
            )

        except BotoCoreError as error:
            raise RuntimeError(
                "Koneksi ke Blomp gagal saat membaca MRI "
                f"({type(error).__name__})."
            ) from error

    path = _get_local_path_from_uri(value)

    if not path.is_file():
        raise FileNotFoundError(
            "File MRI tidak ditemukan di local storage."
        )

    content = path.read_bytes()

    if not content:
        raise ValueError(
            "File MRI di local storage kosong."
        )

    return content


def mri_file_exists(file_path: str | Path) -> bool:
    """
    Memeriksa keberadaan file MRI.

    Mengembalikan False hanya jika object/file tidak ditemukan.
    Kesalahan konfigurasi atau koneksi tetap menghasilkan error.
    """

    value = str(file_path)

    if value.startswith(BLOMP_URI_PREFIX):
        key = _get_blomp_key(value)

        try:
            client = _get_s3_client()

            client.head_object(
                Bucket=settings.blomp_bucket,
                Key=key,
            )

            return True

        except ClientError as error:
            if _get_error_code(error) in NOT_FOUND_CODES:
                return False

            _raise_storage_error(
                error,
                "memeriksa keberadaan",
            )

        except BotoCoreError as error:
            raise RuntimeError(
                "Koneksi ke Blomp gagal saat memeriksa MRI "
                f"({type(error).__name__})."
            ) from error

    path = _get_local_path_from_uri(value)

    return path.is_file()


def delete_stored_mri(file_path: str | Path) -> None:
    """
    Menghapus file MRI dari local storage atau Blomp.

    Hanya file dalam lokasi MRI yang diizinkan.
    """

    value = str(file_path)

    if value.startswith(BLOMP_URI_PREFIX):
        key = _get_blomp_key(value)

        # Pastikan object berada pada namespace MRI,
        # bukan namespace segmentation.
        expected_prefix = f"{_get_object_prefix()}/mri/"

        if not key.startswith(expected_prefix):
            raise ValueError(
                "Object bukan bagian dari penyimpanan MRI."
            )

        try:
            client = _get_s3_client()

            client.delete_object(
                Bucket=settings.blomp_bucket,
                Key=key,
            )

        except ClientError as error:
            _raise_storage_error(
                error,
                "menghapus",
            )

        except BotoCoreError as error:
            raise RuntimeError(
                "Koneksi ke Blomp gagal saat menghapus MRI."
            ) from error

        return

    path = _get_local_path_from_uri(value)

    # Hindari menghapus file dari namespace lain.
    expected_directory = (
        settings.storage_path.resolve() / "mri"
    ).resolve()

    if path.parent != expected_directory:
        raise ValueError(
            "File bukan bagian dari penyimpanan MRI."
        )

    if path.is_file():
        path.unlink()
