
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.api.routes.mri as mri_routes
from app.models.audit_log import AuditLog
from app.models.mri_image import MRIImage
from app.api.dependencies import get_current_user
from app.db.session import get_db


@pytest.fixture
def upload_test_context(monkeypatch):
    patient_id = uuid4()

    user = SimpleNamespace(
        id=uuid4(),
        email="researcher@example.com",
        role="researcher",
        is_active=True,
    )

    db = MagicMock()

    app = FastAPI()

    app.include_router(
        mri_routes.router,
        prefix="/api",
    )

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user

    monkeypatch.setattr(
        mri_routes,
        "require_patient_access",
        lambda **kwargs: None,
    )

    try:
        with TestClient(
            app,
            raise_server_exceptions=False,
        ) as client:
            yield SimpleNamespace(
                client=client,
                db=db,
                user=user,
                patient_id=patient_id,
            )
    finally:
        app.dependency_overrides.clear()


def mock_stored_mri(file_path):
    return {
        "original_filename": "test_mri.png",
        "stored_filename": "test_mri.png",
        "file_path": file_path,
        "mime_type": "image/png",
        "file_size": len(b"fake-mri-image"),
        "width": 256,
        "height": 256,
        "sha256": "test-checksum",
    }


def perform_upload(context):
    return context.client.post(
        "/api/mri/upload",
        data={
            "patient_id": str(context.patient_id),
            "slice_number": "1",
        },
        files={
            "file": (
                "test_mri.png",
                b"fake-upload-content",
                "image/png",
            ),
        },
    )


def mock_blomp_upload(monkeypatch, blomp_uri):
    async def fake_validate_and_store(upload):
        return mock_stored_mri(blomp_uri)

    monkeypatch.setattr(
        mri_routes,
        "validate_and_store_mri",
        fake_validate_and_store,
    )


def test_blomp_file_is_deleted_when_database_commit_fails(
    upload_test_context,
    monkeypatch,
):
    context = upload_test_context

    blomp_uri = "blomp://original/test_mri.png"

    mock_blomp_upload(
        monkeypatch,
        blomp_uri,
    )

    delete_mock = MagicMock()

    monkeypatch.setattr(
        mri_routes,
        "delete_stored_mri",
        delete_mock,
    )

    context.db.commit.side_effect = RuntimeError(
        "Simulated database commit failure"
    )

    response = perform_upload(context)

    assert response.status_code == 500

    added_objects = [
        call.args[0]
        for call in context.db.add.call_args_list
    ]
    assert context.db.add.call_count == 2
    assert sum(isinstance(item, MRIImage) for item in added_objects) == 1
    assert sum(isinstance(item, AuditLog) for item in added_objects) == 1
    context.db.commit.assert_called_once()
    context.db.rollback.assert_called_once()
    context.db.refresh.assert_not_called()

    delete_mock.assert_called_once_with(blomp_uri)


def test_blomp_file_is_preserved_when_refresh_fails_after_commit(
    upload_test_context,
    monkeypatch,
):
    context = upload_test_context

    blomp_uri = "blomp://original/test_mri.png"

    mock_blomp_upload(
        monkeypatch,
        blomp_uri,
    )

    delete_mock = MagicMock()

    monkeypatch.setattr(
        mri_routes,
        "delete_stored_mri",
        delete_mock,
    )

    context.db.refresh.side_effect = RuntimeError(
        "Simulated refresh failure"
    )

    response = perform_upload(context)

    assert response.status_code == 500

    added_objects = [
        call.args[0]
        for call in context.db.add.call_args_list
    ]
    assert context.db.add.call_count == 2
    assert sum(isinstance(item, MRIImage) for item in added_objects) == 1
    assert sum(isinstance(item, AuditLog) for item in added_objects) == 1
    context.db.commit.assert_called_once()
    context.db.refresh.assert_called_once()
    context.db.rollback.assert_called_once()

    delete_mock.assert_not_called()


@pytest.mark.parametrize(
    "file_path",
    [
        "C:/storage/original/test_mri.png",
        "/tmp/storage/original/test_mri.png",
    ],
)
def test_local_file_path_is_rejected_without_deletion(
    upload_test_context,
    monkeypatch,
    file_path,
):
    context = upload_test_context

    async def fake_validate_and_store(upload):
        return mock_stored_mri(file_path)

    monkeypatch.setattr(
        mri_routes,
        "validate_and_store_mri",
        fake_validate_and_store,
    )

    delete_mock = MagicMock()

    monkeypatch.setattr(
        mri_routes,
        "delete_stored_mri",
        delete_mock,
    )

    response = perform_upload(context)

    assert response.status_code == 500

    context.db.add.assert_not_called()
    context.db.commit.assert_not_called()
    context.db.rollback.assert_called_once()

    delete_mock.assert_not_called()


def test_local_file_is_deleted_when_database_commit_fails(
    upload_test_context,
    monkeypatch,
):
    context = upload_test_context
    local_uri = "local://mri/test_mri.png"

    async def fake_validate_and_store(upload):
        return mock_stored_mri(local_uri)

    monkeypatch.setattr(
        mri_routes,
        "validate_and_store_mri",
        fake_validate_and_store,
    )

    delete_mock = MagicMock()
    monkeypatch.setattr(
        mri_routes,
        "delete_stored_mri",
        delete_mock,
    )
    context.db.commit.side_effect = RuntimeError(
        "Simulated database commit failure"
    )

    response = perform_upload(context)

    assert response.status_code == 500
    context.db.rollback.assert_called_once()
    delete_mock.assert_called_once_with(local_uri)


def test_local_mri_preview_is_streamed_through_authenticated_route(
    upload_test_context,
    monkeypatch,
):
    context = upload_test_context
    mri = SimpleNamespace(
        id=uuid4(),
        file_path="local://mri/test_mri.png",
        mime_type="image/png",
    )

    monkeypatch.setattr(
        mri_routes,
        "require_mri_access",
        lambda **kwargs: mri,
    )
    monkeypatch.setattr(
        mri_routes,
        "read_mri_bytes",
        lambda file_path: b"stored-image-bytes",
    )

    response = context.client.get(
        f"/api/mri/{mri.id}/preview"
    )

    assert response.status_code == 200
    assert response.content == b"stored-image-bytes"
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "private, no-store"
