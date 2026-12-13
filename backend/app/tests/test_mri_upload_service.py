
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image

import app.services.mri_service as mri_service


def create_valid_png():
    image = Image.new(
        "RGB",
        (128, 128),
        color="white",
    )

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    return buffer.getvalue()


@pytest.fixture
def upload_service_settings(monkeypatch):
    """
    Mock konfigurasi upload tanpa menggunakan local storage.
    """

    test_settings = SimpleNamespace(
        max_upload_bytes=1024,
        max_upload_size_mb=1 / 1024,
        max_image_pixels=40_000_000,
    )

    monkeypatch.setattr(
        mri_service,
        "settings",
        test_settings,
    )

    return test_settings


@pytest.mark.anyio
async def test_empty_upload_is_rejected(
    upload_service_settings,
    monkeypatch,
):
    upload = UploadFile(
        filename="empty.png",
        file=io.BytesIO(b""),
    )

    def unexpected_upload(**kwargs):
        pytest.fail(
            "Blomp tidak boleh dipanggil untuk file kosong."
        )

    monkeypatch.setattr(
        mri_service,
        "store_mri_bytes",
        unexpected_upload,
    )

    with pytest.raises(HTTPException) as exc:
        await mri_service.validate_and_store_mri(upload)

    assert exc.value.status_code == 400
    assert exc.value.detail == "File MRI kosong."


@pytest.mark.anyio
async def test_upload_exceeding_size_limit_is_rejected(
    upload_service_settings,
    monkeypatch,
):
    upload = UploadFile(
        filename="large.png",
        file=io.BytesIO(b"x" * 1025),
    )

    def unexpected_upload(**kwargs):
        pytest.fail(
            "Blomp tidak boleh dipanggil untuk file terlalu besar."
        )

    monkeypatch.setattr(
        mri_service,
        "store_mri_bytes",
        unexpected_upload,
    )

    with pytest.raises(HTTPException) as exc:
        await mri_service.validate_and_store_mri(upload)

    assert exc.value.status_code == 413
    assert exc.value.detail == "Ukuran file melebihi batas upload."


@pytest.mark.anyio
async def test_valid_upload_is_stored_successfully(
    upload_service_settings,
    monkeypatch,
):
    content = create_valid_png()

    upload = UploadFile(
        filename="scan.png",
        file=io.BytesIO(content),
    )

    uploaded_objects = []

    def fake_store_mri_bytes(
        content,
        stored_filename,
        mime_type,
    ):
        uploaded_objects.append(
            {
                "content": content,
                "stored_filename": stored_filename,
                "mime_type": mime_type,
            }
        )

        return f"blomp://original/{stored_filename}"

    monkeypatch.setattr(
        mri_service,
        "store_mri_bytes",
        fake_store_mri_bytes,
    )

    result = await mri_service.validate_and_store_mri(
        upload
    )

    assert result["original_filename"] == "scan.png"
    assert result["stored_filename"].endswith(".png")
    assert result["mime_type"] == "image/png"
    assert result["file_size"] == len(content)
    assert result["width"] == 128
    assert result["height"] == 128

    assert result["file_path"].startswith(
        "blomp://original/"
    )

    assert len(uploaded_objects) == 1

    stored_object = uploaded_objects[0]

    assert stored_object["content"] == content
    assert stored_object["stored_filename"] == result["stored_filename"]
    assert stored_object["mime_type"] == "image/png"

    assert result["sha256"]


@pytest.mark.anyio
async def test_upload_failure_is_handled_when_blomp_unavailable(
    upload_service_settings,
    monkeypatch,
):
    content = create_valid_png()

    upload = UploadFile(
        filename="scan.png",
        file=io.BytesIO(content),
    )

    def failing_store_mri_bytes(**kwargs):
        raise RuntimeError(
            "Simulated Blomp upload failure"
        )

    monkeypatch.setattr(
        mri_service,
        "store_mri_bytes",
        failing_store_mri_bytes,
    )

    with pytest.raises(HTTPException) as exc:
        await mri_service.validate_and_store_mri(upload)

    assert exc.value.status_code == 503
    assert exc.value.detail == (
        "Blomp storage sedang tidak dapat diakses."
    )
