from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "SmartRetail AI"
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "postgresql+psycopg://smartretail_app:smartretail_app_dev@localhost:5432/smartretail"
    ALEMBIC_DATABASE_URL: str = "postgresql+psycopg://postgres:postgres_admin_dev@localhost:5432/smartretail"

    REDIS_URL: str = "redis://localhost:6379/0"

    STORAGE_BACKEND: str = "s3"
    LOCAL_STORAGE_PATH: str = "./local_storage"
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin_dev"
    S3_UPLOADS_BUCKET: str = "smartretail-uploads"
    S3_MODELS_BUCKET: str = "smartretail-models"
    S3_REGION: str = "us-east-1"

    MAX_UPLOAD_MB: int = 25
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
