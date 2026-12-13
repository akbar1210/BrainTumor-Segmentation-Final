import numpy as np
import pytest

from app.services.ai.preprocessing import process_mri_preview


def sample_rgb():
    image = np.zeros((48, 64, 3), dtype=np.uint8)
    image[:, :32] = (30, 60, 90)
    image[:, 32:] = (180, 200, 220)
    return image


def test_research_preview_preserves_dimensions_without_resize():
    processed, metadata = process_mri_preview(sample_rgb())

    assert processed.shape == (48, 64, 3)
    assert metadata["original_width"] == 64
    assert metadata["processed_height"] == 48
    assert metadata["profile"] == "research"


def test_minmax_normalization_and_grayscale():
    processed, metadata = process_mri_preview(
        sample_rgb(),
        normalization="minmax",
        grayscale=True,
    )

    assert processed.shape == (48, 64, 3)
    assert processed.dtype == np.uint8
    assert metadata["normalization"] == "minmax"
    assert "grayscale" in metadata["operations"]


def test_research_preview_resize():
    processed, metadata = process_mri_preview(
        sample_rgb(),
        resize_width=80,
        resize_height=96,
    )

    assert processed.shape == (96, 80, 3)
    assert metadata["processed_width"] == 80
    assert metadata["processed_height"] == 96


def test_attention_profile_uses_training_dimensions():
    processed, metadata = process_mri_preview(
        sample_rgb(),
        profile="attention_unet",
        attention_input_size=32,
    )

    assert processed.shape == (32, 32, 3)
    assert metadata["operations"] == [
        "RGB",
        "bilinear resize",
        "float32",
        "/255",
    ]


def test_yolo_profile_keeps_original_preview_dimensions():
    processed, metadata = process_mri_preview(
        sample_rgb(),
        profile="yolo11_seg",
    )

    assert processed.shape == (48, 64, 3)
    assert "Ultralytics" in metadata["note"]


def test_invalid_denoise_kernel_is_rejected():
    with pytest.raises(ValueError):
        process_mri_preview(
            sample_rgb(),
            denoise="median",
            denoise_kernel_size=4,
        )


def test_resize_requires_both_dimensions():
    with pytest.raises(ValueError):
        process_mri_preview(
            sample_rgb(),
            resize_width=100,
        )
