import time

import numpy as np

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.model_config import ATTENTION_UNET_INPUT_SIZE
from app.services.ai.preprocessing import (
    preprocess_attention_unet,
    resize_label_mask,
    encode_mask_png,
)

ATTENTION_CLASSES = {
    0: "Background",
    1: "Glioma",
    2: "Meningioma",
    3: "Pituitary",
}


def run_attention_unet(
    rgb_image: np.ndarray,
    threshold: float = 0.50,
) -> dict:
    """Run Attention U-Net and return a 4-class grayscale PNG mask."""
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

    if not 0.01 <= threshold <= 1.0:
        raise ValueError("Threshold Attention U-Net diantara 0.01 dan 1.0.")

    original_height, original_width = rgb_image.shape[:2]
    input_tensor = preprocess_attention_unet(
        rgb_image,
        ATTENTION_UNET_INPUT_SIZE,
    )

    started = time.perf_counter()
    prediction = np.asarray(
        model.predict(input_tensor, verbose=0)
    )
    elapsed_ms = (time.perf_counter() - started) * 1000

    expected_shape = (
        1,
        ATTENTION_UNET_INPUT_SIZE,
        ATTENTION_UNET_INPUT_SIZE,
        4,
    )
    if prediction.shape != expected_shape:
        raise RuntimeError(
            f"Output Attention U-Net tidak sesuai. "
            f"Diharapkan {expected_shape}, ditemukan {prediction.shape}."
        )
    if not np.isfinite(prediction).all():
        raise RuntimeError("Output Attention U-Net mengandung NaN.")

    probabilities = prediction[0]
    # Preserve the four-class decision. The threshold only suppresses a
    # predicted foreground label when its winning class probability is low.
    predicted_class = np.argmax(probabilities, axis=-1)
    predicted_confidence = np.max(probabilities, axis=-1)
    mask = np.where(
        (predicted_class > 0) & (predicted_confidence >= threshold),
        predicted_class,
        0,
    ).astype(np.uint8)
    mask = resize_label_mask(mask, original_width, original_height)

    unique_ids = set(np.unique(mask).tolist())
    if not unique_ids.issubset(set(ATTENTION_CLASSES)):
        raise RuntimeError(
            f"Mask Attention U-Net memiliki ID kelas tidak valid: {unique_ids}"
        )

    class_statistics = []
    detected_classes = []
    for class_id, class_name in ATTENTION_CLASSES.items():
        pixel_count = int(np.count_nonzero(mask == class_id))
        percentage = pixel_count / mask.size * 100 if mask.size else 0.0
        class_statistics.append({
            "class_id": class_id,
            "class_name": class_name,
            "pixel_count": pixel_count,
            "percentage": round(percentage, 4),
        })
        if class_id != 0 and pixel_count:
            detected_classes.append(class_name)

    has_foreground = bool(np.any(mask > 0))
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
            "class_count": 4,
            "class_id_range": [0, 3],
            "label_schema": "with_background",
        },
        "classes": class_statistics,
        "detected_classes": detected_classes,
        "class_mapping": ATTENTION_CLASSES,
        "threshold": threshold,
        "has_foreground": has_foreground,
        "empty_mask_reason": (
            None
            if has_foreground
            else "Model memprediksi seluruh piksel sebagai Background."
        ),
        "diagnostics": {
            "output_shape": list(prediction.shape),
            "input_shape": list(input_tensor.shape),
            "unique_mask_labels": sorted(int(value) for value in unique_ids),
            "foreground_pixel_count": int(np.count_nonzero(mask)),
            "normalization": "RGB float32 /255",
            "threshold": threshold,
            "threshold_mode": "winning_semantic_class_probability",
            "resize": "bilinear input, nearest-neighbor label mask",
        },
    }
