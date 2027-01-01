from pathlib import Path
from urllib.parse import urlsplit

from pydantic import (
    AliasChoices,
    Field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "BrainTumor Segmentation"
    app_version: str = "0.2.0"
    environment: str = "development"

    frontend_url: str = "http://127.0.0.1:5173"

    allowed_origins: str = (
        "http://127.0.0.1:5173,http://localhost:5173"
    )

    database_url: str = Field(min_length=1)

    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"

    access_token_expire_minutes: int = Field(
        default=30,
        ge=5,
        le=1440,
    )

    jwt_issuer: str = "brain-tumor-segmentation"
    jwt_audience: str = "brain-tumor-segmentation-client"

    # MRI storage configuration
    mri_storage_dir: str = "storage/mri"

    # local | blomp
    mri_storage_backend: str = "local"

    # Blomp S3-compatible storage
    blomp_endpoint_url: str = "https://storage.blomp.com"
    blomp_region: str = "us-east-1"
    blomp_bucket: str = ""

    blomp_access_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "BLOMP_S3_ACCESS_KEY_ID",
            "BLOMP_ACCESS_KEY",
        ),
    )

    blomp_secret_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "BLOMP_S3_SECRET_ACCESS_KEY",
            "BLOMP_SECRET_KEY",
        ),
    )

    blomp_object_prefix: str = "original"

    # Upload limits
    max_upload_size_mb: int = Field(
        default=20,
        ge=1,
        le=100,
    )

    max_image_pixels: int = Field(
        default=40_000_000,
        ge=1_000_000,
        le=100_000_000,
    )

    max_request_body_mb: int = Field(
        default=25,
        ge=1,
        le=150,
    )

    # Application security
    public_registration_enabled: bool = True
    security_headers_enabled: bool = True

    # local | vercel | render | railway | northflank
    client_ip_source: str = "local"

    # Only enable when the application is behind a platform proxy whose
    # forwarding headers are injected/overwritten by that platform.
    trusted_proxy_headers: bool = False


    # Admin bootstrap
    admin_bootstrap_enabled: bool = False
    admin_initial_email: str = ""
    admin_initial_full_name: str = ""
    admin_initial_password: str = ""

    # GitHub Codespaces lifecycle API (backend only)
    github_codespaces_token: str = ""
    github_codespace_name: str = ""
    github_api_version: str = "2026-03-10"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        value = value.strip().lower()

        if value not in {
            "development",
            "testing",
            "production",
        }:
            raise ValueError(
                "ENVIRONMENT tidak valid."
            )

        return value

    @field_validator("mri_storage_backend")
    @classmethod
    def validate_mri_storage_backend(cls, value: str) -> str:
        value = value.strip().lower()

        if value not in {"local", "blomp"}:
            raise ValueError(
                "MRI_STORAGE_BACKEND harus local atau blomp."
            )

        return value

    @field_validator("blomp_endpoint_url")
    @classmethod
    def validate_blomp_endpoint(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlsplit(value)

        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(
                "BLOMP_ENDPOINT_URL harus berupa "
                "HTTPS endpoint yang valid."
            )

        return value

    @field_validator("blomp_region")
    @classmethod
    def validate_blomp_region(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError(
                "BLOMP_REGION tidak boleh kosong."
            )

        return value

    @field_validator("blomp_bucket")
    @classmethod
    def validate_blomp_bucket(cls, value: str) -> str:
        return value.strip()

    @field_validator(
        "blomp_access_key",
        "blomp_secret_key",
    )
    @classmethod
    def normalize_blomp_credentials(cls, value: str) -> str:
        return value.strip()

    @field_validator("blomp_object_prefix")
    @classmethod
    def validate_blomp_prefix(cls, value: str) -> str:
        value = value.strip().strip("/")

        if not value:
            raise ValueError(
                "BLOMP_OBJECT_PREFIX tidak boleh kosong."
            )

        if (
            "\\" in value
            or any(
                part in {"", ".", ".."}
                for part in value.split("/")
            )
        ):
            raise ValueError(
                "BLOMP_OBJECT_PREFIX tidak valid."
            )

        return value

    @field_validator("client_ip_source")
    @classmethod
    def validate_client_ip_source(cls, value: str) -> str:
        value = value.strip().lower()

        if value not in {
            "local",
            "vercel",
            "render",
            "railway",
            "northflank",
        }:
            raise ValueError(
                "CLIENT_IP_SOURCE harus local, vercel, render, "
                "railway, atau northflank."
            )

        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        if value != "HS256":
            raise ValueError(
                "Hanya HS256 yang didukung konfigurasi ini."
            )

        return value

    @field_validator("jwt_issuer", "jwt_audience")
    @classmethod
    def validate_jwt_identifiers(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError(
                "JWT issuer dan audience tidak boleh kosong."
            )

        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        value = value.strip()
        parsed = urlsplit(value)

        # The project installs psycopg v3, not psycopg2. SQLAlchemy's
        # bare postgresql:// URL defaults to psycopg2, so normalize common
        # provider URLs to the installed psycopg v3 dialect.
        if parsed.scheme in {"postgresql", "postgres"}:
            value = "postgresql+psycopg://" + value.split("://", 1)[1]
            parsed = urlsplit(value)

        if parsed.scheme != "postgresql+psycopg":
            raise ValueError(
                "DATABASE_URL harus menggunakan PostgreSQL dengan "
                "driver psycopg v3 (postgresql+psycopg://)."
            )

        if not parsed.hostname or not parsed.path.strip("/"):
            raise ValueError(
                "DATABASE_URL harus memiliki host dan nama database."
            )

        return value

    @field_validator("frontend_url")
    @classmethod
    def validate_frontend_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlsplit(value)

        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(
                "FRONTEND_URL tidak valid."
            )

        return value

    @field_validator("allowed_origins")
    @classmethod
    def validate_allowed_origins(cls, value: str) -> str:
        origins = [
            item.strip().rstrip("/")
            for item in value.split(",")
            if item.strip()
        ]

        for origin in origins:
            parsed = urlsplit(origin)

            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
                or "*" in origin
            ):
                raise ValueError(
                    "ALLOWED_ORIGINS berisi origin yang tidak valid."
                )

        return ",".join(origins)

    @field_validator("github_codespaces_token")
    @classmethod
    def normalize_github_codespaces_token(cls, value: str) -> str:
        return value.strip()

    @field_validator("github_codespace_name")
    @classmethod
    def validate_github_codespace_name(cls, value: str) -> str:
        value = value.strip()
        if value and (
            "/" in value
            or "\\" in value
            or any(char.isspace() for char in value)
        ):
            raise ValueError("GITHUB_CODESPACE_NAME tidak valid.")
        return value

    @field_validator("github_api_version")
    @classmethod
    def validate_github_api_version(cls, value: str) -> str:
        value = value.strip()
        if (
            len(value) != 10
            or value[4] != "-"
            or value[7] != "-"
        ):
            raise ValueError(
                "GITHUB_API_VERSION harus berformat YYYY-MM-DD."
            )
        return value

    @field_validator("admin_initial_email")
    @classmethod
    def normalize_admin_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("admin_initial_full_name")
    @classmethod
    def normalize_admin_name(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_security_configuration(self):
        if (
            self.max_upload_bytes
            > self.max_request_body_bytes
        ):
            raise ValueError(
                "MAX_REQUEST_BODY_MB harus >= MAX_UPLOAD_SIZE_MB."
            )

        if self.mri_storage_backend == "blomp":
            if not self.blomp_bucket:
                raise ValueError(
                    "BLOMP_BUCKET wajib diisi ketika storage "
                    "backend blomp."
                )

            if not self.blomp_access_key:
                raise ValueError(
                    "BLOMP_S3_ACCESS_KEY_ID wajib diisi."
                )

            if not self.blomp_secret_key:
                raise ValueError(
                    "BLOMP_S3_SECRET_ACCESS_KEY wajib diisi."
                )

        if self.admin_bootstrap_enabled:
            if not self.admin_initial_email:
                raise ValueError(
                    "ADMIN_INITIAL_EMAIL wajib diisi."
                )

            if len(self.admin_initial_full_name) < 2:
                raise ValueError(
                    "ADMIN_INITIAL_FULL_NAME minimal 2 karakter."
                )

            if len(self.admin_initial_password) < 12:
                raise ValueError(
                    "ADMIN_INITIAL_PASSWORD minimal 12 karakter."
                )

        if (
            self.client_ip_source == "vercel"
            and not self.trusted_proxy_headers
        ):
            raise ValueError(
                "CLIENT_IP_SOURCE=vercel memerlukan "
                "TRUSTED_PROXY_HEADERS=true."
            )

        if self.environment == "production":
            secret = self.jwt_secret_key

            if (
                len(secret) < 64
                or len(set(secret)) < 12
                or secret.lower() in {
                    "change-this-secret",
                    "your-secret-key",
                    "secret",
                }
            ):
                raise ValueError(
                    "JWT_SECRET_KEY production harus berupa "
                    "secret acak yang kuat, minimal 64 karakter."
                )

            if not self.security_headers_enabled:
                raise ValueError(
                    "Security headers wajib aktif di production."
                )

            if self.public_registration_enabled:
                raise ValueError(
                    "Public registration harus dinonaktifkan "
                    "di production."
                )

            if self.admin_bootstrap_enabled:
                raise ValueError(
                    "Admin bootstrap harus dinonaktifkan "
                    "setelah deployment production."
                )

            if not self.cors_origins:
                raise ValueError(
                    "Minimal satu CORS origin harus dikonfigurasi."
                )

            for origin in self.cors_origins:
                if not origin.startswith("https://"):
                    raise ValueError(
                        "CORS production hanya boleh menggunakan "
                        "HTTPS."
                    )

        return self

    @property
    def storage_path(self) -> Path:
        path = Path(self.mri_storage_dir)

        if not path.is_absolute():
            path = BACKEND_DIR / path

        return path.resolve()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_request_body_bytes(self) -> int:
        return self.max_request_body_mb * 1024 * 1024

    @property
    def max_image_pixels_value(self) -> int:
        return self.max_image_pixels

    @property
    def cors_origins(self) -> list[str]:
        values = {
            item.strip().rstrip("/")
            for item in self.allowed_origins.split(",")
            if item.strip()
        }

        values.add(
            self.frontend_url.strip().rstrip("/")
        )

        return sorted(values)


settings = Settings()
