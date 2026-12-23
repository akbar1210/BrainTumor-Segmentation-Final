"""End-to-end MRI storage service diagnostic (no database writes).

Run from the backend folder:
    python scripts/diagnose_mri_upload_pipeline.py

The script creates a synthetic PNG in memory, sends it through the same
validate_and_store_mri() service used by POST /api/mri/upload, reads the
stored bytes back through the configured backend, verifies the SHA-256
payload, and deletes only the temporary object it created.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

logging.basicConfig(level=logging.INFO)

from fastapi import UploadFile  # noqa: E402
from PIL import Image  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.services.mri_service import validate_and_store_mri  # noqa: E402
from app.services.mri_storage_backend import (  # noqa: E402
    delete_stored_mri,
    read_mri_bytes,
)


def build_test_png() -> bytes:
    image = Image.new("RGB", (64, 64), color=(127, 127, 127))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


async def run_diagnostic() -> int:
    content = build_test_png()
    expected_hash = hashlib.sha256(content).hexdigest()
    upload = UploadFile(
        filename="synthetic-mri-storage-check.png",
        file=io.BytesIO(content),
    )
    stored_path: str | None = None

    print(f"Storage backend : {settings.mri_storage_backend}")
    if settings.mri_storage_backend == "blomp":
        print(f"Endpoint        : {settings.blomp_endpoint_url}")
        print(f"Region          : {settings.blomp_region}")
        print(f"Bucket          : {settings.blomp_bucket}")
        print(f"Prefix          : {settings.blomp_object_prefix}")
        print("Credentials     : configured (values hidden)")

    try:
        metadata = await validate_and_store_mri(upload)
        stored_path = metadata["file_path"]
        print("PASS: validate_and_store_mri() berhasil.")
        print(f"Stored URI      : {stored_path}")

        received = read_mri_bytes(stored_path)
        received_hash = hashlib.sha256(received).hexdigest()

        if received_hash != expected_hash:
            print("FAIL: bytes hasil baca tidak sama dengan bytes upload.")
            return 1

        print("PASS: read_mri_bytes() dan SHA-256 cocok.")
        print("PASS: jalur service upload dan read-back berhasil.")
        return 0

    except Exception as error:
        status_code = getattr(error, "status_code", None)
        detail = getattr(error, "detail", None)
        print(f"FAIL: {type(error).__name__}")
        if status_code is not None:
            print(f"HTTP status     : {status_code}")
        if detail:
            print(f"Detail          : {detail}")
        else:
            # Do not print request headers or credential values.
            print("Periksa traceback backend untuk penyebab internal.")
        return 1

    finally:
        if stored_path:
            try:
                delete_stored_mri(stored_path)
                print("PASS: objek diagnostik sementara dihapus.")
            except Exception as error:
                print(
                    "WARNING: objek diagnostik gagal dihapus "
                    f"({type(error).__name__}). URI sementara: {stored_path}"
                )
        await upload.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_diagnostic()))
