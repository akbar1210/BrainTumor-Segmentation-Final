import time
import base64

import cv2
import numpy as np

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.model_config import ATTENTION_UNET_INPUT_SIZE
from app.services.ai.preprocessing import (
    resize_label_mask,
    encode_mask_png,
)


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
    return np.clip(
        np.asarray(probability, dtype=np.float32), 0.0, 1.0
    )


def _predict_probability(model, batch: np.ndarray) -> np.ndarray:
    """Run one sample; compatible with callable and predict-only models."""
    try:
        output = model(batch, training=False)
        if hasattr(output, "numpy"):
            output = output.numpy()
        return _to_foreground_probability(np.asarray(output)[0])
    except Exception:
        output = model.predict(batch, verbose=0)
        return _to_foreground_probability(np.asarray(output)[0])


def _predict_probability_batch(
    model,
    batch: np.ndarray,
) -> list[np.ndarray]:
    """Predict TTA transforms in one batch, falling back safely per sample.

    A batch-capable model needs one forward pass for all five TTA views.
    Some older/custom model wrappers expose a fixed batch dimension or
    reject batched eager calls, so the fallback preserves the old behavior.
    """
    expected_count = int(batch.shape[0])
    output = None

    try:
        output = model(batch, training=False)
        if hasattr(output, "numpy"):
            output = output.numpy()
    except Exception:
        try:
            output = model.predict(batch, verbose=0)
        except Exception:
            output = None

    if output is not None:
        values = np.asarray(output)
        if values.ndim == 4 and values.shape[0] == expected_count:
            return [
                _to_foreground_probability(values[index])
                for index in range(expected_count)
            ]

    # Compatibility fallback: do not assume every model wrapper accepts
    # a batch dimension greater than one.
    return [
        _predict_probability(model, batch[index:index + 1])
        for index in range(expected_count)
    ]


