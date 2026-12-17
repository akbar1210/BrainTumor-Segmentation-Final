"""Compare Ultralytics predictions for an RGB array and its BGR equivalent.

Run from backend:
    python -m app.scripts.test_yolo_rgb_bgr "C:/path/to/mri.png"
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.services.ai.inference_engine import ensure_models_loaded
from app.services.ai.model_manager import ai_model_manager
from app.services.ai.model_config import YOLO11_INPUT_SIZE


def _to_numpy(value) -> np.ndarray:
    """Convert tensor/array-like value to NumPy array."""
    if hasattr(value, "detach"):
        return value.detach().cpu().numpy()
    return np.asarray(value)


def summarize(result) -> dict:
    boxes = getattr(result, "boxes", None)
    masks = getattr(result, "masks", None)
    confidences = []
    class_ids = []
    if boxes is not None and len(boxes):
        conf = _to_numpy(boxes.conf)
        cls = _to_numpy(boxes.cls)
        confidences = [round(float(v), 6) for v in conf.reshape(-1)]
        class_ids = [int(v) for v in cls.reshape(-1)]
    mask_pixels = 0
    mask_shape = None
    if masks is not None and getattr(masks, "data", None) is not None:
        data = _to_numpy(masks.data)
        mask_shape = list(data.shape)
        mask_pixels = int(np.count_nonzero(data >= 0.5))
    return {
        "detections": len(boxes) if boxes is not None else 0,
        "confidences": confidences,
        "class_ids": class_ids,
        "mask_shape": mask_shape,
        "mask_foreground_pixels_at_0_5": mask_pixels,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    if not args.image.is_file():
        raise SystemExit(f"Image tidak ditemukan: {args.image}")

    ensure_models_loaded("yolo11_seg")
    model = ai_model_manager.yolo11
    with Image.open(args.image) as source:
        rgb = np.asarray(source.convert("RGB"), dtype=np.uint8).copy()
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    common = {
        "imgsz": YOLO11_INPUT_SIZE,
        "conf": 0.001,
        "iou": 0.85,
        "agnostic_nms": False,
        "max_det": 10,
        "verbose": False,
        "retina_masks": True,
    }
    rgb_result = model.predict(source=rgb, **common)[0]
    bgr_result = model.predict(source=bgr, **common)[0]

    channel_means = rgb.mean(axis=(0, 1))
    report = {
        "image": str(args.image.resolve()),
        "shape": list(rgb.shape),
        "dtype": str(rgb.dtype),
        "channel_means_rgb": [
            round(float(v), 4) for v in channel_means
        ],
        "rgb_direct": summarize(rgb_result),
        "bgr_converted": summarize(bgr_result),
        "note": (
            "Ultralytics NumPy input is treated as BGR. "
            "The production inference path now converts app RGB to BGR."
        ),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
