from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "LevelUP"
    ENV: str = "development"
    DATABASE_URL: str = "sqlite:///./levelup.db"
    BYPASS_AUTH: bool = False
    DEV_BYPASS_UID: str = "dev-bypass-user"

    # External Providers & Feature Flags
    BILLING_ENABLED: bool = False
    PAYMENT_GATEWAY: str = "mock"
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    # Cloud / Blob Storage (S3 in AWS, local disk in dev)
    VAULT_STORAGE_BACKEND: str = "local"
    VAULT_LOCAL_DIR: str = "./.vault_blobs"
    S3_BUCKET: str = ""
    AWS_REGION: str = "us-east-1"

    ALLOWED_ORIGINS_RAW: str = (
        "http://localhost:5173,http://localhost:3000,"
        "http://127.0.0.1:3000,http://127.0.0.1:5173,"
        "https://level-up-new.vercel.app"
    )

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS_RAW.split(",") if o.strip()]

    @property
    def is_auth_bypassed(self) -> bool:
        return self.ENV == "development" and self.BYPASS_AUTH


settings = Settings()
