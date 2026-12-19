from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import MagicMock

from app.schemas.segmentation import SegmentationUpdate
from app.services import segmentation_service


def test_editing_prediction_creates_separate_manual_edited_annotation(
    monkeypatch,
):
    image_id = uuid4()
    prediction_id = uuid4()
    original = SimpleNamespace(
        id=prediction_id,
        image_id=image_id,
        model_name="yolo11_seg",
        result_type="prediction",
        version=3,
        parameters={"dataset_provenance": {"dataset_id": "dataset-1"}},
    )
    user = SimpleNamespace(id=uuid4())
    db = MagicMock()
    db.scalar.return_value = original

    monkeypatch.setattr(
        segmentation_service,
        "get_mri_image",
        lambda **kwargs: SimpleNamespace(
            id=image_id,
            width=4,
            height=4,
        ),
    )
    monkeypatch.setattr(
        segmentation_service,
        "decode_and_validate_mask",
        lambda *args, **kwargs: __import__("numpy").zeros(
            (4, 4), dtype="uint8"
        ),
    )
    monkeypatch.setattr(
        segmentation_service,
        "save_mask_file",
        lambda mask: "segmentations/edited-mask.png",
    )
    monkeypatch.setattr(
        segmentation_service,
        "_create_version_snapshot",
        lambda result, user: SimpleNamespace(
            segmentation_result_id=result.id,
            version_number=result.version,
        ),
    )

    payload = SegmentationUpdate(
        mask_png_base64="cG5n",
        class_statistics={"classes": []},
        parameters={"refinement": {"source": "test"}},
    )

    saved = segmentation_service.update_segmentation(
        db=db,
        result=original,
        payload=payload,
        user=user,
    )

    assert saved.model_name == "manual"
    assert saved.result_type == "edited"
    assert saved.image_id == image_id
    assert saved.version == 1
    assert saved.parameters["source_result_id"] == str(prediction_id)
    assert saved.parameters["source_model_name"] == "yolo11_seg"
    assert saved.parameters["dataset_provenance"] == {
        "dataset_id": "dataset-1"
    }
    assert original.model_name == "yolo11_seg"
    assert original.result_type == "prediction"
    assert original.version == 3
    db.add.assert_called()
    db.commit.assert_called_once()
