
import os
from uuid import uuid4

from app.services.ai import worker_status


class FakeScalars:
    def __init__(self, records):
        self.records = records

    def all(self):
        return list(self.records)


class FakeDatabase:
    def __init__(self, records):
        self.records = records

    def get(self, model, worker_id):
        return self.records.get(worker_id)

    def add(self, worker):
        self.records[worker.id] = worker

    def scalars(self, statement):
        workers = sorted(
            self.records.values(),
            key=lambda worker: worker.last_heartbeat_at,
            reverse=True,
        )
        return FakeScalars(workers)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_worker_status_writes_and_reads_current_process(monkeypatch):
    records = {}
    fake_db = FakeDatabase(records)

    monkeypatch.setattr(
        worker_status,
        "SessionLocal",
        lambda: fake_db,
    )

    worker_id = uuid4()

    worker_status.write_worker_status(
        state="idle",
        models={
            "attention_unet": False,
            "yolo11_seg": False,
        },
        worker_id=worker_id,
    )

    status = worker_status.read_worker_status()

    assert status["online"] is True
    assert status["state"] == "idle"
    assert status["pid"] == os.getpid()
    assert status["worker_count"] == 1
    assert status["models"]["attention_unet"] is False
    assert status["models"]["yolo11_seg"] is False
