"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_JWT_SECRET = "change-me-in-production-use-at-least-32-bytes-random-secret"


class Settings(BaseSettings):
    """Environment-based application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="FraudShield")
    app_version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")
    api_v1_prefix: str = Field(default="/api/v1")

    # Security / JWT
    jwt_secret_key: str = Field(default=_DEFAULT_JWT_SECRET)
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=60, ge=5, le=1440)

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Reject placeholder or weak JWT secrets in production."""
        if self.environment.lower() == "production":
            if self.jwt_secret_key == _DEFAULT_JWT_SECRET or len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be changed from the default and be at least 32 characters in production"
                )
            if "fraudshield_dev_password" in self.database_url:
                raise ValueError(
                    "Default development database password must not be used in production"
                )
        return self

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://fraudshield:fraudshield_dev_password@localhost:5432/fraudshield"
    )
    test_database_url: str = Field(
        default="postgresql+psycopg://fraudshield:fraudshield_dev_password@localhost:5432/fraudshield_test"
    )

    # Pagination limits
    default_page_size: int = Field(default=20, ge=1, le=100)
    max_page_size: int = Field(default=100, ge=1, le=500)

    # CORS
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Development-only seed credentials
    seed_admin_username: str = Field(default="admin")
    seed_admin_email: str = Field(default="admin@fraudshield.example.com")
    seed_admin_password: str = Field(default="AdminDemo!2026")
    seed_analyst1_username: str = Field(default="analyst1")
    seed_analyst1_email: str = Field(default="analyst1@fraudshield.example.com")
    seed_analyst1_password: str = Field(default="AnalystDemo!2026")
    seed_analyst2_username: str = Field(default="analyst2")
    seed_analyst2_email: str = Field(default="analyst2@fraudshield.example.com")
    seed_analyst2_password: str = Field(default="AnalystDemo!2026")


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
