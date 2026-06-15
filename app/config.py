from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Supabase
    SUPABASE_URL: str
    SUPABASE_SERVICE_KEY: str          # server-side only — never expose to client
    SUPABASE_JWT_SECRET: str           # from Supabase dashboard > Settings > API

    # Anthropic
    ANTHROPIC_API_KEY: str
    ANTHROPIC_MODEL: str = "claude-sonnet-4-6"
    ANTHROPIC_MAX_TOKENS: int = 4096

    # Razorpay
    RAZORPAY_KEY_ID: str
    RAZORPAY_KEY_SECRET: str

    # Redis
    REDIS_URL: str = "redis://localhost:6379"

    # App
    ENVIRONMENT: str = "development"
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:8081"]
    DOCUMENT_DELETE_AFTER_HOURS: int = 24  # auto-delete uploaded docs

    # Pricing (in paise — 1 INR = 100 paise)
    PRICE_PRO_MONTHLY: int = 29900
    PRICE_PRO_ANNUAL: int = 199900
    PRICE_LIFETIME: int = 499900

    # Usage limits for free tier
    FREE_TIER_MONTHLY_INTERACTIONS: int = 10
    FREE_TIER_MONTHLY_DOCUMENTS: int = 2

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
