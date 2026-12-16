from pathlib import Path

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.preprocessing import load_mri_image
from app.services.ai.attention_inference import run_attention_unet
from app.services.ai.yolo_inference import run_yolo11


def ensure_models_loaded(model_name: str = "all") -> None:
    """Load only the requested model(s), then fail with the real load error."""
    requested = (
        ("attention_unet", "yolo11_seg")
        if model_name == "all"
        else (model_name,)
    )
    if any(name not in {"attention_unet", "yolo11_seg"} for name in requested):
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


def run_inference(
    file_path: str | Path,
    model_name: str,
    confidence: float = 0.25,
    attention_threshold: float = 0.50,
) -> dict:
    """Load MRI, lazily load the requested model, and return mask result."""
    if model_name not in {"attention_unet", "yolo11_seg"}:
        raise ValueError(f"Model tidak dikenal: {model_name}")

    ensure_models_loaded(model_name)
    rgb_image, width, height = load_mri_image(file_path)

    if model_name == "attention_unet":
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
    attention_threshold: float = 0.50,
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
