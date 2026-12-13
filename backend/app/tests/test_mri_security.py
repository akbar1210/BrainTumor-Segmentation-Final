
import io

import pytest

from PIL import Image
from fastapi import HTTPException

from app.core.config import settings
from app.services.mri_service import validate_image_content


def create_image(
    width: int = 128,
    height: int = 128,
    image_format: str = "PNG",
) -> bytes:
    image = Image.new(
        "RGB",
        (width, height),
        color="white",
    )

    buffer = io.BytesIO()
    image.save(buffer, format=image_format)

    return buffer.getvalue()


def test_valid_png_is_accepted():
    content = create_image()

    image_format, width, height = validate_image_content(content)

    assert image_format == "PNG"
    assert width == 128
    assert height == 128


def test_valid_jpeg_is_accepted():
    content = create_image(image_format="JPEG")

    image_format, width, height = validate_image_content(content)

    assert image_format == "JPEG"
    assert width == 128
    assert height == 128


def test_invalid_content_is_rejected():
    with pytest.raises(HTTPException):
        validate_image_content(
            b"this is not an image"
        )


def test_too_small_image_is_rejected():
    content = create_image(
        width=16,
        height=16,
    )

    with pytest.raises(HTTPException) as exc:
        validate_image_content(content)

    assert exc.value.status_code == 400


def test_svg_is_not_accepted():
    content = (
        b'<svg xmlns="http://www.w3.org/2000/svg" '
        b'width="100" height="100"></svg>'
    )

    with pytest.raises(HTTPException) as exc:
        validate_image_content(content)

    # SVG ditolak karena bukan format gambar yang didukung
    # atau tidak dapat dikenali sebagai gambar oleh Pillow.
    assert exc.value.status_code in (400, 415)


def test_image_exceeding_max_dimension_is_rejected():
    content = create_image(
        width=10001,
        height=32,
    )

    with pytest.raises(HTTPException) as exc:
        validate_image_content(content)

    assert exc.value.status_code == 400


def test_image_exceeding_pixel_limit_is_rejected(monkeypatch):
    monkeypatch.setattr(
        settings,
        "max_image_pixels",
        100,
    )

    content = create_image(
        width=128,
        height=128,
    )

    with pytest.raises(HTTPException) as exc:
        validate_image_content(content)

    assert exc.value.status_code == 400


def test_animated_png_is_rejected():
    first_frame = Image.new(
        "RGB",
        (128, 128),
        color="white",
    )

    second_frame = Image.new(
        "RGB",
        (128, 128),
        color="black",
    )

    buffer = io.BytesIO()

    first_frame.save(
        buffer,
        format="PNG",
        save_all=True,
        append_images=[second_frame],
        duration=100,
        loop=0,
    )

    content = buffer.getvalue()

    with pytest.raises(HTTPException) as exc:
        validate_image_content(content)

    assert exc.value.status_code == 415
