
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides):
    values = {
        "_env_file": None,
        "environment": "development",
        "database_url": (
            "postgresql://test:test@localhost:5432/brain_tumor"
        ),
        "jwt_secret_key": (
            "development-test-secret-key-"
            "12345678901234567890"
        ),
    }
    values.update(overrides)

    return Settings(**values)


def valid_production_settings(**overrides):
    values = {
        "environment": "production",
        "frontend_url": "https://brain-tumor.example.com",
        "allowed_origins": (
            "https://brain-tumor.example.com"
        ),
        "jwt_secret_key": (
            "Production-Secret-"
            "A7x9Q2m5K8v1N4p6R3t0W9y2B5c8D1f4"
            "H7j0L3n6P9q2S5u8"
        ),
        "public_registration_enabled": False,
        "admin_bootstrap_enabled": False,
        "security_headers_enabled": True,
    }
    values.update(overrides)

    return make_settings(**values)


def test_development_configuration_is_valid():
    settings = make_settings()

    assert settings.environment == "development"
    assert settings.database_url.startswith(
        "postgresql+psycopg://"
    )
    assert settings.jwt_algorithm == "HS256"
    assert settings.security_headers_enabled is True


def test_psycopg_v3_url_is_preserved():
    settings = make_settings(
        database_url=(
            "postgresql+psycopg://"
            "test:test@localhost:5432/brain_tumor"
        )
    )

    assert settings.database_url.startswith(
        "postgresql+psycopg://"
    )


def test_psycopg2_url_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(
            database_url=(
                "postgresql+psycopg2://"
                "test:test@localhost:5432/brain_tumor"
            )
        )


def test_invalid_environment_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(environment="staging")


def test_unsupported_jwt_algorithm_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(jwt_algorithm="HS512")


def test_production_rejects_weak_jwt_secret():
    with pytest.raises(ValidationError):
        valid_production_settings(
            jwt_secret_key="weak-secret-key-" * 4
        )


def test_production_rejects_public_registration():
    with pytest.raises(ValidationError):
        valid_production_settings(
            public_registration_enabled=True
        )


def test_production_rejects_admin_bootstrap():
    with pytest.raises(ValidationError):
        valid_production_settings(
            admin_bootstrap_enabled=True
        )


def test_production_requires_security_headers():
    with pytest.raises(ValidationError):
        valid_production_settings(
            security_headers_enabled=False
        )


def test_production_rejects_http_cors_origin():
    with pytest.raises(ValidationError):
        valid_production_settings(
            frontend_url="http://brain-tumor.example.com",
            allowed_origins="http://brain-tumor.example.com",
        )


def test_production_accepts_secure_configuration():
    settings = valid_production_settings()

    assert settings.environment == "production"
    assert settings.public_registration_enabled is False
    assert settings.admin_bootstrap_enabled is False
    assert settings.security_headers_enabled is True
    assert settings.cors_origins == [
        "https://brain-tumor.example.com"
    ]


def test_upload_limit_must_not_exceed_request_body_limit():
    with pytest.raises(ValidationError):
        make_settings(
            max_upload_size_mb=30,
            max_request_body_mb=25,
        )


def test_vercel_ip_source_requires_trusted_proxy_headers():
    with pytest.raises(ValidationError):
        make_settings(
            client_ip_source="vercel",
            trusted_proxy_headers=False,
        )


def test_vercel_ip_source_accepts_trusted_proxy_headers():
    settings = make_settings(
        client_ip_source="vercel",
        trusted_proxy_headers=True,
    )

    assert settings.client_ip_source == "vercel"
    assert settings.trusted_proxy_headers is True


def test_freestyle_api_base_url_must_be_https_origin():
    with pytest.raises(ValidationError):
        make_settings(
            freestyle_api_base_url="http://api.freestyle.sh"
        )
