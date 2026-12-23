from unittest.mock import MagicMock
from uuid import uuid4

from app.services.audit_log_service import record_activity


def test_record_activity_adds_event_without_committing():
    db = MagicMock()
    actor_id = uuid4()

    event = record_activity(
        db,
        actor_id=actor_id,
        action="mri.uploaded",
        entity_type="mri_image",
        entity_id=uuid4(),
        description="Pengguna mengunggah file MRI.",
        details={"file_size": 1024},
    )

    db.add.assert_called_once_with(event)
    db.commit.assert_not_called()
    assert event.actor_id == actor_id
    assert event.action == "mri.uploaded"
    assert event.entity_type == "mri_image"
    assert event.details == {"file_size": 1024}
