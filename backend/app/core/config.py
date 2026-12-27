"""Application settings and environment configuration."""

from pathlib import Path
from typing import List, Optional, Union
from pydantic import AliasChoices, AnyHttpUrl, Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_ENV_FILE_PATH = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[_ENV_FILE_PATH, ".env"],
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    # Application
    ENVIRONMENT: str = "development"
    APP_NAME: str = "Retail Sales BI Analytics API"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = False

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return v
        return v

    # Database Configuration (MySQL 8.4 via aiomysql)
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_DATABASE: str = "retail_sales_db"
    MYSQL_USER: str = "fastapi_app"
    MYSQL_PASSWORD: str = Field(
        default="change_this_to_secure_fastapi_app_password",
        validation_alias=AliasChoices("MYSQL_PASSWORD", "FASTAPI_DB_PASSWORD"),
        repr=False,
    )

    @field_validator("MYSQL_DATABASE")
    @classmethod
    def validate_database_name(cls, v: str) -> str:
        if "surajdb" in v.lower():
            raise ValueError("CRITICAL SECURITY VIOLATION: Database 'surajdb' is strictly forbidden.")
        return v

    # Pool Settings
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_TIMEOUT: int = 30
    DB_ECHO: bool = False

    # Security & JWT
    JWT_SECRET_KEY: str = Field(
        default="insecure_dev_jwt_secret_key_change_in_production_32bytes",
        repr=False,
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Application Internal Shared Secret for sp_set_app_tenant_context
    APP_INTERNAL_SECRET: str = Field(
        default="insecure_dev_app_internal_secret_change_in_production",
        repr=False,
    )

    # File Upload Limits & Local Artifact Storage (outside Git)
    MAX_UPLOAD_SIZE_BYTES: int = 52_428_800  # 50 MB
    ALLOWED_FILE_EXTENSIONS: List[str] = [".csv", ".xlsx"]
    STORAGE_ROOT: Path = _PROJECT_ROOT / "storage"

    # Platform Owner Allowlist & MFA for Private Admin Console (empty = any ADMIN on TENANT_DEFAULT)
    ROOT_ADMIN_EMAIL: str = "surajkrishnagowda1107@gmail.com"
    PLATFORM_OWNER_EMAILS: List[str] = []
    ADMIN_MFA_SECRET: Optional[str] = Field(default=None, repr=False)
    ADMIN_MFA_REQUIRED: bool = False

    @field_validator("PLATFORM_OWNER_EMAILS", mode="before")
    @classmethod
    def assemble_owner_emails(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip().lower() for i in v.split(",") if i.strip()]
        if isinstance(v, list):
            return [str(i).strip().lower() for i in v if str(i).strip()]
        return []

    # Optional External AI Provider Configuration (Deterministic Analytical Fallback when unset)
    AI_PROVIDER: str = "deterministic"
    GEMINI_API_KEY: Optional[str] = Field(default=None, repr=False)
    GEMINI_MODEL: str = "gemini-2.0-flash"
    OPENAI_API_KEY: Optional[str] = Field(default=None, repr=False)
    OPENAI_MODEL: str = "gpt-4o-mini"
    AI_TIMEOUT_SECONDS: int = 15
    AI_MAX_RETRIES: int = 1

    # Production Readiness, Logging, Rate Limiting & Caching (Milestone 15)
    LOG_LEVEL: str = "INFO"
    ENABLE_DOCS: bool = True
    ANALYTICS_CACHE_TTL_SECONDS: int = 900
    AUTH_RATE_LIMIT_MAX_ATTEMPTS: int = 10
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 300

    def validate_production_secrets(self) -> List[str]:
        """Validates security-sensitive configuration and blocks insecure defaults in production."""
        issues: List[str] = []
        if "insecure_dev" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
            issues.append("JWT_SECRET_KEY must be replaced with a cryptographically random >=32-byte secret.")
        if "insecure_dev" in self.APP_INTERNAL_SECRET or len(self.APP_INTERNAL_SECRET) < 16:
            issues.append("APP_INTERNAL_SECRET must be replaced with a strong internal secret.")
        if "change_this" in self.MYSQL_PASSWORD:
            issues.append("MYSQL_PASSWORD is still using a placeholder default.")
        if self.ENVIRONMENT.strip().lower() == "production" and issues:
            raise RuntimeError("Production configuration blocked due to insecure secrets: " + " | ".join(issues))
        return issues

    @computed_field
    @property
    def UPLOAD_ARCHIVE_DIR(self) -> Path:
        return self.STORAGE_ROOT / "uploads"

    @computed_field
    @property
    def REPORT_ARCHIVE_DIR(self) -> Path:
        return self.STORAGE_ROOT / "reports"

    @computed_field
    @property
    def MODEL_ARTIFACT_DIR(self) -> Path:
        return self.STORAGE_ROOT / "models"

    @computed_field
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        return (
            f"mysql+aiomysql://{self.MYSQL_USER}:{self.MYSQL_PASSWORD}"
            f"@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}?charset=utf8mb4"
        )


settings = Settings()
