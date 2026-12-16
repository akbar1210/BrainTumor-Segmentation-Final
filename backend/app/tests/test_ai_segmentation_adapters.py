import base64
import io

import numpy as np
from PIL import Image

from app.services.ai import attention_inference, yolo_inference


def decode_mask(encoded: str) -> np.ndarray:
    raw = base64.b64decode(encoded)
    with Image.open(io.BytesIO(raw)) as image:
        return np.asarray(image.convert("L"))


class FakeAttentionModel:
    def predict(self, tensor, verbose=0):
        output = np.zeros((1, 512, 512, 4), dtype=np.float32)
        output[..., 0] = 0.9
        output[:, 180:330, 180:330, 0] = 0.05
        output[:, 180:330, 180:330, 2] = 0.95
        return output


class FakeBoxes:
    def __init__(self, count=1):
        self.cls = np.array([0], dtype=np.float32)[:count]
        self.conf = np.array([0.91], dtype=np.float32)[:count]
        self.xyxy = np.array([[8, 7, 30, 29]], dtype=np.float32)[:count]

    def __len__(self):
        return len(self.cls)


class FakeMasks:
    def __init__(self, count=1):
        self.data = np.zeros((count, 40, 50), dtype=np.float32)
        if count:
            self.data[:, 8:30, 10:35] = 0.95


class FakeResult:
    def __init__(self, with_detection=True):
        self.boxes = FakeBoxes(1 if with_detection else 0)
        self.masks = FakeMasks(1) if with_detection else None


class FakeYOLOModel:
    def __init__(self, with_detection=True):
        self.result = FakeResult(with_detection)

    def predict(self, **kwargs):
        return [self.result]


def test_attention_unet_returns_original_size_semantic_mask(monkeypatch):
    monkeypatch.setattr(
        attention_inference.ai_model_manager,
        "attention_unet",
        FakeAttentionModel(),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = attention_inference.run_attention_unet(image)
    mask = decode_mask(result["mask"]["data"])

    assert mask.shape == (40, 50)
    assert set(np.unique(mask)).issubset({0, 1, 2, 3})
    assert 2 in np.unique(mask)
    assert result["has_foreground"] is True
    assert result["detected_classes"] == ["Meningioma"]


def test_yolo11_maps_native_class_ids_to_application_ids(monkeypatch):
    monkeypatch.setattr(
        yolo_inference.ai_model_manager,
        "yolo11",
        FakeYOLOModel(with_detection=True),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = yolo_inference.run_yolo11(image, confidence=0.25)
    mask = decode_mask(result["mask"]["data"])

    assert mask.shape == (40, 50)
    assert set(np.unique(mask)).issubset({0, 1, 2, 3})
    assert 1 in np.unique(mask)
    assert result["instances"][0]["class_id"] == 0
    assert result["instances"][0]["application_class_id"] == 1
    assert result["has_foreground"] is True


def test_yolo11_no_detections_returns_explicit_empty_mask(monkeypatch):
    monkeypatch.setattr(
        yolo_inference.ai_model_manager,
        "yolo11",
        FakeYOLOModel(with_detection=False),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = yolo_inference.run_yolo11(image, confidence=0.95)
    mask = decode_mask(result["mask"]["data"])

    assert mask.shape == (40, 50)
    assert np.count_nonzero(mask) == 0
    assert result["has_foreground"] is False
    assert result["instance_count"] == 0
    assert "confidence threshold" in result["empty_mask_reason"]


def test_attention_unet_threshold_suppresses_low_conf_foreground(
    monkeypatch,
):
    monkeypatch.setattr(
        attention_inference.ai_model_manager,
        "attention_unet",
        FakeAttentionModel(),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = attention_inference.run_attention_unet(image, threshold=0.99)
    mask = decode_mask(result["mask"]["data"])

    assert np.count_nonzero(mask) == 0
    assert result["threshold"] == 0.99
    assert result["has_foreground"] is False
