
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.api.routes import ai_preprocessing


def _user():
    return SimpleNamespace(id=uuid4(), role="researcher", is_active=True)


def _record():
    return SimpleNamespace(
        id=uuid4(),
        image_type="preprocessed",
        source_image_id=uuid4(),
        file_path="blomp://original/mri/derived.png",
    )


def test_delete_preprocessed_mri_removes_record_and_storage(
    monkeypatch,
):
    record = _record()
    db = MagicMock()
    db.scalar.side_effect = [record, None, None, None, None, None]
    delete_storage = MagicMock()

    monkeypatch.setattr(
        ai_preprocessing,
        "require_mri_access",
        lambda **kwargs: record,
    )
    monkeypatch.setattr(
        ai_preprocessing,
        "delete_stored_mri",
        delete_storage,
    )

    response = ai_preprocessing.delete_preprocessed_mri(
        processed_image_id=record.id,
        db=db,
        current_user=_user(),
    )

    assert response["success"] is True
    assert response["storage_cleanup_warning"] is False
    db.delete.assert_called_once_with(record)
    db.commit.assert_called_once()
    delete_storage.assert_called_once_with(record.file_path)


def test_delete_preprocessed_mri_blocks_referenced_records(
    monkeypatch,
):
    record = _record()
    db = MagicMock()
    db.scalar.side_effect = [record, uuid4()]
    delete_storage = MagicMock()

    monkeypatch.setattr(
        ai_preprocessing,
        "require_mri_access",
        lambda **kwargs: record,
    )
    monkeypatch.setattr(
        ai_preprocessing,
        "delete_stored_mri",
        delete_storage,
    )

    with pytest.raises(HTTPException) as error:
        ai_preprocessing.delete_preprocessed_mri(
            processed_image_id=record.id,
            db=db,
            current_user=_user(),
        )

    assert error.value.status_code == 409
    db.delete.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()
    delete_storage.assert_not_called()


def test_delete_preprocessed_mri_never_deletes_original(
    monkeypatch,
):
    record = _record()
    record.image_type = "original"
    db = MagicMock()

    monkeypatch.setattr(
        ai_preprocessing,
        "require_mri_access",
        lambda **kwargs: record,
    )

    with pytest.raises(HTTPException) as error:
        ai_preprocessing.delete_preprocessed_mri(
            processed_image_id=record.id,
            db=db,
            current_user=_user(),
        )

    assert error.value.status_code == 409
    db.delete.assert_not_called()
    db.commit.assert_not_called()
