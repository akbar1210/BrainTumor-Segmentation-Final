import json
import uuid
from urllib.error import HTTPError, URLError

import pytest

from app.api.routes import ai_inference as ai_routes


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self.payload = payload or {}
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


@pytest.fixture
def freestyle_settings(monkeypatch):
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_api_key",
        "test-api-key",
    )
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_vm_id",
        "test-vm-id",
    )
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_api_base_url",
        "https://api.freestyle.sh",
    )


def test_dispatch_rejects_missing_api_key(monkeypatch):
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_api_key",
        "",
    )
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_vm_id",
        "test-vm-id",
    )

    def unexpected_request(*args, **kwargs):
        pytest.fail("HTTP request must not be made.")

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        unexpected_request,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False


def test_dispatch_rejects_missing_vm_id(monkeypatch):
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_api_key",
        "test-api-key",
    )
    monkeypatch.setattr(
        ai_routes.settings,
        "freestyle_vm_id",
        "",
    )

    def unexpected_request(*args, **kwargs):
        pytest.fail("HTTP request must not be made.")

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        unexpected_request,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False


@pytest.mark.parametrize("state", ["running", "starting"])
def test_dispatch_accepts_active_vm(
    freestyle_settings,
    monkeypatch,
    state,
):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        return FakeResponse({"state": state})

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        fake_urlopen,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is True

    assert len(calls) == 1
    assert calls[0][0].method == "GET"
    assert calls[0][1] == 4
    assert calls[0][0].full_url == (
        "https://api.freestyle.sh/v5/vms/test-vm-id"
    )


@pytest.mark.parametrize("state", ["paused", "stopped"])
def test_dispatch_starts_inactive_vm(
    freestyle_settings,
    monkeypatch,
    state,
):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))

        if request.method == "GET":
            return FakeResponse({"state": state})

        return FakeResponse({}, status=200)

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        fake_urlopen,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is True

    assert len(calls) == 2

    get_request, get_timeout = calls[0]
    start_request, start_timeout = calls[1]

    assert get_request.method == "GET"
    assert get_timeout == 4

    assert start_request.method == "POST"
    assert start_request.full_url.endswith("/test-vm-id/start")
    assert start_timeout == 5
    assert start_request.data == b"{}"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"state": "pausing"},
        {"state": "unknown"},
    ],
)
def test_dispatch_rejects_unsupported_vm_state(
    freestyle_settings,
    monkeypatch,
    payload,
):
    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        lambda request, timeout: FakeResponse(payload),
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False


def test_dispatch_rejects_response_without_vm_state(
    freestyle_settings,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        lambda request, timeout: FakeResponse(None),
    )

    # Empty object is valid JSON but has no supported VM state.
    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False


def test_dispatch_handles_http_error(
    freestyle_settings,
    monkeypatch,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            503,
            "Service unavailable",
            None,
            None,
        )

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        fake_urlopen,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False


def test_dispatch_handles_network_error(
    freestyle_settings,
    monkeypatch,
):
    def fake_urlopen(request, timeout):
        raise URLError("Connection failed")

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        fake_urlopen,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False


def test_dispatch_handles_timeout(
    freestyle_settings,
    monkeypatch,
):
    def fake_urlopen(request, timeout):
        raise TimeoutError("Request timed out")

    monkeypatch.setattr(
        ai_routes,
        "urlopen",
        fake_urlopen,
    )

    assert ai_routes.dispatch_freestyle_vm(uuid.uuid4()) is False
