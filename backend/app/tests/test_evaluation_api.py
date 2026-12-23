import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import evaluation as evaluation_routes
from app.models.audit_log import AuditLog
from app.models.evaluation_result import EvaluationResult
from app.schemas.evaluation import EvaluationRequest


class FakeEvaluationDatabase:
    def __init__(self, records=None):
        self.records = records or []
        self.added = []
        self.committed = False
        self.rolled_back = False

    def add(self, record):
        self.added.append(record)

    def commit(self):
        self.committed = True

    def refresh(self, record):
        pass

    def rollback(self):
        self.rolled_back = True

    def get(self, model, identity):
        if model is EvaluationResult:
            for record in self.records + self.added:
                if str(record.id) == str(identity):
                    return record

        return None

    def scalars(self, statement):
        return SimpleNamespace(
            all=lambda: self.records
        )


@pytest.fixture
def api_user():
    return SimpleNamespace(
        id=uuid.uuid4(),
        role="researcher",
        is_active=True,
    )


@pytest.fixture
def api_image():
    return SimpleNamespace(
        id=uuid.uuid4(),
    )


@pytest.fixture
def api_ground_truth(api_image):
    return SimpleNamespace(
        id=uuid.uuid4(),
        image_id=api_image.id,
        model_name="manual",
        result_type="manual",
        version=2,
    )


@pytest.fixture
def api_predictions(api_image):
    return [
        SimpleNamespace(
            id=uuid.uuid4(),
            image_id=api_image.id,
            model_name="attention_unet",
            result_type="prediction",
            version=1,
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            image_id=api_image.id,
            model_name="yolo11_seg",
            result_type="prediction",
            version=1,
        ),
    ]


@pytest.fixture
def evaluation_payload(api_image, api_ground_truth, api_predictions):
    return EvaluationRequest(
        image_id=api_image.id,
        ground_truth_result_id=api_ground_truth.id,
        prediction_result_ids=[
            prediction.id
            for prediction in api_predictions
        ],
    )


def test_create_evaluation_success(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
    api_predictions,
    evaluation_payload,
):
    db = FakeEvaluationDatabase()

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    def fake_require_segmentation_access(
        db,
        user,
        result_id,
        action,
    ):
        assert action == "read"

        if str(result_id) == str(api_ground_truth.id):
            return api_ground_truth

        for prediction in api_predictions:
            if str(result_id) == str(prediction.id):
                return prediction

        raise AssertionError("Unexpected segmentation ID")

    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        fake_require_segmentation_access,
    )

    expected_data = {
        "success": True,
        "evaluation_type": "model_comparison",
        "image_id": str(api_image.id),
        "models": {
            "attention_unet": {
                "metrics": {"pixel_accuracy": 0.95}
            },
            "yolo11_seg": {
                "metrics": {"pixel_accuracy": 0.90}
            },
        },
    }

    monkeypatch.setattr(
        evaluation_routes,
        "compare_saved_predictions",
        lambda **kwargs: expected_data,
    )

    record = evaluation_routes.create_evaluation(
        payload=evaluation_payload,
        db=db,
        current_user=api_user,
    )

    assert isinstance(record, EvaluationResult)
    assert record.image_id == api_image.id
    assert record.created_by_id == api_user.id
    assert record.ground_truth_result_id == api_ground_truth.id
    assert record.ground_truth_version == 2
    assert record.evaluation_data == expected_data

    assert db.committed is True
    assert db.rolled_back is False
    assert sum(isinstance(item, EvaluationResult) for item in db.added) == 1
    assert sum(isinstance(item, AuditLog) for item in db.added) == 1


