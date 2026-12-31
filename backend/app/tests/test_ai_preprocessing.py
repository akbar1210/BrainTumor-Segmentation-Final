
import pytest

from app.api.routes import ai_inference as ai_routes


@pytest.mark.api
@pytest.mark.ai
def test_attention_unet_endpoint(
    ai_client,
    test_mri_image,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_routes,
        "mri_file_exists",
        lambda file_path: True,
    )

    calls = {}

    def fake_run_inference(
        file_path,
        model_name,
        confidence=0.25,
    ):
        calls["file_path"] = file_path
        calls["model_name"] = model_name
        calls["confidence"] = confidence

        return {
            "success": True,
            "model": "attention_unet",
            "inference_time_ms": 100.0,
            "detected_classes": [1, 2],
            "class_statistics": [],
            "mask_base64": "",
        }

    monkeypatch.setattr(
        ai_routes,
        "run_inference",
        fake_run_inference,
    )

    response = ai_client.post(
        f"/api/ai/inference/attention-unet/{test_mri_image.id}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert data["model"] == "attention_unet"

    assert data["mri"]["image_id"] == str(test_mri_image.id)
    assert data["mri"]["patient_id"] == str(test_mri_image.patient_id)
    assert data["mri"]["slice_number"] == 1

    assert calls["file_path"] == test_mri_image.file_path
    assert calls["model_name"] == "attention_unet"


@pytest.mark.api
@pytest.mark.ai
def test_yolo11_endpoint(
    ai_client,
    test_mri_image,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_routes,
        "mri_file_exists",
        lambda file_path: True,
    )

    calls = {}

    def fake_run_inference(
        file_path,
        model_name,
        confidence=0.25,
    ):
        calls["file_path"] = file_path
        calls["model_name"] = model_name
        calls["confidence"] = confidence

        return {
            "success": True,
            "model": "yolo11_seg",
            "inference_time_ms": 80.0,
            "detected_classes": [1],
            "instances": [],
            "mask_base64": "",
        }

    monkeypatch.setattr(
        ai_routes,
        "run_inference",
        fake_run_inference,
    )

    response = ai_client.post(
        f"/api/ai/inference/yolo11/{test_mri_image.id}",
        params={"confidence": 0.4},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert data["model"] == "yolo11_seg"

    assert data["mri"]["image_id"] == str(test_mri_image.id)
    assert data["mri"]["slice_number"] == 1

    assert calls["file_path"] == test_mri_image.file_path
    assert calls["model_name"] == "yolo11_seg"
    assert calls["confidence"] == 0.4


@pytest.mark.api
@pytest.mark.ai
def test_yolo11_default_confidence(
    ai_client,
    test_mri_image,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_routes,
        "mri_file_exists",
        lambda file_path: True,
    )

    calls = {}

    def fake_run_inference(
        file_path,
        model_name,
        confidence=0.25,
    ):
        calls["confidence"] = confidence

        return {
            "success": True,
            "model": "yolo11_seg",
            "inference_time_ms": 80.0,
            "instances": [],
        }

    monkeypatch.setattr(
        ai_routes,
        "run_inference",
        fake_run_inference,
    )

    response = ai_client.post(
        f"/api/ai/inference/yolo11/{test_mri_image.id}"
    )

    assert response.status_code == 200

    assert calls["confidence"] == pytest.approx(0.25)

    data = response.json()

    assert data["model"] == "yolo11_seg"
    assert data["mri"]["slice_number"] == 1
