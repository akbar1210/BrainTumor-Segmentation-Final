
import uuid

import pytest

from app.api.routes import ai_inference as ai_routes


@pytest.mark.api
@pytest.mark.ai
def test_ai_inference_health(
    ai_client,
    monkeypatch,
):
    def fake_get_status():
        return {
            "device": "cpu",
            "models": {
                "attention_unet": {
                    "loaded": True,
                    "path": "attention_unet/model.keras",
                    "error": None,
                },
                "yolo11_seg": {
                    "loaded": True,
                    "path": "yolo11_seg/best.pt",
                    "error": None,
                },
            },
        }

    monkeypatch.setattr(
        ai_routes.ai_model_manager,
        "get_status",
        fake_get_status,
    )

    response = ai_client.get(
        "/api/ai/inference/health"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert data["service"] == "AI Inference Engine"
    assert data["device"] == "cpu"
    assert data["ready"] is True


@pytest.mark.api
@pytest.mark.ai
def test_ai_inference_requires_authentication(
    unauthenticated_client,
):
    response = unauthenticated_client.get(
        "/api/ai/inference/health"
    )

    assert response.status_code == 401


@pytest.mark.api
@pytest.mark.ai
def test_inference_image_not_found(
    ai_client,
):
    missing_id = uuid.uuid4()

    response = ai_client.post(
        f"/api/ai/inference/attention-unet/{missing_id}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "MRI tidak ditemukan."


@pytest.mark.api
@pytest.mark.ai
def test_inference_file_not_found(
    ai_client,
    test_mri_image,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_routes,
        "mri_file_exists",
        lambda file_path: False,
    )

    response = ai_client.post(
        f"/api/ai/inference/attention-unet/{test_mri_image.id}"
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "File MRI tidak ditemukan di penyimpanan."
    )


@pytest.mark.api
@pytest.mark.ai
def test_inference_model_runtime_error(
    ai_client,
    test_mri_image,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_routes,
        "mri_file_exists",
        lambda file_path: True,
    )

    def fake_run_inference(
        file_path,
        model_name,
        confidence=0.25,
    ):
        raise RuntimeError(
            "Model AI belum siap."
        )

    monkeypatch.setattr(
        ai_routes,
        "run_inference",
        fake_run_inference,
    )

    response = ai_client.post(
        f"/api/ai/inference/attention-unet/{test_mri_image.id}"
    )

    assert response.status_code == 503

    assert response.json()["detail"] == (
        "Model AI belum siap."
    )


@pytest.mark.api
@pytest.mark.ai
def test_model_comparison_endpoint(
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

    def fake_run_compare(
        file_path,
        confidence=0.25,
    ):
        calls["file_path"] = file_path
        calls["confidence"] = confidence

        return {
            "success": True,
            "results": {
                "attention_unet": {
                    "success": True,
                    "inference_time_ms": 100.0,
                    "detected_classes": [1],
                },
                "yolo11_seg": {
                    "success": True,
                    "inference_time_ms": 80.0,
                    "detected_classes": [1, 2],
                },
            },
        }

    monkeypatch.setattr(
        ai_routes,
        "run_compare",
        fake_run_compare,
    )

    response = ai_client.post(
        f"/api/ai/inference/compare/{test_mri_image.id}",
        params={"confidence": 0.35},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert "results" in data

    assert "attention_unet" in data["results"]
    assert "yolo11_seg" in data["results"]

    assert data["mri"]["image_id"] == str(test_mri_image.id)
    assert data["mri"]["slice_number"] == 1

    assert calls["file_path"] == test_mri_image.file_path
    assert calls["confidence"] == 0.35
