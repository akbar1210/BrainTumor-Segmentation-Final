"""Run a model-only smoke test without API authentication or DB access.

Usage from the backend directory:
    python -m app.scripts.verify_ai_inference \
        "C:\\path\\to\\mri.png" --model both
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.preprocessing import decode_mask_png
from app.services.ai.attention_inference import run_attention_unet
from app.services.ai.yolo_inference import run_yolo11


def load_rgb_image(path: Path) -> np.ndarray:
    if not path.is_file():
        raise FileNotFoundError(f"File MRI tidak ditemukan: {path}")
    with Image.open(path) as image:
        image.load()
        return np.asarray(
            image.convert("RGB"), dtype=np.uint8
        ).copy()


def summarize(name: str, result: dict) -> dict:
    mask_info = result.get("mask") or {}
    encoded = mask_info.get("data")
    if not encoded:
        raise RuntimeError(
            f"{name}: model tidak mengembalikan PNG mask."
        )

    mask = decode_mask_png(encoded)
    if mask.ndim != 2:
        raise RuntimeError(
            f"{name}: mask bukan array 2D: {mask.shape}"
        )

    values, counts = np.unique(mask, return_counts=True)
    pixels = int(mask.size)
    foreground = int(np.count_nonzero(mask))
    summary = {
        "model": name,
        "mask_shape": list(mask.shape),
        "mask_dtype": str(mask.dtype),
        "class_ids_present": [int(value) for value in values],
        "class_pixel_counts": {
            str(int(value)): int(count)
            for value, count in zip(values, counts)
        },
        "foreground_pixels": foreground,
        "foreground_percentage": (
            round(foreground / pixels * 100, 4) if pixels else 0
        ),
        "inference_time_ms": result.get("inference_time_ms"),
        "detected_classes": result.get("detected_classes", []),
    }
    if foreground == 0:
        summary["warning"] = (
            "Model menghasilkan mask seluruhnya Background. "
            "Pipeline mask berhasil, tetapi model tidak mendeteksi "
            "foreground pada gambar uji ini. Periksa kesesuaian "
            "preprocessing, label, dan kualitas bobot model."
        )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Smoke test Attention U-Net / YOLO11-Seg"
    )
    parser.add_argument(
        "image",
        type=Path,
        help="Path file MRI 2D (PNG/JPG/TIFF)",
    )
    parser.add_argument(
        "--model",
        choices=("attention_unet", "yolo11_seg", "both", "ensemble"),
        default="both",
    )
    parser.add_argument("--confidence", type=float, default=0.25)
    args = parser.parse_args()
    if not 0.01 <= args.confidence <= 1.0:
        parser.error("--confidence harus berada di antara 0.01 dan 1.0")

    image = load_rgb_image(args.image)
    if args.model in {"both", "ensemble"}:
        requested = ["attention_unet", "yolo11_seg"]
    else:
        requested = [args.model]
    output = {
        "image": str(args.image.resolve()),
        "image_shape": list(image.shape),
        "model_source_policy": (
            ai_model_manager.get_status()["source"]
        ),
        "results": [],
    }

    for model_name in requested:
        if model_name == "attention_unet":
            loaded = ai_model_manager.load_attention_unet()
        else:
            loaded = ai_model_manager.load_yolo11()
        if not loaded:
            state = ai_model_manager.get_status()["models"][
                model_name
            ]
            raise RuntimeError(
                f"{model_name} gagal dimuat: {state.get('error')}"
            )
        if model_name == "attention_unet":
            result = run_attention_unet(image)
        else:
            result = run_yolo11(
                image, confidence=args.confidence
            )
        output["results"].append(summarize(model_name, result))

    output["model_status"] = ai_model_manager.get_status()
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
