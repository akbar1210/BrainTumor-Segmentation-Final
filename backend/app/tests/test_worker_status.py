import os

from app.services.ai import worker_status


def test_worker_status_writes_and_reads_current_process(tmp_path, monkeypatch):
    status_file = tmp_path / "inference_worker_status.json"
    monkeypatch.setattr(worker_status, "STATUS_PATH", status_file)

    worker_status.write_worker_status(
        state="idle",
        models={"attention_unet": False, "yolo11_seg": False},
    )

    status = worker_status.read_worker_status()

    assert status["online"] is True
    assert status["state"] == "idle"
    assert status["pid"] == os.getpid()
    assert status["models"]["attention_unet"] is False