def _recommended_threshold(probability: np.ndarray) -> float:
    """Data-derived Otsu recommendation; a recommendation, not calibration."""
    finite = np.asarray(probability, dtype=np.float32)
    finite = finite[np.isfinite(finite)]
    if (
        finite.size == 0
        or float(finite.max()) - float(finite.min()) < 1e-6
    ):
        return 0.50
    scaled = np.clip(finite * 255.0, 0, 255).astype(np.uint8)
    value, _ = cv2.threshold(
        scaled, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    return float(np.clip(value / 255.0, 0.03, 0.95))


def _probability_statistics(probability: np.ndarray) -> dict:
    """Compact, finite-only probability distribution diagnostics."""
    values = np.asarray(probability, dtype=np.float32)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return {"count": 0, "min": None, "max": None, "mean": None,
                "median": None, "std": None, "percentiles": {}}
    percentiles = np.percentile(values, [1, 5, 25, 50, 75, 95, 99])
    return {
        "count": int(values.size),
        "min": float(values.min()),
        "max": float(values.max()),
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "std": float(values.std()),
        "percentiles": {
            str(key): float(value)
            for key, value in zip((1, 5, 25, 50, 75, 95, 99), percentiles)
        },
    }


def _encode_probability_png(probability: np.ndarray) -> str:
    """Lossless 16-bit grayscale probability map for later thresholding."""
    encoded = np.clip(
        probability * 65535.0, 0, 65535
    ).astype(np.uint16)
    ok, buffer = cv2.imencode(".png", encoded)
    if not ok:
        raise RuntimeError(
            "Gagal mengenkode probability map Attention U-Net."
        )
    return base64.b64encode(buffer.tobytes()).decode("ascii")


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
        (
            hole_count,
            hole_labels,
            hole_stats,
            _,
        ) = cv2.connectedComponentsWithStats(
            inverse, connectivity=4
        )
        for label_id in range(1, hole_count):
            if int(
                hole_stats[label_id, cv2.CC_STAT_AREA]
            ) <= 500:
                cleaned[hole_labels == label_id] = 1
    return cleaned


def run_attention_unet(
    rgb_image: np.ndarray,
    threshold: float | None = 0.03,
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
        raise ValueError(
            "Input Attention U-Net harus 2D dengan 3 channel."
        )
    if rgb_image.dtype != np.uint8:
        raise ValueError(
            "Input Attention U-Net harus berupa RGB uint8."
        )
    if not np.isfinite(rgb_image).all():
        raise ValueError(
            "Input Attention U-Net mengandung NaN atau infinity."
        )
    if threshold is not None and not 0.01 <= threshold <= 1.0:
        raise ValueError(
            "Threshold Attention U-Net harus di antara 0.01 dan 1.0."
        )

    original_height, original_width = rgb_image.shape[:2]
    # Match Kaggle keras_prob_tta():
    # OpenCV bilinear resize, float32 / 255.
    resized = cv2.resize(
        rgb_image,
        (ATTENTION_UNET_INPUT_SIZE, ATTENTION_UNET_INPUT_SIZE),
        interpolation=cv2.INTER_LINEAR,
    ).astype(np.float32) / 255.0
    input_tensor = np.expand_dims(resized, axis=0)

    started = time.perf_counter()
    # Kaggle v11.1 TTA_MODE='flip_rot': original + 3 flips + 90° rot.
    # Stack the five views to reduce five sequential model calls to one batch
    # call on batch-capable runtimes. _predict_probability_batch retains a
    # per-sample fallback for wrappers with fixed batch-size constraints.
    tta_batch = np.stack(
        [
            resized,
            resized[:, ::-1],
            resized[::-1],
            resized[::-1, ::-1],
            np.rot90(resized, k=1),
        ],
        axis=0,
    ).astype(np.float32, copy=False)
    raw_probabilities = _predict_probability_batch(model, tta_batch)
    probabilities = [
        raw_probabilities[0],
        raw_probabilities[1][:, ::-1],
        raw_probabilities[2][::-1, :],
        raw_probabilities[3][::-1, ::-1],
        np.rot90(raw_probabilities[4], k=-1).copy(),
    ]
    tta_diagnostics = [
        {
            "transform": name,
            **_probability_statistics(probability),
        }
        for name, probability in zip(
            (
                "original",
                "horizontal_flip_inverse",
                "vertical_flip_inverse",
                "both_flips_inverse",
                "rot90_inverse",
            ),
            probabilities,
        )
    ]

    averaged_model = np.mean(probabilities, axis=0).astype(np.float32)
    averaged_model = np.clip(averaged_model, 0.0, 1.0)
    recommended_threshold = _recommended_threshold(averaged_model)
    applied_threshold = (
        recommended_threshold
        if threshold is None
        else float(threshold)
    )
    # Resize probabilities (not labels) to the source dimensions
    # before thresholding.
    averaged = cv2.resize(
        averaged_model,
        (original_width, original_height),
        interpolation=cv2.INTER_LINEAR,
    )
    averaged = np.clip(averaged, 0.0, 1.0)
    binary_before_cleanup = (averaged > applied_threshold).astype(np.uint8)
    foreground_before_cleanup = int(np.count_nonzero(binary_before_cleanup))
    binary = _cleanup_binary_mask(binary_before_cleanup)
    foreground_after_cleanup = int(np.count_nonzero(binary))
    elapsed_ms = (time.perf_counter() - started) * 1000

    # Nearest-neighbor is required for categorical masks.
    mask = resize_label_mask(
        binary, original_width, original_height
    )
    foreground_pixels = int(np.count_nonzero(mask))
    total_pixels = int(mask.size)
    percentage = (
        foreground_pixels / total_pixels * 100
        if total_pixels
        else 0.0
    )
    has_foreground = foreground_pixels > 0

    class_statistics = [
        {
            "class_id": 0,
            "class_name": "Background",
            "pixel_count": total_pixels - foreground_pixels,
            "percentage": round(
                (total_pixels - foreground_pixels)
                / total_pixels
                * 100,
                4,
            )
            if total_pixels
            else 0.0,
        },
        {
            "class_id": 1,
            "class_name": "Tumor foreground (binary)",
            "pixel_count": foreground_pixels,
            "percentage": round(percentage, 4),
        },
    ]

    return {
        "model": "Attention U-Net",
        "model_key": "attention_unet",
        "inference_time_ms": round(elapsed_ms, 3),
        "image": {
            "width": original_width,
            "height": original_height,
        },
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
        "threshold": applied_threshold,
        "threshold_mode": (
            "automatic_recommendation"
            if threshold is None
            else "manual"
        ),
        "recommended_threshold": recommended_threshold,
        "probability_map": {
            "format": "PNG",
            "encoding": "base64",
            "bit_depth": 16,
            "data": _encode_probability_png(averaged_model),
            "width": ATTENTION_UNET_INPUT_SIZE,
            "height": ATTENTION_UNET_INPUT_SIZE,
        },
        "has_foreground": has_foreground,
        "empty_mask_reason": None
        if has_foreground
        else (
            "Tidak ada piksel foreground di atas "
            f"threshold {applied_threshold:.3f}."
        ),
        "diagnostics": {
            "output_shape": [
                1,
                ATTENTION_UNET_INPUT_SIZE,
                ATTENTION_UNET_INPUT_SIZE,
                4,
            ],
            "input_shape": list(input_tensor.shape),
            "input_image_statistics": {
                "dtype": str(rgb_image.dtype),
                "min": float(rgb_image.min()),
                "max": float(rgb_image.max()),
                "mean": float(np.mean(rgb_image, dtype=np.float64)),
                "std": float(np.std(rgb_image, dtype=np.float64)),
                "channel_means_rgb": [
                    float(v) for v in rgb_image.mean(axis=(0, 1))
                ],
                "channel_stds_rgb": [
                    float(v) for v in rgb_image.std(axis=(0, 1))
                ],
            },
            "unique_mask_labels": [
                int(v) for v in np.unique(mask)
            ],
            "foreground_pixel_count": foreground_pixels,
            "normalization": "RGB float32 /255",
            "threshold": applied_threshold,
            "threshold_selection": (
                "automatic_recommendation"
                if threshold is None
                else "manual"
            ),
            "recommended_threshold": recommended_threshold,
            "threshold_method": (
                "Otsu on foreground probability "
                "(initial recommendation only)"
            ),
            "probability_definition": "1 - P(background)",
            "output_interpretation": (
                "4-channel softmax; channel 0 is background, "
                "channels 1-3 pooled as foreground"
            ),
            "probability_map_retained": True,
            "probability_map_resolution": [
                ATTENTION_UNET_INPUT_SIZE,
                ATTENTION_UNET_INPUT_SIZE,
            ],
            "tta_mode": "flip_rot",
            "tta_passes": 5,
            "cleanup": {
                "close_kernel": 5,
                "min_component_area": 15,
                "fill_holes_max_area": 500,
            },
            "probability_statistics": _probability_statistics(averaged_model),
            "tta_probability_statistics": tta_diagnostics,
            "foreground_pixels_before_cleanup": foreground_before_cleanup,
            "foreground_pixels_after_cleanup": foreground_after_cleanup,
            "foreground_pixels_before_threshold": int(
                np.count_nonzero(averaged > 0.0)
            ),
            "source_probability_statistics": _probability_statistics(averaged),
            "resize": (
                "bilinear probability, "
                "nearest-neighbor label mask"
            ),
        },
    }
