from pathlib import Path
import base64

import cv2
import numpy as np

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.preprocessing import load_mri_image
from app.services.ai.attention_inference import run_attention_unet
from app.services.ai.yolo_inference import run_yolo11
from app.services.ai.preprocessing import encode_mask_png


def _decode_png(encoded: str) -> np.ndarray:
    raw = base64.b64decode(encoded)
    image = cv2.imdecode(
        np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_UNCHANGED
    )
    if image is None or image.ndim != 2:
        raise RuntimeError(
            "Mask model tidak dapat dibaca sebagai PNG grayscale."
        )
    return image


def ensure_models_loaded(model_name: str = "all") -> None:
    """Load only the requested model(s), then fail with the real load error."""
    requested = (
        ("attention_unet", "yolo11_seg")
        if model_name in {"all", "combined"}
        else (model_name,)
    )
    valid = {"attention_unet", "yolo11_seg", "combined"}
    if any(name not in valid for name in requested):
        raise ValueError(f"Model tidak dikenal: {model_name}")

    loaders = {
        "attention_unet": ai_model_manager.load_attention_unet,
        "yolo11_seg": ai_model_manager.load_yolo11,
    }

    for name in requested:
        current = ai_model_manager.get_status()["models"][name]
        if current["loaded"] and current.get("verified"):
            continue
        if not loaders[name]():
            latest = ai_model_manager.get_status()["models"][name]
            raise RuntimeError(
                latest.get("error")
                or (
                    f"Gagal memuat model {name}. "
                    "Periksa konfigurasi dan log worker."
                )
            )


def _build_combined_result(
    attention: dict,
    yolo: dict,
    attention_mask: np.ndarray,
    yolo_mask: np.ndarray,
    width: int,
    height: int,
    confidence: float,
    attention_threshold: float,
) -> dict:
    """Build the strict-intersection ensemble result."""
    # Conservative semantic ensemble: keep YOLO class only where Attention
    # foreground independently supports that pixel. No class is invented.
    combined_mask = np.where(
        attention_mask > 0, yolo_mask, 0
    ).astype(np.uint8)
    combined_mask = cv2.resize(
        combined_mask,
        (width, height),
        interpolation=cv2.INTER_NEAREST,
    )

    class_names = ["Background", "Glioma", "Meningioma", "Pituitary"]
    classes = []
    total = combined_mask.size
    for class_id, class_name in enumerate(class_names):
        pixels = int(np.count_nonzero(combined_mask == class_id))
        percentage = round(pixels / total * 100, 4) if total else 0.0
        classes.append(
            {
                "class_id": class_id,
                "class_name": class_name,
                "pixel_count": pixels,
                "percentage": percentage,
            }
        )

    has_foreground = bool(np.any(combined_mask > 0))
    inference_time = round(
        attention["inference_time_ms"] + yolo["inference_time_ms"], 3
    )
    empty_reason = (
        None
        if has_foreground
        else (
            "Tidak ada piksel yang menjadi foreground pada Attention "
            "U-Net sekaligus instance YOLO yang lolos confidence filter."
        )
    )

    return {
        "model": "Ensemble (Attention U-Net ∩ YOLO11-Seg)",
        "model_key": "combined",
        "inference_time_ms": inference_time,
        "image": {"width": width, "height": height},
        "mask": {
            "format": "PNG",
            "encoding": "base64",
            "data": encode_mask_png(combined_mask),
            "width": width,
            "height": height,
            "class_count": 4,
            "class_id_range": [0, 3],
            "label_schema": "with_background",
        },
        "classes": classes,
        "detected_classes": [
            c["class_name"]
            for c in classes
            if c["class_id"] > 0 and c["pixel_count"] > 0
        ],
        "has_foreground": has_foreground,
        "empty_mask_reason": empty_reason,
        "probability_map": attention.get("probability_map"),
        "recommended_threshold": attention.get("recommended_threshold"),
        "diagnostics": {
            "ensemble_method": "strict_intersection",
            "attention_threshold": attention_threshold,
            "yolo_confidence_threshold": confidence,
            "attention_foreground_pixels": int(
                np.count_nonzero(attention_mask)
            ),
            "yolo_foreground_pixels": int(np.count_nonzero(yolo_mask)),
            "ensemble_foreground_pixels": int(
                np.count_nonzero(combined_mask)
            ),
            "class_source": (
                "YOLO class IDs retained only in Attention foreground"
            ),
        },
    }


def run_inference(
    file_path: str | Path,
    model_name: str,
    confidence: float = 0.25,
    attention_threshold: float = 0.03,
) -> dict:
    """Load MRI, lazily load the requested model, and return mask result."""
    if model_name not in {"attention_unet", "yolo11_seg", "combined"}:
        raise ValueError(f"Model tidak dikenal: {model_name}")

    ensure_models_loaded(model_name)
    rgb_image, width, height = load_mri_image(file_path)

    if model_name == "combined":
        attention = run_attention_unet(
            rgb_image, threshold=attention_threshold
        )
        yolo = run_yolo11(rgb_image, confidence=confidence)
        attention_mask = _decode_png(attention["mask"]["data"])
        yolo_mask = _decode_png(yolo["mask"]["data"])
        result = _build_combined_result(
            attention,
            yolo,
            attention_mask,
            yolo_mask,
            width,
            height,
            confidence,
            attention_threshold,
        )
    elif model_name == "attention_unet":
        result = run_attention_unet(
            rgb_image, threshold=attention_threshold
        )
    else:
        result = run_yolo11(rgb_image, confidence=confidence)

    result["success"] = True
    result["source_image"] = {
        "width": width,
        "height": height,
        "filename": Path(str(file_path)).name,
    }
    result["diagnostics"] = {
        **result.get("diagnostics", {}),
        "model_loaded": True,
        "model_verified": True,
        "source_width": width,
        "source_height": height,
    }
    return result


def run_compare(
    file_path: str | Path,
    confidence: float = 0.25,
    attention_threshold: float = 0.03,
) -> dict:
    """Run both segmentation models against the same original MRI."""
    ensure_models_loaded("all")
    rgb_image, width, height = load_mri_image(file_path)

    attention_result = run_attention_unet(
        rgb_image, threshold=attention_threshold
    )
    yolo_result = run_yolo11(rgb_image, confidence=confidence)

    return {
        "success": True,
        "mode": "comparison",
        "source_image": {
            "width": width,
            "height": height,
            "filename": Path(str(file_path)).name,
        },
        "models": {
            "attention_unet": attention_result,
            "yolo11_seg": yolo_result,
        },
        "total_inference_time_ms": round(
            attention_result["inference_time_ms"]
            + yolo_result["inference_time_ms"],
            3,
        ),
    }
