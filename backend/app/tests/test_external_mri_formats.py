"""Regression coverage for supported external raster MRI formats."""
import io

import numpy as np
import pytest
from PIL import Image

from app.services.mri_service import validate_image_content
from app.services.ai.preprocessing import load_mri_image


def _image_bytes(fmt: str, mode: str = "RGB") -> bytes:
    buffer = io.BytesIO()
    if mode == "I;16":
        values = np.linspace(
            0, 4095, 128 * 128, dtype=np.uint16
        ).reshape(128, 128)
        image = Image.fromarray(values)
    else:
        color = (90, 120, 150) if mode == "RGB" else 120
        image = Image.new(mode, (128, 128), color=color)
    image.save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.mark.parametrize(
    "fmt", ["PNG", "JPEG", "WEBP", "BMP", "TIFF"]
)
def test_upload_validation_accepts_common_raster_formats(fmt):
    image_format, width, height = validate_image_content(
        _image_bytes(fmt)
    )
    assert image_format == fmt
    assert (width, height) == (128, 128)


@pytest.mark.parametrize(
    "fmt,suffix",
    [
        ("PNG", ".png"),
        ("JPEG", ".jpg"),
        ("WEBP", ".webp"),
        ("BMP", ".bmp"),
        ("TIFF", ".tiff"),
    ],
)
def test_loader_accepts_supported_raster_extensions(
    fmt, suffix, monkeypatch
):
    from app.services.ai import preprocessing
    content = _image_bytes(fmt)
    monkeypatch.setattr(
        preprocessing, "read_mri_bytes", lambda _: content
    )
    rgb, width, height = load_mri_image(
        "local://mri/test" + suffix
    )
    assert rgb.shape == (128, 128, 3)
    assert rgb.dtype == np.uint8
    assert (width, height) == (128, 128)


def test_loader_scales_16bit_grayscale_without_uint8_clipping(
    monkeypatch,
):
    from app.services.ai import preprocessing
    content = _image_bytes("TIFF", "I;16")
    monkeypatch.setattr(
        preprocessing, "read_mri_bytes", lambda _: content
    )
    rgb, _, _ = load_mri_image(
        "local://mri/high_bit_depth.tiff"
    )
    assert rgb.dtype == np.uint8
    assert rgb.min() == 0
    assert rgb.max() == 255
    assert np.array_equal(rgb[..., 0], rgb[..., 1])
    assert np.array_equal(rgb[..., 1], rgb[..., 2])


def test_loader_preserves_uint8_grayscale_intensity_scale(
    monkeypatch,
):
    from app.services.ai import preprocessing
    buffer = io.BytesIO()
    source = np.tile(np.arange(128, dtype=np.uint8), (128, 1))
    Image.fromarray(source).save(buffer, format="PNG")
    monkeypatch.setattr(
        preprocessing,
        "read_mri_bytes",
        lambda _: buffer.getvalue(),
    )
    rgb, _, _ = load_mri_image("local://mri/grayscale.png")
    assert np.array_equal(rgb[..., 0], source)
    assert np.array_equal(rgb[..., 0], rgb[..., 1])
