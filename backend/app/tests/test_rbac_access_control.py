
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.access_control import (
    can_access_patient,
    validate_user_role,
)


class FakeDB:
    def __init__(self, assignment=None):
        self.assignment = assignment

    def scalar(self, statement):
        return self.assignment


def make_user(role, active=True):
    return SimpleNamespace(
        id=uuid4(),
        role=role,
        is_active=active,
    )


def make_patient(owner=None):
    return SimpleNamespace(
        id=uuid4(),
        created_by_id=owner,
    )


@pytest.mark.parametrize(
    "action",
    [
        "read",
        "manage",
        "inference",
        "annotate",
    ],
)
def test_admin_can_access_all_actions(action):
    admin = make_user("admin")
    patient = make_patient()

    assert can_access_patient(
        FakeDB(),
        admin,
        patient,
        action,
    ) is True


@pytest.mark.parametrize(
    "action",
    [
        "read",
        "manage",
        "inference",
        "annotate",
    ],
)
def test_researcher_can_access_own_patient(action):
    researcher = make_user("researcher")
    patient = make_patient(researcher.id)

    assert can_access_patient(
        FakeDB(),
        researcher,
        patient,
        action,
    ) is True


def test_researcher_cannot_access_other_patient():
    researcher = make_user("researcher")
    patient = make_patient(uuid4())

    assert can_access_patient(
        FakeDB(),
        researcher,
        patient,
        "read",
    ) is False


def test_annotator_can_read_and_annotate_assigned_patient(
    monkeypatch,
):
    import app.services.access_control as access

    annotator = make_user("annotator")
    patient = make_patient()

    monkeypatch.setattr(
        access,
        "get_patient_assignment",
        lambda db, user, patient_id: object(),
    )

    assert access.can_access_patient(
        FakeDB(),
        annotator,
        patient,
        "read",
    ) is True

    assert access.can_access_patient(
        FakeDB(),
        annotator,
        patient,
        "annotate",
    ) is True


def test_annotator_cannot_run_inference(monkeypatch):
    import app.services.access_control as access

    annotator = make_user("annotator")
    patient = make_patient()

    monkeypatch.setattr(
        access,
        "get_patient_assignment",
        lambda db, user, patient_id: object(),
    )

    assert access.can_access_patient(
        FakeDB(),
        annotator,
        patient,
        "inference",
    ) is False


def test_viewer_can_only_read_assigned_patient(monkeypatch):
    import app.services.access_control as access

    viewer = make_user("viewer")
    patient = make_patient()

    monkeypatch.setattr(
        access,
        "get_patient_assignment",
        lambda db, user, patient_id: object(),
    )

    assert access.can_access_patient(
        FakeDB(),
        viewer,
        patient,
        "read",
    ) is True

    assert access.can_access_patient(
        FakeDB(),
        viewer,
        patient,
        "annotate",
    ) is False

    assert access.can_access_patient(
        FakeDB(),
        viewer,
        patient,
        "manage",
    ) is False

    assert access.can_access_patient(
        FakeDB(),
        viewer,
        patient,
        "inference",
    ) is False


def test_annotator_without_assignment_is_denied():
    annotator = make_user("annotator")
    patient = make_patient()

    assert can_access_patient(
        FakeDB(assignment=None),
        annotator,
        patient,
        "read",
    ) is False


def test_viewer_without_assignment_is_denied():
    viewer = make_user("viewer")
    patient = make_patient()

    assert can_access_patient(
        FakeDB(assignment=None),
        viewer,
        patient,
        "read",
    ) is False


def test_inactive_user_is_rejected():
    inactive_admin = make_user(
        "admin",
        active=False,
    )

    with pytest.raises(HTTPException) as error:
        validate_user_role(inactive_admin)

    assert error.value.status_code == 403


def test_invalid_role_is_rejected():
    invalid_user = make_user("superuser")

    with pytest.raises(HTTPException) as error:
        validate_user_role(invalid_user)

    assert error.value.status_code == 403


@pytest.mark.parametrize(
    "action",
    [
        "read",
        "manage",
        "inference",
        "annotate",
        "evaluate",
    ],
)
def test_examiner_can_access_own_workspace(action):
    examiner = make_user("examiner")
    patient = make_patient(examiner.id)

    assert can_access_patient(
        FakeDB(),
        examiner,
        patient,
        action,
    ) is True


def test_examiner_cannot_access_another_users_workspace():
    examiner = make_user("examiner")
    patient = make_patient(uuid4())

    assert can_access_patient(
        FakeDB(),
        examiner,
        patient,
        "read",
    ) is False
