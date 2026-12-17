"""Attention U-Net inference adapter aligned with Kaggle v11.1.

Important: the evaluation pipeline treats the model output as a binary
foreground probability (1 - background channel). It does not provide reliable
Glioma/Meningioma/Pituitary subtype predictions. Therefore this adapter stores
foreground as application mask value 1 and labels it explicitly as binary.
"""

import time

import cv2
import numpy as np

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.model_config import ATTENTION_UNET_INPUT_SIZE
from app.services.ai.preprocessing import resize_label_mask, encode_mask_png
from app.services.ai.adaptive_preprocessing import prepare_attention_input


ATTENTION_CLASSES = {
    0: "Background",
    1: "Tumor foreground (binary)",
}


def _to_foreground_probability(output: np.ndarray) -> np.ndarray:
    """Mirror Kaggle v11.1 _to_prob() for the model's output tensor."""
    values = np.asarray(output, dtype=np.float32)
    if values.ndim == 3 and values.shape[-1] > 1:
        probability = 1.0 - values[..., 0]
    else:
        if values.ndim == 3:
            values = values[..., 0]
        probability = values
        if probability.size and float(np.min(probability)) < 0.0:
            probability = 1.0 / (1.0 + np.exp(-probability))
    return np.clip(np.asarray(probability, dtype=np.float32), 0.0, 1.0)


def _predict_probability(model, batch: np.ndarray) -> np.ndarray:
    """Use the same eager inference path as Kaggle, with predict fallback."""
    try:
        output = model(batch, training=False)
        if hasattr(output, "numpy"):
            output = output.numpy()
        return _to_foreground_probability(np.asarray(output)[0])
    except Exception:
        output = model.predict(batch, verbose=0)
        return _to_foreground_probability(np.asarray(output)[0])


def _cleanup_binary_mask(mask: np.ndarray) -> np.ndarray:
    """Kaggle v11.1 Keras cleanup: close=5, min component area=15."""
    binary = np.asarray(mask, dtype=np.uint8)
    kernel = np.ones((5, 5), dtype=np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        binary, connectivity=8
    )
    cleaned = np.zeros_like(binary)
    for label_id in range(1, count):
        if int(stats[label_id, cv2.CC_STAT_AREA]) >= 15:
            cleaned[labels == label_id] = 1

    # Match the evaluation script's small-hole filling behavior.
    if int(cleaned.sum()) > 100:
        inverse = 1 - cleaned
        hole_count, hole_labels, hole_stats, _ = (
            cv2.connectedComponentsWithStats(inverse, connectivity=4)
        )
        for label_id in range(1, hole_count):
            if int(hole_stats[label_id, cv2.CC_STAT_AREA]) <= 500:
                cleaned[hole_labels == label_id] = 1
    return cleaned


