"""Non-destructive Blomp S3 connectivity and round-trip diagnostic.

Run from backend folder:
    python scripts/diagnose_blomp_storage.py

The script writes a tiny uniquely named temporary object under
<BLOMP_OBJECT_PREFIX>/mri/_diagnostics/, reads it back, and deletes it.
It never prints credentials and never creates/deletes a bucket.
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from botocore.exceptions import BotoCoreError, ClientError  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.services.mri_storage_backend import (  # noqa: E402
    _get_object_prefix,
    _get_s3_client,
)


def main() -> int:
    if settings.mri_storage_backend != "blomp":
        print("FAIL: MRI_STORAGE_BACKEND bukan 'blomp'.")
        return 2

    missing = []
    for name, value in (
        ("BLOMP_ENDPOINT_URL", settings.blomp_endpoint_url),
        ("BLOMP_REGION", settings.blomp_region),
        ("BLOMP_BUCKET", settings.blomp_bucket),
        ("BLOMP_S3_ACCESS_KEY_ID", settings.blomp_access_key),
        ("BLOMP_S3_SECRET_ACCESS_KEY", settings.blomp_secret_key),
    ):
        if not value:
            missing.append(name)

    if missing:
        print("FAIL: konfigurasi belum lengkap: " + ", ".join(missing))
        return 2

    print(f"Endpoint : {settings.blomp_endpoint_url}")
    print(f"Region   : {settings.blomp_region}")
    print(f"Bucket   : {settings.blomp_bucket}")
    print(f"Prefix   : {_get_object_prefix()}")
    print("Credentials: configured (values hidden)")

    client = _get_s3_client()
    key = f"{_get_object_prefix()}/mri/_diagnostics/{uuid.uuid4().hex}.txt"
    payload = b"brain-tumor-segmentation-blomp-storage-check-v1"
    uploaded = False

    try:
        client.put_object(
            Bucket=settings.blomp_bucket,
            Key=key,
            Body=payload,
            ContentType="text/plain",
        )
        uploaded = True
        print("PASS: put_object berhasil.")

        response = client.get_object(Bucket=settings.blomp_bucket, Key=key)
        body = response["Body"]
        try:
            received = body.read()
        finally:
            body.close()

        if received != payload:
            print("FAIL: get_object berhasil tetapi bytes tidak cocok.")
            return 1
        print("PASS: get_object dan verifikasi bytes berhasil.")
        return 0

    except ClientError as exc:
        error = exc.response.get("Error", {})
        meta = exc.response.get("ResponseMetadata", {})
        print("FAIL: Blomp menolak operasi S3.")
        print(f"  Error code : {error.get('Code', 'Unknown')}")
        print(f"  HTTP status: {meta.get('HTTPStatusCode', 'Unknown')}")
        print(f"  Request ID : {meta.get('RequestId', 'n/a')}")
        print(
            "  Periksa bucket yang ditampilkan di halaman S3 keys Blomp,"
        )
        print("  status S3 key, dan izin baca/tulis bucket.")
        return 1

    except (BotoCoreError, OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}")
        print(
            "Periksa koneksi jaringan, endpoint, region, "
            "dan konfigurasi S3."
        )
        return 1

    finally:
        if uploaded:
            try:
                client.delete_object(Bucket=settings.blomp_bucket, Key=key)
                print("PASS: temporary diagnostic object dihapus.")
            except Exception as exc:
                print(
                    "WARNING: objek tes tidak berhasil dihapus; "
                    f"hapus manual key {key!r}. ({type(exc).__name__})"
                )


if __name__ == "__main__":
    raise SystemExit(main())
