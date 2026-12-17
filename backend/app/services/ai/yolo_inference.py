import time

import cv2
import numpy as np

from app.services.ai.model_manager import ai_model_manager
from app.services.ai.model_config import YOLO11_INPUT_SIZE
from app.services.ai.preprocessing import encode_mask_png
from app.services.ai.adaptive_preprocessing import prepare_yolo_input

YOLO_CLASSES = {
    0: "Glioma",
    1: "Meningioma",
    2: "Pituitary",
}
YOLO_TO_APP_CLASS = {
    0: 1,
    1: 2,
    2: 3,
}
APP_CLASSES = {
    0: "Background",
    1: "Glioma",
    2: "Meningioma",
    3: "Pituitary",
}


def _to_numpy(value) -> np.ndarray:
    """Convert an Ultralytics tensor or numpy array to numpy."""
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        value = value.numpy()
    return np.asarray(value)


def run_yolo11(
    rgb_image: np.ndarray,
    confidence: float = 0.25,
) -> dict:
    """Run YOLO11-Seg and compose a 4-label semantic mask at original size."""
    model = ai_model_manager.yolo11
    if model is None:
        raise RuntimeError("YOLO11-Seg belum dimuat.")
    if not 0.01 <= confidence <= 1.0:
        raise ValueError(
            "Confidence harus berada di antara 0.01 dan 1.0."
        )

    # Validate and prepare BGR before reading dimensions; malformed inputs
    # therefore raise a clear ValueError from the adaptive preprocessor.
    yolo_bgr_image, input_adaptation = prepare_yolo_input(rgb_image)
    height, width = rgb_image.shape[:2]

    started = time.perf_counter()
    # Kaggle v11.1 obtains candidate masks with a low floor, then applies
    # the user-controlled confidence threshold after inference.
    results = model.predict(
        source=yolo_bgr_image,
        imgsz=YOLO11_INPUT_SIZE,
        conf=0.001,
        iou=0.85,
        agnostic_nms=False,
        max_det=10,
        verbose=False,
        retina_masks=True,
    )
    elapsed_ms = (time.perf_counter() - started) * 1000

    if not results:
        raise RuntimeError("YOLO tidak menghasilkan objek Results.")

    result = results[0]
    boxes_obj = getattr(result, "boxes", None)
    masks_obj = getattr(result, "masks", None)
    detection_count = len(boxes_obj) if boxes_obj is not None else 0

    raw_confidences = (
        _to_numpy(boxes_obj.conf).astype(float).reshape(-1)
        if detection_count
        else np.asarray([], dtype=np.float32)
    )
    raw_classes = (
        _to_numpy(boxes_obj.cls).astype(int).reshape(-1)
        if detection_count
        else np.asarray([], dtype=np.int32)
    )
    raw_mask_pixel_count = 0
    raw_mask_shapes = []
    if masks_obj is not None and getattr(masks_obj, "data", None) is not None:
        raw_masks = _to_numpy(masks_obj.data)
        raw_mask_shapes = [list(raw_masks.shape)]
        if raw_masks.ndim == 3:
            raw_mask_pixel_count = int(
                np.count_nonzero(raw_masks >= 0.5)
            )

    semantic_mask = np.zeros((height, width), dtype=np.uint8)
    instances = []

    if detection_count > 0 and masks_obj is None:
        raise RuntimeError(
            "YOLO mendeteksi bounding box tetapi tidak menghasilkan "
            "instance masks. Pastikan checkpoint yang dimuat adalah "
            "model task=segment."
        )

    if detection_count > 0:
        masks = _to_numpy(masks_obj.data)
        classes = raw_classes
        confidences = raw_confidences
        boxes = _to_numpy(boxes_obj.xyxy).astype(float)

        if not (
            len(masks)
            == len(classes)
            == len(confidences)
            == len(boxes)
            == detection_count
        ):
            raise RuntimeError(
                "Jumlah instance masks, class, confidence, dan bounding "
                "boxes YOLO tidak konsisten."
            )

        # Highest-confidence instance claims overlapping pixels first.
        order = np.argsort(
            -(confidences * np.sqrt(np.maximum(1.0, np.asarray([
                np.count_nonzero(np.asarray(m, dtype=np.float32) >= 0.5)
                for m in masks
            ], dtype=np.float32)))),
            kind="stable",
        )
        for source_index in order:
            # The slider is a post-inference filter, matching Kaggle's
            # low-confidence candidate collection followed by class filtering.
            if float(confidences[source_index]) < confidence:
                continue
            yolo_class_id = int(classes[source_index])
            if yolo_class_id not in YOLO_TO_APP_CLASS:
                raise RuntimeError(
                    "YOLO menghasilkan class ID di luar mapping: "
                    f"{yolo_class_id}."
                )

            app_class_id = YOLO_TO_APP_CLASS[yolo_class_id]
            instance_mask = np.asarray(
                masks[source_index], dtype=np.float32
            )

            if instance_mask.ndim != 2:
                raise RuntimeError(
                    "Instance mask YOLO harus 2D; ditemukan "
                    f"{instance_mask.shape}."
                )

            # retina_masks=True should produce native-size masks. Resize
            # only when a runtime version returns a different shape.
            if instance_mask.shape != (height, width):
                instance_mask = cv2.resize(
                    instance_mask,
                    (width, height),
                    interpolation=cv2.INTER_NEAREST,
                )

            binary_mask = (instance_mask >= 0.5).astype(np.uint8)
            if int(np.count_nonzero(binary_mask)) < 30:
                continue
            binary_mask = cv2.morphologyEx(
                binary_mask,
                cv2.MORPH_OPEN,
                np.ones((2, 2), dtype=np.uint8),
            )
            binary_mask = cv2.morphologyEx(
                binary_mask,
                cv2.MORPH_CLOSE,
                np.ones((5, 5), dtype=np.uint8),
            )
            component_count, component_labels, component_stats, _ = (
                cv2.connectedComponentsWithStats(binary_mask, connectivity=8)
            )
            cleaned = np.zeros_like(binary_mask)
            for component_id in range(1, component_count):
                if int(component_stats[component_id, cv2.CC_STAT_AREA]) >= 30:
                    cleaned[component_labels == component_id] = 1
            binary_mask = cleaned
            pixel_count = int(np.count_nonzero(binary_mask))
            if pixel_count == 0:
                continue

            writable = (binary_mask > 0) & (semantic_mask == 0)
            semantic_mask[writable] = app_class_id

            box = boxes[source_index]
            instances.append({
                "instance_id": len(instances) + 1,
                "class_id": yolo_class_id,
                "application_class_id": app_class_id,
                "class_name": YOLO_CLASSES[yolo_class_id],
                "confidence": round(float(confidences[source_index]), 6),
                "pixel_count": pixel_count,
                "area_percentage": round(
                    pixel_count / (width * height) * 100,
                    4,
                ),
                "bounding_box": {
                    "x1": round(float(box[0]), 2),
                    "y1": round(float(box[1]), 2),
                    "x2": round(float(box[2]), 2),
                    "y2": round(float(box[3]), 2),
                },
                "mask": {
                    "format": "PNG",
                    "encoding": "base64",
                    "data": encode_mask_png(binary_mask),
                    "width": width,
                    "height": height,
                    "label_schema": "binary_instance",
                },
            })

    class_statistics = []
    detected_classes = []
    for app_class_id, class_name in APP_CLASSES.items():
        pixel_count = int(
            np.count_nonzero(semantic_mask == app_class_id)
        )
        percentage = (
            pixel_count / semantic_mask.size * 100
            if semantic_mask.size
            else 0.0
        )
        statistic = {
            "class_id": app_class_id,
            "class_name": class_name,
            "pixel_count": pixel_count,
            "percentage": round(percentage, 4),
        }
        if app_class_id:
            statistic["yolo_class_id"] = app_class_id - 1
        class_statistics.append(statistic)
        if app_class_id and pixel_count:
            detected_classes.append(class_name)

    has_foreground = bool(np.any(semantic_mask > 0))
    return {
        "model": "YOLO11-Seg",
        "model_key": "yolo11_seg",
        "inference_time_ms": round(elapsed_ms, 3),
        "image": {
            "width": width,
            "height": height,
        },
        "mask": {
            "format": "PNG",
            "encoding": "base64",
            "data": encode_mask_png(semantic_mask),
            "width": width,
            "height": height,
            "class_count": 4,
            "class_id_range": [0, 3],
            "label_schema": "with_background",
        },
        "classes": class_statistics,
        "detected_classes": detected_classes,
        "instance_count": len(instances),
        "instances": instances,
        "class_mapping": YOLO_TO_APP_CLASS,
        "has_foreground": has_foreground,
        "empty_mask_reason": (
            None
            if has_foreground
            else (
                "Tidak ada instance yang melewati confidence threshold "
                f"{confidence:.2f}."
            )
        ),
        "diagnostics": {
            "input_shape": [height, width, 3],
            "input_color_order": "RGB",
            "yolo_source_color_order": "BGR",
            "input_adaptation": input_adaptation,
            "input_dtype": str(rgb_image.dtype),
            "input_channel_means_rgb": [
                round(float(value), 4)
                for value in rgb_image.mean(axis=(0, 1))
            ],
            "inference_size": YOLO11_INPUT_SIZE,
            "confidence_threshold": confidence,
            "raw_detection_count": detection_count,
            "raw_confidence_max": (
                round(float(raw_confidences.max()), 6)
                if raw_confidences.size else None
            ),
            "raw_confidence_min": (
                round(float(raw_confidences.min()), 6)
                if raw_confidences.size else None
            ),
            "raw_confidences": [
                round(float(value), 6)
                for value in raw_confidences.tolist()
            ],
            "raw_class_ids": [int(value) for value in raw_classes.tolist()],
            "raw_mask_shapes": raw_mask_shapes,
            "raw_mask_foreground_pixels_at_0_5": raw_mask_pixel_count,
            "valid_instance_count": len(instances),
            "foreground_pixel_count": int(
                np.count_nonzero(semantic_mask)
            ),
            "unique_mask_labels": sorted(
                int(value) for value in np.unique(semantic_mask)
            ),
            "mask_resolution": [height, width],
            "retina_masks": True,
            "inference_confidence_floor": 0.001,
            "iou_nms": 0.85,
            "agnostic_nms": False,
            "max_detections": 10,
            "post_filter_confidence": confidence,
            "minimum_instance_area": 30,
        },
    }
