from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.middleware import security


def make_request(
    headers=None,
    client_host="10.0.0.10",
):
    raw_headers = []

    for key, value in (headers or {}).items():
        raw_headers.append(
            (
                key.lower().encode("latin-1"),
                value.encode("latin-1"),
            )
        )

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/auth/login",
        "raw_path": b"/api/auth/login",
        "query_string": b"",
        "headers": raw_headers,
        "server": ("testserver", 443),
        "client": (client_host, 12345),
    }

    return Request(scope)


@pytest.fixture
def configure_source(monkeypatch):
    def configure(source):
        monkeypatch.setattr(
            security,
            "settings",
            SimpleNamespace(
                client_ip_source=source,
                trusted_proxy_headers=True,
            ),
        )

    return configure


# =========================================================
# LOCAL
# =========================================================

def test_local_uses_direct_connection(configure_source):
    configure_source("local")

    request = make_request(
        headers={
            "x-forwarded-for": "203.0.113.99",
        },
        client_host="192.0.2.10",
    )

    assert (
        security.get_client_identifier(request)
        == "192.0.2.10"
    )


# =========================================================
# RENDER
# =========================================================

def test_render_uses_cf_connecting_ip(configure_source):
    configure_source("render")

    request = make_request(
        headers={
            "cf-connecting-ip": "203.0.113.10",
            "x-forwarded-for": "198.51.100.99",
        },
    )

    assert (
        security.get_client_identifier(request)
        == "203.0.113.10"
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "unknown",
        "example.com",
        "203.0.113.10, 198.51.100.20",
        "203.0.113.10:8080",
        "[2001:db8::1]:8080",
        "fe80::1%eth0",
    ],
)
def test_invalid_render_header_is_rejected(
    configure_source,
    value,
):
    configure_source("render")

    request = make_request(
        headers={
            "cf-connecting-ip": value,
        },
    )

    assert security.get_client_identifier(request) is None


# =========================================================
# RAILWAY
# =========================================================

def test_railway_uses_x_real_ip(configure_source):
    configure_source("railway")

    request = make_request(
        headers={
            "x-real-ip": "198.51.100.20",
            "x-forwarded-for": "203.0.113.99",
        },
    )

    assert (
        security.get_client_identifier(request)
        == "198.51.100.20"
    )


def test_missing_railway_header_is_rejected(configure_source):
    configure_source("railway")

    request = make_request(
        headers={
            "x-forwarded-for": "203.0.113.10",
        },
    )

    assert security.get_client_identifier(request) is None


def test_ipv6_is_normalized(configure_source):
    configure_source("railway")

    request = make_request(
        headers={
            "x-real-ip": "2001:0db8:0000:0000:0000:0000:0000:0001",
        },
    )

    assert (
        security.get_client_identifier(request)
        == "2001:db8::1"
    )


# =========================================================
# NORTHFLANK
# =========================================================

def test_northflank_uses_envoy_external_address(
    configure_source,
):
    configure_source("northflank")

    request = make_request(
        headers={
            "x-envoy-external-address": "203.0.113.25",
            "x-forwarded-for": "198.51.100.99",
        },
    )

    assert (
        security.get_client_identifier(request)
        == "203.0.113.25"
    )


def test_northflank_does_not_fallback_to_x_forwarded_for(
    configure_source,
):
    configure_source("northflank")

    request = make_request(
        headers={
            "x-forwarded-for": "203.0.113.25",
        },
    )

    assert security.get_client_identifier(request) is None


@pytest.mark.parametrize(
    "value",
    [
        "",
        "unknown",
        "example.com",
        "203.0.113.10, 198.51.100.20",
        "203.0.113.10:8080",
        "[2001:db8::1]:8080",
        "fe80::1%eth0",
    ],
)
def test_invalid_northflank_header_is_rejected(
    configure_source,
    value,
):
    configure_source("northflank")

    request = make_request(
        headers={
            "x-envoy-external-address": value,
            "x-forwarded-for": "203.0.113.99",
        },
    )

    assert security.get_client_identifier(request) is None


def test_missing_northflank_header_is_rejected(
    configure_source,
):
    configure_source("northflank")

    request = make_request()

    assert security.get_client_identifier(request) is None


def test_northflank_ipv6_is_normalized(configure_source):
    configure_source("northflank")

    request = make_request(
        headers={
            "x-envoy-external-address": (
                "2001:0db8:0000:0000:0000:0000:0000:0001"
            ),
        },
    )

    assert (
        security.get_client_identifier(request)
        == "2001:db8::1"
    )


# =========================================================
# INVALID CONFIGURATION
# =========================================================

def test_invalid_source_fails_closed(configure_source):
    configure_source("unknown-provider")

    request = make_request()

    assert security.get_client_identifier(request) is None


# =========================================================
# VERCEL
# =========================================================

def test_vercel_uses_vercel_forwarded_for(configure_source):
    configure_source("vercel")
    request = make_request(
        headers={
            "x-vercel-id": "sfo1::example-123",
            "x-vercel-forwarded-for": "203.0.113.44",
            "x-forwarded-for": "198.51.100.99",
        },
    )
    assert security.get_client_identifier(request) == "203.0.113.44"


def test_vercel_requires_platform_marker(configure_source):
    configure_source("vercel")
    request = make_request(
        headers={"x-vercel-forwarded-for": "203.0.113.44"},
    )
    assert security.get_client_identifier(request) is None


def test_vercel_rejects_forwarded_ip_chain(configure_source):
    configure_source("vercel")
    request = make_request(
        headers={
            "x-vercel-id": "sfo1::example-123",
            "x-vercel-forwarded-for": "203.0.113.44, 198.51.100.10",
        },
    )
    assert security.get_client_identifier(request) is None
