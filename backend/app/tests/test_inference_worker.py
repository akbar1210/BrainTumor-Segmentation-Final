
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.workers import inference_worker as worker


class FakeSession:
    def __init__(self, scalar_result=None, execute_rowcount=1):
        self.scalar_result = scalar_result
        self.execute_rowcount = execute_rowcount
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.execute_calls = 0

    def execute(self, statement):
        self.execute_calls += 1
        return SimpleNamespace(rowcount=self.execute_rowcount)

    def scalar(self, statement):
        return self.scalar_result

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def test_validate_provider_accepts_codespaces():
    assert worker.validate_provider("codespaces") == "codespaces"


@pytest.mark.parametrize("provider", ["modal", "kaggle", "", "unknown"])
def test_validate_provider_rejects_unsupported_provider(provider):
    with pytest.raises(ValueError):
        worker.validate_provider(provider)


def test_claim_next_job_returns_none_when_queue_empty(monkeypatch):
    db = FakeSession(scalar_result=None)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    result = worker.claim_next_job()

    assert result is None
    assert db.commits == 1
    assert db.closed


def test_claim_next_job_assigns_worker_and_lease(monkeypatch):
    job = SimpleNamespace(
        id=uuid4(),
        status="queued",
        worker_id=None,
        lease_expires_at=None,
        attempt_count=0,
        progress=0,
        stage=None,
        started_at=None,
        completed_at=None,
        error_message=None,
    )
    db = FakeSession(scalar_result=job)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    result = worker.claim_next_job()

    assert result == job.id
    assert job.status == "running"
    assert job.worker_id == worker.WORKER_ID
    assert job.lease_expires_at is not None
    assert job.attempt_count == 1
    assert job.progress == 1
    assert job.stage == "Preparing inference (codespaces)"
    assert job.completed_at is None
    assert job.error_message is None
    assert db.commits == 1
    assert db.closed


def test_claim_next_job_rolls_back_when_database_fails(monkeypatch):
    db = FakeSession()
    db.execute = lambda statement: (_ for _ in ()).throw(
        RuntimeError("database failure")
    )
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    with pytest.raises(RuntimeError, match="database failure"):
        worker.claim_next_job()

    assert db.rollbacks == 1
    assert db.closed


def test_renew_job_lease_succeeds_when_one_row_updated(monkeypatch):
    db = FakeSession(execute_rowcount=1)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    assert worker.renew_job_lease(uuid4()) is True
    assert db.commits == 1
    assert db.closed


def test_renew_job_lease_returns_false_when_no_row_updated(monkeypatch):
    db = FakeSession(execute_rowcount=0)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    assert worker.renew_job_lease(uuid4()) is False
    assert db.commits == 1
    assert db.closed


def test_renew_job_lease_rolls_back_on_database_error(monkeypatch):
    db = FakeSession()
    db.execute = lambda statement: (_ for _ in ()).throw(
        RuntimeError("renewal failure")
    )
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    with pytest.raises(RuntimeError, match="renewal failure"):
        worker.renew_job_lease(uuid4())

    assert db.rollbacks == 1
    assert db.closed


def test_update_job_returns_false_when_job_is_not_owned(monkeypatch):
    db = FakeSession(scalar_result=None)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    result = worker.update_job(
        uuid4(),
        progress=50,
        stage="Testing",
    )

    assert result is False
    assert db.rollbacks == 1
    assert db.closed


def test_update_job_updates_owned_job(monkeypatch):
    job = SimpleNamespace(
        progress=1,
        stage="Preparing",
        error_message=None,
        result_ids=[],
        lease_expires_at=None,
    )
    db = FakeSession(scalar_result=job)
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    result = worker.update_job(
        uuid4(),
        progress=50,
        stage="Running model",
        result_ids=["result-1", "result-1", "result-2"],
    )

    assert result is True
    assert job.progress == 50
    assert job.stage == "Running model"
    assert job.result_ids == ["result-1", "result-2"]
    assert job.lease_expires_at is not None
    assert db.commits == 1
    assert db.closed


def test_update_job_rejects_worker_requeue():
    with pytest.raises(ValueError, match="cannot move a job back"):
        worker.update_job(
            uuid4(),
            status_value="queued",
        )


def test_update_job_rejects_terminal_status_without_completed_flag():
    with pytest.raises(ValueError, match="requires completed=True"):
        worker.update_job(
            uuid4(),
            status_value="failed",
        )