def test_create_evaluation_rejects_duplicate_prediction_ids(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
    api_predictions,
):
    db = FakeEvaluationDatabase()

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    payload = EvaluationRequest(
        image_id=api_image.id,
        ground_truth_result_id=api_ground_truth.id,
        prediction_result_ids=[
            api_predictions[0].id,
            api_predictions[0].id,
        ],
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 422
    assert "tidak boleh duplikat" in exc.value.detail
    assert db.added == []
    assert db.committed is False


def test_create_evaluation_rejects_ground_truth_as_prediction(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
):
    db = FakeEvaluationDatabase()

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    payload = EvaluationRequest(
        image_id=api_image.id,
        ground_truth_result_id=api_ground_truth.id,
        prediction_result_ids=[
            api_ground_truth.id,
        ],
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 422
    assert "Ground truth" in exc.value.detail
    assert db.added == []


def test_create_evaluation_rejects_inaccessible_image(
    monkeypatch,
    api_user,
    evaluation_payload,
):
    db = FakeEvaluationDatabase()

    def deny_access(**kwargs):
        raise HTTPException(
            status_code=403,
            detail="Tidak memiliki akses.",
        )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        deny_access,
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=evaluation_payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 403
    assert db.added == []


def test_create_evaluation_handles_missing_mask_file(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
    api_predictions,
    evaluation_payload,
):
    db = FakeEvaluationDatabase()

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    def fake_require_segmentation_access(
        db,
        user,
        result_id,
        action,
    ):
        if str(result_id) == str(api_ground_truth.id):
            return api_ground_truth

        return api_predictions[0]

    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        fake_require_segmentation_access,
    )

    monkeypatch.setattr(
        evaluation_routes,
        "compare_saved_predictions",
        lambda **kwargs: (_ for _ in ()).throw(
            FileNotFoundError("mask.png")
        ),
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=evaluation_payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 404
    assert "mask.png" in exc.value.detail
    assert db.added == []


def test_create_evaluation_handles_invalid_masks(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
    api_predictions,
    evaluation_payload,
):
    db = FakeEvaluationDatabase()

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    def fake_require_segmentation_access(
        db,
        user,
        result_id,
        action,
    ):
        if str(result_id) == str(api_ground_truth.id):
            return api_ground_truth

        return api_predictions[0]

    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        fake_require_segmentation_access,
    )

    monkeypatch.setattr(
        evaluation_routes,
        "compare_saved_predictions",
        lambda **kwargs: (_ for _ in ()).throw(
            ValueError("Ukuran mask tidak sesuai.")
        ),
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=evaluation_payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 422
    assert "Ukuran mask" in exc.value.detail
    assert db.added == []


def test_create_evaluation_rolls_back_on_database_error(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
    api_predictions,
    evaluation_payload,
):
    class FailingDatabase(FakeEvaluationDatabase):
        def commit(self):
            raise RuntimeError("Database commit failed")

    db = FailingDatabase()

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    def fake_require_segmentation_access(
        db,
        user,
        result_id,
        action,
    ):
        if str(result_id) == str(api_ground_truth.id):
            return api_ground_truth

        return next(
            prediction
            for prediction in api_predictions
            if str(prediction.id) == str(result_id)
        )

    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        fake_require_segmentation_access,
    )

    monkeypatch.setattr(
        evaluation_routes,
        "compare_saved_predictions",
        lambda **kwargs: {"success": True},
    )

    with pytest.raises(
        RuntimeError,
        match="Database commit failed",
    ):
        evaluation_routes.create_evaluation(
            payload=evaluation_payload,
            db=db,
            current_user=api_user,
        )

    assert sum(isinstance(item, EvaluationResult) for item in db.added) == 1
    assert sum(isinstance(item, AuditLog) for item in db.added) == 1
    assert db.rolled_back is True


def test_get_image_evaluations_requires_image_access(
    monkeypatch,
    api_user,
    api_image,
):
    db = FakeEvaluationDatabase()

    def deny_access(**kwargs):
        raise HTTPException(
            status_code=403,
            detail="Tidak memiliki akses.",
        )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        deny_access,
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.get_image_evaluations(
            image_id=api_image.id,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 403


def test_get_image_evaluations_returns_history(
    monkeypatch,
    api_user,
    api_image,
):
    records = [
        SimpleNamespace(
            id=uuid.uuid4(),
            image_id=api_image.id,
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            image_id=api_image.id,
        ),
    ]

    db = FakeEvaluationDatabase(records=records)

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    result = evaluation_routes.get_image_evaluations(
        image_id=api_image.id,
        db=db,
        current_user=api_user,
    )

    assert result == records
    assert len(result) == 2


def test_get_evaluation_detail_returns_record(
    monkeypatch,
    api_user,
    api_image,
):
    record = EvaluationResult(
        id=uuid.uuid4(),  # TAMBAHKAN BARIS INI
        image_id=api_image.id,
        created_by_id=api_user.id,
        ground_truth_result_id=uuid.uuid4(),
        ground_truth_version=1,
        evaluation_data={"success": True},
    )

    db = FakeEvaluationDatabase(
        records=[record],
    )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    result = evaluation_routes.get_evaluation_detail(
        evaluation_id=record.id,
        db=db,
        current_user=api_user,
    )

    assert result is record


def test_get_evaluation_detail_returns_404_for_missing_record(
    monkeypatch,
    api_user,
):
    db = FakeEvaluationDatabase()

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.get_evaluation_detail(
            evaluation_id=uuid.uuid4(),
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 404
    assert "tidak ditemukan" in exc.value.detail


def test_get_evaluation_detail_rejects_inaccessible_image(
    monkeypatch,
    api_user,
    api_image,
):
    record = EvaluationResult(
        id=uuid.uuid4(),  # TAMBAHKAN BARIS INI
        image_id=api_image.id,
        created_by_id=api_user.id,
        ground_truth_result_id=uuid.uuid4(),
        ground_truth_version=1,
        evaluation_data={"success": True},
    )

    db = FakeEvaluationDatabase(
        records=[record],
    )

    def deny_access(**kwargs):
        raise HTTPException(
            status_code=403,
            detail="Tidak memiliki akses.",
        )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        deny_access,
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.get_evaluation_detail(
            evaluation_id=record.id,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 403


def test_create_evaluation_rejects_ai_prediction_as_ground_truth(
    monkeypatch,
    api_user,
    api_image,
    api_predictions,
):
    db = FakeEvaluationDatabase()
    invalid_ground_truth = SimpleNamespace(
        id=uuid.uuid4(),
        image_id=api_image.id,
        model_name="attention_unet",
        result_type="prediction",
        version=1,
    )
    payload = EvaluationRequest(
        image_id=api_image.id,
        ground_truth_result_id=invalid_ground_truth.id,
        prediction_result_ids=[api_predictions[0].id],
    )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )
    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        lambda **kwargs: invalid_ground_truth,
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 422
    assert "Ground truth hanya boleh" in exc.value.detail
    assert db.added == []
    assert db.committed is False


def test_create_evaluation_rejects_ground_truth_from_another_mri(
    monkeypatch,
    api_user,
    api_image,
    api_predictions,
):
    db = FakeEvaluationDatabase()
    other_image_ground_truth = SimpleNamespace(
        id=uuid.uuid4(),
        image_id=uuid.uuid4(),
        model_name="manual",
        result_type="edited",
        version=1,
    )
    payload = EvaluationRequest(
        image_id=api_image.id,
        ground_truth_result_id=other_image_ground_truth.id,
        prediction_result_ids=[api_predictions[0].id],
    )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )
    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        lambda **kwargs: other_image_ground_truth,
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 422
    assert "Ground truth harus berasal" in exc.value.detail
    assert db.added == []


def test_create_evaluation_rejects_prediction_from_another_mri(
    monkeypatch,
    api_user,
    api_image,
    api_ground_truth,
    api_predictions,
):
    db = FakeEvaluationDatabase()
    other_image_prediction = SimpleNamespace(
        id=api_predictions[0].id,
        image_id=uuid.uuid4(),
        model_name="attention_unet",
        result_type="prediction",
        version=1,
    )
    payload = EvaluationRequest(
        image_id=api_image.id,
        ground_truth_result_id=api_ground_truth.id,
        prediction_result_ids=[other_image_prediction.id],
    )

    monkeypatch.setattr(
        evaluation_routes,
        "require_mri_access",
        lambda **kwargs: api_image,
    )

    def resolve_record(db, user, result_id, action):
        if result_id == api_ground_truth.id:
            return api_ground_truth
        return other_image_prediction

    monkeypatch.setattr(
        evaluation_routes,
        "require_segmentation_access",
        resolve_record,
    )

    with pytest.raises(HTTPException) as exc:
        evaluation_routes.create_evaluation(
            payload=payload,
            db=db,
            current_user=api_user,
        )

    assert exc.value.status_code == 422
    assert "Semua prediksi harus berasal" in exc.value.detail
    assert db.added == []
