"""Model-aware input preparation for the BrainTumor-Segmentation pipelines.

This module adapts representation and tensor layout only. It deliberately does
not invent a new intensity normalization: each model keeps the preprocessing
contract used by its training/inference implementation.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def analyze_rgb_input(image: np.ndarray) -> dict[str, Any]:
    """Validate an RGB uint8 image and return non-destructive metadata."""
    if not isinstance(image, np.ndarray):
        raise ValueError("Input MRI harus berupa NumPy array.")
    if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
        raise ValueError("Input MRI harus berupa gambar 2D dengan 3 channel.")
    if image.dtype != np.uint8:
        raise ValueError(
            "Input MRI pipeline harus RGB uint8 (0-255); "
            f"dtype diterima: {image.dtype}."
        )
    if not np.isfinite(image).all():
        raise ValueError("Input MRI mengandung NaN atau infinity.")

    height, width = image.shape[:2]
    channel_means = image.mean(axis=(0, 1), dtype=np.float64)
    is_grayscale = bool(
        np.array_equal(image[..., 0], image[..., 1])
        and np.array_equal(image[..., 1], image[..., 2])
    )
    return {
        "source_shape": [int(height), int(width), 3],
        "source_dtype": str(image.dtype),
        "source_range": [int(image.min()), int(image.max())],
        "channel_means_rgb": [round(float(v), 4) for v in channel_means],
        "grayscale_replicated_as_rgb": is_grayscale,
    }


def prepare_attention_input(
    rgb_image: np.ndarray,
    input_size: int,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Prepare Attention U-Net square RGB float32 input with /255 scaling."""
    metadata = analyze_rgb_input(rgb_image)
    if input_size < 1:
        raise ValueError("Ukuran input Attention U-Net harus positif.")
    resized = cv2.resize(
        rgb_image,
        (int(input_size), int(input_size)),
        interpolation=cv2.INTER_LINEAR,
    )
    normalized = resized.astype(np.float32) / 255.0
    metadata.update({
        "model_input_shape": [1, int(input_size), int(input_size), 3],
        "model_input_dtype": "float32",
        "channel_order": "RGB",
        "resize": "direct square resize; OpenCV INTER_LINEAR",
        "normalization": "float32 / 255.0 (training-compatible pipeline)",
        "letterbox": False,
    })
    return normalized, metadata


def prepare_yolo_input(
    rgb_image: np.ndarray,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Prepare Ultralytics NumPy source as contiguous BGR uint8.

    Spatial resizing/letterboxing is intentionally delegated to Ultralytics
    via imgsz so its own model preprocessing remains authoritative.
    """
    metadata = analyze_rgb_input(rgb_image)
    bgr = cv2.cvtColor(np.ascontiguousarray(rgb_image), cv2.COLOR_RGB2BGR)
    metadata.update({
        "model_input_shape": [int(v) for v in bgr.shape],
        "model_input_dtype": str(bgr.dtype),
        "application_channel_order": "RGB",
        "model_source_channel_order": "BGR",
        "resize": "delegated to Ultralytics letterbox/preprocess",
        "normalization": "delegated to Ultralytics",
        "letterbox": "Ultralytics internal; imgsz controls target size",
    })
    return bgr, metadata
