
from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, BotoCoreError
# ============================================================
# APPLICATION PATH
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# APPLICATION SETTINGS
# ============================================================

try:
    from app.core.config import settings
except Exception as exc:
    print("GAGAL MEMUAT KONFIGURASI APLIKASI.")
    print(type(exc).__name__ + ":", str(exc))
    raise SystemExit(1)


# ============================================================
# VALIDATE BLOMP CONFIGURATION
# ============================================================

def validate_configuration() -> None:
    required = {
        "BLOMP_ENDPOINT_URL": settings.blomp_endpoint_url,
        "BLOMP_REGION": settings.blomp_region,
        "BLOMP_BUCKET": settings.blomp_bucket,
        "BLOMP_S3_ACCESS_KEY_ID": settings.blomp_access_key,
        "BLOMP_S3_SECRET_ACCESS_KEY": settings.blomp_secret_key,
    }

    missing = [
        name
        for name, value in required.items()
        if not value or not str(value).strip()
    ]

    if missing:
        raise RuntimeError(
            "Konfigurasi Blomp belum lengkap:\n- "
            + "\n- ".join(missing)
        )

    endpoint = settings.blomp_endpoint_url

    if not endpoint.startswith("https://"):
        raise RuntimeError(
            "BLOMP_ENDPOINT_URL harus menggunakan HTTPS."
        )

    if settings.mri_storage_backend != "blomp":
        raise RuntimeError(
            "MRI_STORAGE_BACKEND belum diatur menjadi blomp."
        )


# ============================================================
# CREATE S3 CLIENT
# ============================================================

def create_s3_client():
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
            connect_timeout=15,
            read_timeout=30,
            retries={
                "max_attempts": 2,
                "mode": "standard",
            },
        ),
    )


# ============================================================
# ERROR HANDLER
# ============================================================

def print_error(exc: Exception) -> None:
    print("\n" + "=" * 60)
    print("PENGUJIAN BLOMP GAGAL")
    print("=" * 60)

    if isinstance(exc, ClientError):
        error = exc.response.get("Error", {})
        metadata = exc.response.get("ResponseMetadata", {})

        print("Kode:", error.get("Code", "Unknown"))
        print("Pesan:", error.get("Message", "Unknown"))
        print(
            "HTTP:",
            metadata.get("HTTPStatusCode", "Unknown"),
        )

    elif isinstance(exc, BotoCoreError):
        print("AWS SDK Error:", str(exc))

    else:
        print(type(exc).__name__ + ":", str(exc))


# ============================================================
# TEST BLOMP STORAGE
# ============================================================

def main() -> None:
    client = None
    uploaded = False

    object_key = (
        f"{settings.blomp_object_prefix.strip('/')}/"
        f"connection-test/{uuid4().hex}.txt"
    )

    test_content = (
        b"BrainTumor-Segmentation Blomp S3 connection test."
    )

    print("=" * 60)
    print("BLOMP S3 CONNECTION TEST")
    print("=" * 60)

    try:
        # ----------------------------------------------------
        # 1. VALIDATE CONFIGURATION
        # ----------------------------------------------------

        print("\n[1/4] Validating configuration...")

        validate_configuration()

        print("CONFIGURATION VALID")

        # ----------------------------------------------------
        # 2. CREATE CLIENT
        # ----------------------------------------------------

        print("\n[2/4] Creating S3 client...")

        client = create_s3_client()

        print("S3 CLIENT CREATED")

        print("\nStorage configuration:")
        print("Endpoint:", settings.blomp_endpoint_url)
        print("Region:", settings.blomp_region)
        print("Bucket:", settings.blomp_bucket)
        print("Prefix:", settings.blomp_object_prefix)
        print("Backend:", settings.mri_storage_backend)

        # ----------------------------------------------------
        # 3. UPLOAD
        # ----------------------------------------------------

        print("\n[3/4] Uploading test file...")

        client.put_object(
            Bucket=settings.blomp_bucket,
            Key=object_key,
            Body=test_content,
            ContentType="text/plain",
        )

        uploaded = True

        print("UPLOAD BERHASIL")
        print("Object key:", object_key)

        # ----------------------------------------------------
        # 4. DOWNLOAD AND VERIFY
        # ----------------------------------------------------

        print("\n[4/4] Downloading and verifying test file...")

        response = client.get_object(
            Bucket=settings.blomp_bucket,
            Key=object_key,
        )

        try:
            downloaded = response["Body"].read()
        finally:
            response["Body"].close()

        if downloaded != test_content:
            raise RuntimeError(
                "Isi file hasil download tidak cocok."
            )

        print("DOWNLOAD BERHASIL")
        print("VERIFIKASI BERHASIL")

        # ----------------------------------------------------
        # 5. DELETE
        # ----------------------------------------------------

        print("\n[5/5] Deleting test file...")

        client.delete_object(
            Bucket=settings.blomp_bucket,
            Key=object_key,
        )

        uploaded = False

        print("DELETE BERHASIL")

        # ----------------------------------------------------
        # SUCCESS
        # ----------------------------------------------------

        print("\n" + "=" * 60)
        print("SEMUA PENGUJIAN BERHASIL")
        print("=" * 60)

        print("Blomp berhasil diuji.")
        print("Upload       : OK")
        print("Download     : OK")
        print("Verification : OK")
        print("Delete       : OK")

        print(
            "\nBlomp siap untuk pengujian integrasi "
            "dengan FastAPI."
        )

    except (ClientError, BotoCoreError, RuntimeError) as exc:
        print_error(exc)
        raise SystemExit(1)

    except Exception as exc:
        print_error(exc)
        raise SystemExit(1)

    finally:
        # ----------------------------------------------------
        # CLEANUP IF TEST FAILED AFTER UPLOAD
        # ----------------------------------------------------

        if uploaded and client is not None:
            try:
                client.delete_object(
                    Bucket=settings.blomp_bucket,
                    Key=object_key,
                )

                print(
                    "\nFile pengujian berhasil dibersihkan."
                )

            except Exception as cleanup_error:
                print(
                    "\nPERINGATAN: File pengujian mungkin "
                    "masih tersimpan di Blomp."
                )

                print(
                    "Cleanup error:",
                    type(cleanup_error).__name__,
                )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