def test_require_job_lease_rejects_lost_lease_event(monkeypatch):
    worker.LOST_LEASE_EVENT.set()

    try:
        with pytest.raises(worker.LostJobLeaseError):
            worker.require_job_lease(uuid4())
    finally:
        worker.LOST_LEASE_EVENT.clear()


def test_process_job_rejects_provider_mismatch(monkeypatch):
    job_id = uuid4()
    job = SimpleNamespace(
        id=job_id,
        provider="modal",
        status="running",
        worker_id=worker.WORKER_ID,
    )
    db = FakeSession()
    db.get = lambda model, identity: job

    monkeypatch.setattr(worker, "SessionLocal", lambda: db)

    def unexpected_lease_check(identity):
        raise AssertionError("Lease check must not run")

    monkeypatch.setattr(
        worker,
        "require_job_lease",
        unexpected_lease_check,
    )

    worker.process_job(job_id, provider="codespaces")

    assert db.closed


def test_heartbeat_marks_lost_lease(monkeypatch):
    job_id = uuid4()
    worker.LOST_LEASE_EVENT.clear()

    monkeypatch.setattr(
        worker,
        "get_active_job",
        lambda: str(job_id),
    )
    monkeypatch.setattr(
        worker,
        "renew_job_lease",
        lambda identity: False,
    )
    monkeypatch.setattr(
        worker,
        "get_job_state",
        lambda identity: ("running", uuid4()),
    )
    monkeypatch.setattr(worker, "write_status", lambda **kwargs: None)

    class StopAfterOneCycle:
        def __init__(self):
            self.calls = 0

        def wait(self, timeout):
            self.calls += 1
            return self.calls > 1

    try:
        worker._heartbeat_loop(StopAfterOneCycle())
        assert worker.LOST_LEASE_EVENT.is_set()
    finally:
        worker.LOST_LEASE_EVENT.clear()


def test_heartbeat_does_not_mark_terminal_job_as_lost(monkeypatch):
    job_id = uuid4()
    worker.LOST_LEASE_EVENT.clear()

    monkeypatch.setattr(
        worker,
        "get_active_job",
        lambda: str(job_id),
    )
    monkeypatch.setattr(
        worker,
        "renew_job_lease",
        lambda identity: False,
    )
    monkeypatch.setattr(
        worker,
        "get_job_state",
        lambda identity: ("completed", None),
    )
    monkeypatch.setattr(worker, "write_status", lambda **kwargs: None)

    class StopAfterOneCycle:
        def __init__(self):
            self.calls = 0

        def wait(self, timeout):
            self.calls += 1
            return self.calls > 1

    worker._heartbeat_loop(StopAfterOneCycle())

    assert not worker.LOST_LEASE_EVENT.is_set()

def test_heartbeat_status_failure_does_not_mark_lease_as_lost(
    monkeypatch,
):
    job_id = uuid4()
    worker.LOST_LEASE_EVENT.clear()

    monkeypatch.setattr(
        worker,
        "get_active_job",
        lambda: str(job_id),
    )

    monkeypatch.setattr(
        worker,
        "renew_job_lease",
        lambda identity: True,
    )

    def fail_write_status(**kwargs):
        raise RuntimeError("worker status database failure")

    monkeypatch.setattr(
        worker,
        "write_status",
        fail_write_status,
    )

    class StopAfterOneCycle:
        def __init__(self):
            self.calls = 0

        def wait(self, timeout):
            self.calls += 1
            return self.calls > 1

    try:
        worker._heartbeat_loop(StopAfterOneCycle())
        assert not worker.LOST_LEASE_EVENT.is_set()
    finally:
        worker.LOST_LEASE_EVENT.clear()


def test_heartbeat_renewal_exception_marks_lease_as_lost(
    monkeypatch,
):
    job_id = uuid4()
    worker.LOST_LEASE_EVENT.clear()

    monkeypatch.setattr(
        worker,
        "get_active_job",
        lambda: str(job_id),
    )

    def fail_renewal(identity):
        raise RuntimeError("lease renewal database failure")

    monkeypatch.setattr(
        worker,
        "renew_job_lease",
        fail_renewal,
    )

    monkeypatch.setattr(
        worker,
        "write_status",
        lambda **kwargs: None,
    )

    class StopAfterOneCycle:
        def __init__(self):
            self.calls = 0

        def wait(self, timeout):
            self.calls += 1
            return self.calls > 1

    try:
        worker._heartbeat_loop(StopAfterOneCycle())
        assert worker.LOST_LEASE_EVENT.is_set()
    finally:
        worker.LOST_LEASE_EVENT.clear()
