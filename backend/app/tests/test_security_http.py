
from types import SimpleNamespace

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.middleware.security as security_module

from app.middleware.security import (
    rate_limiter,
    security_middleware,
)


@pytest.fixture
def security_client(monkeypatch):
    test_settings = SimpleNamespace(
        security_headers_enabled=True,
        environment="testing",
        max_request_body_bytes=10,
        trusted_proxy_headers=False,
        client_ip_source="local",
    )

    monkeypatch.setattr(
        security_module,
        "settings",
        test_settings,
    )

    app = FastAPI()
    app.middleware("http")(security_middleware)

    with rate_limiter._lock:
        rate_limiter._events.clear()

    @app.get("/health")
    def health():
        return {"status": "healthy"}

    @app.post("/health")
    def health_post():
        return {"status": "healthy"}

    @app.post("/api/auth/login")
    def login():
        return {"status": "login endpoint reached"}

    @app.post("/api/auth/register")
    def register():
        return {"status": "register endpoint reached"}

    @app.post("/api/mri/upload")
    def upload():
        return {"status": "upload endpoint reached"}

    try:
        with TestClient(
            app,
            client=("127.0.0.1", 50000),
        ) as client:
            yield client

    finally:
        with rate_limiter._lock:
            rate_limiter._events.clear()


def assert_security_headers(response):
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"

    assert (
        response.headers["Permissions-Policy"]
        == "camera=(), microphone=(), geolocation=()"
    )

    assert (
        response.headers["Cross-Origin-Resource-Policy"]
        == "same-site"
    )


@pytest.mark.api
def test_security_headers_are_present_on_normal_response(
    security_client,
):
    response = security_client.get("/health")

    assert response.status_code == 200
    assert_security_headers(response)


@pytest.mark.api
def test_login_rate_limit_blocks_ninth_request(
    security_client,
):
    for _ in range(8):
        response = security_client.post("/api/auth/login")
        assert response.status_code == 200

    response = security_client.post("/api/auth/login")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert_security_headers(response)


@pytest.mark.api
def test_register_rate_limit_blocks_sixth_request(
    security_client,
):
    for _ in range(5):
        response = security_client.post("/api/auth/register")
        assert response.status_code == 200

    response = security_client.post("/api/auth/register")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert_security_headers(response)


@pytest.mark.api
def test_mri_upload_rate_limit_blocks_eleventh_request(
    security_client,
):
    for _ in range(10):
        response = security_client.post("/api/mri/upload")
        assert response.status_code == 200

    response = security_client.post("/api/mri/upload")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert_security_headers(response)


@pytest.mark.api
def test_oversized_request_body_is_rejected(
    security_client,
):
    response = security_client.post(
        "/health",
        content=b"x" * 11,
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Request body is too large."
    assert_security_headers(response)


@pytest.mark.api
def test_invalid_content_length_is_rejected(
    security_client,
):
    response = security_client.post(
        "/health",
        headers={"Content-Length": "invalid"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Content-Length header."
    assert_security_headers(response)


@pytest.mark.api
def test_rate_limit_is_separated_by_endpoint(
    security_client,
):
    for _ in range(8):
        response = security_client.post("/api/auth/login")
        assert response.status_code == 200

    blocked = security_client.post("/api/auth/login")
    independent = security_client.post("/api/auth/register")

    assert blocked.status_code == 429
    assert independent.status_code == 200
