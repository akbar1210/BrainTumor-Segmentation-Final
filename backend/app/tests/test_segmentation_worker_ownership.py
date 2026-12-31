from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.segmentation_service import (
    create_segmentation,
)


class FakeDatabase:
    def __init__(self, owned_job=None):
        self.owned_job = owned_job
        self.statements = []

    def scalar(self, statement):
        self.statements.append(statement)
        return self.owned_job


def test_inference_result_requires_worker_id():
    db = FakeDatabase()

    with pytest.raises(
        ValueError,
        match="worker_id wajib diberikan",
    ):
        create_segmentation(
            db=db,
            user=SimpleNamespace(id=uuid4()),
            payload=SimpleNamespace(
                result_type="prediction",
                model_name="attention_unet",
            ),
            inference_job_id=uuid4(),
            model_key="attention_unet",
        )

    assert db.statements == []


def test_inference_result_rejects_worker_without_ownership():
    db = FakeDatabase(owned_job=None)

    with pytest.raises(
        PermissionError,
        match="tidak lagi memiliki lease",
    ):
        create_segmentation(
            db=db,
            user=SimpleNamespace(id=uuid4()),
            payload=SimpleNamespace(
                result_type="prediction",
                model_name="attention_unet",
            ),
            inference_job_id=uuid4(),
            model_key="attention_unet",
            worker_id=uuid4(),
        )

    assert len(db.statements) == 1


def test_inference_result_ownership_query_locks_job_row():
    db = FakeDatabase(owned_job=None)

    with pytest.raises(PermissionError):
        create_segmentation(
            db=db,
            user=SimpleNamespace(id=uuid4()),
            payload=SimpleNamespace(
                result_type="prediction",
                model_name="attention_unet",
            ),
            inference_job_id=uuid4(),
            model_key="attention_unet",
            worker_id=uuid4(),
        )

    statement = db.statements[0]

    assert statement._for_update_arg is not None
