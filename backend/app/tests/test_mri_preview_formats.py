"""Regression tests for browser-compatible MRI previews."""

import io

import numpy as np
import pytest
from PIL import Image
from fastapi import HTTPException

from app.api.routes.mri import prepare_mri_preview


def image_bytes(fmt: str, mode: str = "RGB") -> bytes:
    output = io.BytesIO()
    if mode == "I;16":
        pixels = np.linspace(
            0, 4095, 128 * 128, dtype=np.uint16
        ).reshape(128, 128)
        image = Image.fromarray(pixels)
    else:
        if mode == "RGB":
            color = (90, 120, 150)
        else:
            color = 120
        image = Image.new(mode, (128, 128), color=color)
    image.save(output, format=fmt)
    return output.getvalue()


@pytest.mark.parametrize(
    "fmt,mime",
    [
        ("PNG", "image/png"),
        ("JPEG", "image/jpeg"),
        ("WEBP", "image/webp"),
        ("BMP", "image/bmp"),
    ],
)
def test_browser_supported_formats_are_streamed_unchanged(fmt, mime):
    content = image_bytes(fmt)
    preview, preview_mime = prepare_mri_preview(content, mime)
    assert preview == content
    assert preview_mime == mime


def test_tiff_preview_is_converted_to_png():
    content = image_bytes("TIFF")
    preview, preview_mime = prepare_mri_preview(content, "image/tiff")
    assert preview_mime == "image/png"
    with Image.open(io.BytesIO(preview)) as image:
        assert image.format == "PNG"
        assert image.size == (128, 128)


def test_16bit_tiff_preview_is_normalized_without_changing_source():
    content = image_bytes("TIFF", "I;16")
    preview, preview_mime = prepare_mri_preview(content, "image/tiff")
    assert preview_mime == "image/png"
    with Image.open(io.BytesIO(preview)) as image:
        pixels = np.asarray(image)
        assert pixels.min() == 0
        assert pixels.max() == 255


def test_unsupported_preview_mime_is_rejected():
    with pytest.raises(HTTPException) as exc:
        prepare_mri_preview(b"not-an-image", "application/octet-stream")
    assert exc.value.status_code == 415