def run_attention_unet(
    rgb_image: np.ndarray,
    threshold: float = 0.50,
) -> dict:
    """Run Attention U-Net and return a binary foreground PNG mask."""
    model = ai_model_manager.attention_unet
    if model is None:
        raise RuntimeError("Attention U-Net belum dimuat.")
    if (
        not isinstance(rgb_image, np.ndarray)
        or rgb_image.ndim != 3
        or rgb_image.shape[2] != 3
        or rgb_image.size == 0
    ):
        raise ValueError("Input Attention U-Net harus 2D dengan 3 channel.")
    if not np.isfinite(rgb_image).all():
        raise ValueError("Input Attention U-Net mengandung NaN atau infinity.")
    if not 0.01 <= threshold <= 1.0:
        raise ValueError(
            "Threshold Attention U-Net harus di antara 0.01 dan 1.0."
        )

    original_height, original_width = rgb_image.shape[:2]
    # Keep the training-compatible Attention U-Net preprocessing contract.
    resized, input_adaptation = prepare_attention_input(
        rgb_image, ATTENTION_UNET_INPUT_SIZE
    )
    input_tensor = np.expand_dims(resized, axis=0)

    started = time.perf_counter()
    probabilities = []

    # Kaggle v11.1 TTA_MODE='flip_rot':
    # original + 3 flips + 90-degree rotation.
    probabilities.append(
        _predict_probability(model, np.expand_dims(resized, 0))
    )
    probabilities.append(
        _predict_probability(
            model, np.expand_dims(resized[:, ::-1], 0)
        )[:, ::-1]
    )
    probabilities.append(
        _predict_probability(
            model, np.expand_dims(resized[::-1], 0)
        )[::-1]
    )
    probabilities.append(
        _predict_probability(
            model, np.expand_dims(resized[::-1, ::-1], 0)
        )[::-1, ::-1]
    )
    rotated = np.rot90(resized, k=1).copy()
    rotated_probability = _predict_probability(
        model, np.expand_dims(rotated, 0)
    )
    probabilities.append(np.rot90(rotated_probability, k=-1).copy())

    averaged = np.mean(probabilities, axis=0).astype(np.float32)
    averaged = cv2.resize(
        averaged,
        (original_width, original_height),
        interpolation=cv2.INTER_LINEAR,
    )
    averaged = np.clip(averaged, 0.0, 1.0)
    binary = (averaged > threshold).astype(np.uint8)
    binary = _cleanup_binary_mask(binary)
    elapsed_ms = (time.perf_counter() - started) * 1000

    # Nearest-neighbor is required for categorical masks.
    mask = resize_label_mask(binary, original_width, original_height)
    foreground_pixels = int(np.count_nonzero(mask))
    total_pixels = int(mask.size)
    percentage = (
        foreground_pixels / total_pixels * 100 if total_pixels else 0.0
    )
    has_foreground = foreground_pixels > 0

    background_percentage = round(
        (total_pixels - foreground_pixels) / total_pixels * 100, 4
    ) if total_pixels else 0.0

    class_statistics = [
        {
            "class_id": 0,
            "class_name": "Background",
            "pixel_count": total_pixels - foreground_pixels,
            "percentage": background_percentage,
        },
        {
            "class_id": 1,
            "class_name": "Tumor foreground (binary)",
            "pixel_count": foreground_pixels,
            "percentage": round(percentage, 4),
        },
    ]

    empty_mask_reason = (
        None if has_foreground else (
            f"Tidak ada piksel foreground di atas threshold "
            f"{threshold:.3f}."
        )
    )

    return {
        "model": "Attention U-Net",
        "model_key": "attention_unet",
        "inference_time_ms": round(elapsed_ms, 3),
        "image": {"width": original_width, "height": original_height},
        "mask": {
            "format": "PNG",
            "encoding": "base64",
            "data": encode_mask_png(mask),
            "width": original_width,
            "height": original_height,
            "class_count": 2,
            "class_id_range": [0, 1],
            "label_schema": "binary_foreground",
        },
        "classes": class_statistics,
        "detected_classes": (
            ["Tumor foreground (binary)"] if has_foreground else []
        ),
        "class_mapping": ATTENTION_CLASSES,
        "threshold": threshold,
        "has_foreground": has_foreground,
        "empty_mask_reason": empty_mask_reason,
        "diagnostics": {
            "output_shape": [
                1,
                ATTENTION_UNET_INPUT_SIZE,
                ATTENTION_UNET_INPUT_SIZE,
                4,
            ],
            "input_shape": list(input_tensor.shape),
            "unique_mask_labels": [int(v) for v in np.unique(mask)],
            "foreground_pixel_count": foreground_pixels,
            "normalization": "RGB float32 /255",
            "threshold": threshold,
            "threshold_mode": "1 - background_probability",
            "tta_mode": "flip_rot",
            "tta_passes": 5,
            "cleanup": {
                "close_kernel": 5,
                "min_component_area": 15,
                "fill_holes_max_area": 500,
            },
            "resize": "bilinear probability, nearest-neighbor label mask",
            "input_adaptation": input_adaptation,
        },
    }
