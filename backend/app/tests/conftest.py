import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.api.dependencies import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.mri_image import MRIImage
from app.models.patient import Patient


class FakeDatabase:
    """
    Database tiruan untuk pengujian API.

    Mendukung pengambilan MRIImage dan Patient
    yang diperlukan oleh pemeriksaan RBAC.
    """

    def __init__(self, image=None, patient=None):
        self.image = image
        self.patient = patient

    def get(self, model, identity):
        if model is MRIImage:
            if (
                self.image is not None
                and str(self.image.id) == str(identity)
            ):
                return self.image

        if model is Patient:
            if (
                self.patient is not None
                and str(self.patient.id) == str(identity)
            ):
                return self.patient

        return None

    def close(self):
        pass


@pytest.fixture
def test_user():
    return SimpleNamespace(
        id=uuid.uuid4(),
        email="tester@example.com",
        full_name="AI Test User",
        role="researcher",
        is_active=True,
    )


@pytest.fixture
def test_patient(test_user):
    """
    Pasien dimiliki oleh researcher yang sedang login.
    """

    return SimpleNamespace(
        id=uuid.uuid4(),
        created_by_id=test_user.id,
        patient_code="PAT-TEST-001",
        subject_label="Test Patient",
    )


@pytest.fixture
def test_mri_file(tmp_path):
    file_path = tmp_path / "test_mri.png"

    image = Image.new(
        "RGB",
        (256, 256),
        color=(120, 100, 90),
    )

    image.save(file_path)

    return file_path


@pytest.fixture
def test_mri_image(test_mri_file, test_patient):
    """
    MRI tiruan yang terhubung dengan pasien pengujian.
    """

    return SimpleNamespace(
        id=uuid.uuid4(),
        patient_id=test_patient.id,
        file_path=str(test_mri_file),
        filename="test_mri.png",
        original_filename="test_mri.png",
        stored_filename="test_mri.png",
        slice_number=1,
        width=256,
        height=256,
        modality="MRI",
        mime_type="image/png",
        file_size=test_mri_file.stat().st_size,
    )


@pytest.fixture
def fake_db(test_mri_image, test_patient):
    return FakeDatabase(
        image=test_mri_image,
        patient=test_patient,
    )


@pytest.fixture
def client(test_user, fake_db):
    """
    Client umum untuk pengujian API.

    Tidak mengubah environment aplikasi.
    """

    def override_get_current_user():
        return test_user

    def override_get_db():
        return fake_db

    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(
            app,
            client=("127.0.0.1", 50000),
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def ai_client(test_user, fake_db, monkeypatch):
    """
    Client khusus pengujian AI.

    Menggunakan environment testing agar endpoint inference
    sinkron dapat diuji tanpa mengubah proteksi production.
    """

    monkeypatch.setattr(
        settings,
        "environment",
        "testing",
    )

    def override_get_current_user():
        return test_user

    def override_get_db():
        return fake_db

    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(
            app,
            client=("127.0.0.1", 50000),
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def unauthenticated_client(fake_db):
    """
    Client untuk pengujian endpoint tanpa autentikasi.
    """

    def override_get_db():
        return fake_db

    app.dependency_overrides[get_db] = override_get_db

    app.dependency_overrides.pop(
        get_current_user,
        None,
    )

    try:
        with TestClient(
            app,
            client=("127.0.0.1", 50000),
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.clear()
