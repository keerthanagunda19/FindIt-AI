"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings for The Lost & Found Detective backend."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "The Lost & Found Detective"
    API_V1_PREFIX: str = ""
    DEBUG: bool = True

    # Database (defaults to asyncpg Postgres; tests override with sqlite+aiosqlite)
    DATABASE_URL: str = (
        "postgresql+asyncpg://findit:findit_secret@localhost:5432/findit_db"
    )

    # Auth / JWT
    JWT_SECRET: str = "dev-secret-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # AI Providers (optional; deterministic local fallbacks active when empty)
    ANTHROPIC_API_KEY: str = ""
    CLAUDE_MODEL: str = "claude-3-5-sonnet-20241022"
    OPENAI_API_KEY: str = ""

    # Configurable Matching Engine Weights
    MATCH_WEIGHT_IMAGE: float = 0.25
    MATCH_WEIGHT_TEXT: float = 0.30
    MATCH_WEIGHT_ATTRIBUTE: float = 0.20
    MATCH_WEIGHT_TIME: float = 0.10
    MATCH_WEIGHT_LOCATION: float = 0.15
    MATCH_THRESHOLD_SCORE: float = 55.0
    MAX_CANDIDATES: int = 10
    MAX_TIME_WINDOW_HOURS: float = 24 * 30  # 30 days
    MAX_DISTANCE_KM: float = 25.0

    # Verification & Anti-Fraud
    MAX_VERIFICATION_ATTEMPTS: int = 3
    VERIFICATION_PASS_CONFIDENCE: float = 65.0
    CLAIM_RATE_LIMIT_PER_HOUR: int = 10

    # Storage & Privacy
    STORAGE_BACKEND: str = "local"
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 10
    ALLOWED_IMAGE_TYPES: List[str] = [
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
    ]
    RETENTION_DAYS: int = 90

    # Notifications
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "noreply@findit-ai.local"

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def matching_weights(self) -> dict[str, float]:
        raw = {
            "image": self.MATCH_WEIGHT_IMAGE,
            "text": self.MATCH_WEIGHT_TEXT,
            "attribute": self.MATCH_WEIGHT_ATTRIBUTE,
            "time": self.MATCH_WEIGHT_TIME,
            "location": self.MATCH_WEIGHT_LOCATION,
        }
        total = sum(raw.values()) or 1.0
        return {k: v / total for k, v in raw.items()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
