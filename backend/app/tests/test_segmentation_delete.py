from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import MagicMock

from app.api.routes import segmentation


def test_delete_segmentation_removes_all_unique_mask_versions(monkeypatch):
    result_id = uuid4()
    result = SimpleNamespace(
        id=result_id,
        mask_path="blomp://original/segmentations/current.png",
    )
    versions = [
        SimpleNamespace(mask_path="blomp://original/segmentations/v1.png"),
        SimpleNamespace(mask_path="blomp://original/segmentations/v1.png"),
        SimpleNamespace(mask_path="blomp://original/segmentations/v2.png"),
    ]
    db = MagicMock()
    db.scalars.return_value.all.return_value = versions
    delete_object = MagicMock()

    monkeypatch.setattr(
        segmentation,
        "require_segmentation_access",
        lambda **kwargs: result,
    )
    monkeypatch.setattr(segmentation, "delete_object", delete_object)

    response = segmentation.delete_result(
        result_id=result_id,
        db=db,
        current_user=SimpleNamespace(id=uuid4(), role="researcher"),
    )

    assert response["success"] is True
    assert response["deleted_mask_objects"] == 3
    assert response["failed_mask_objects"] == 0
    db.delete.assert_called_once_with(result)
    db.commit.assert_called_once()
    assert delete_object.call_count == 3


def test_delete_segmentation_reports_storage_cleanup_failure(monkeypatch):
    result = SimpleNamespace(
        id=uuid4(),
        mask_path="blomp://original/segmentations/current.png",
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    monkeypatch.setattr(
        segmentation,
        "require_segmentation_access",
        lambda **kwargs: result,
    )
    monkeypatch.setattr(
        segmentation,
        "delete_object",
        MagicMock(side_effect=RuntimeError("storage unavailable")),
    )

    response = segmentation.delete_result(
        result_id=result.id,
        db=db,
        current_user=SimpleNamespace(id=uuid4(), role="researcher"),
    )

    assert response["success"] is True
    assert response["storage_cleanup_warning"] is True
    assert response["failed_mask_objects"] == 1
    db.commit.assert_called_once()
