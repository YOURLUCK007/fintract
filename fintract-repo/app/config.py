"""Application configuration loaded from environment variables."""
from functools import lru_cache
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "FinTract API"
    environment: str = "development"

    # Default to a local SQLite file so the app runs with zero infrastructure.
    # In docker-compose this is overridden with a PostgreSQL URL.
    database_url: str = "sqlite:///./fintract.db"

    # JWT / auth
    secret_key: str = "change-me-in-production-please-use-a-long-random-string"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24h

    # Redis (optional cache / rate-limit backend)
    redis_url: str = ""

    # Rate limiting (requests per window per client)
    rate_limit_requests: int = 240
    rate_limit_window_seconds: int = 60

    # CORS
    cors_origins: str = "*"

    # Base monthly income used for demo seeding (INR)
    default_currency: str = "INR"

    # Transactional email uses Brevo's HTTPS API and a verified sender.
    brevo_api_key: str = ""
    # Accept the original truncated spelling on Render. Prefer the full name.
    brevo_from_email: str = Field(
        default="", validation_alias=AliasChoices("brevo_from_email", "brevo_from_emai")
    )

    # Public base URL for verification links (no trailing slash).
    # In production set this to your real domain: https://fintract.app
    app_base_url: str = "http://localhost:8000"

    # ── Firebase / Google sign-in ────────────────────────────────────────────
    google_api_key: str = ""            # GOOGLE_API_KEY env var (from Firebase console)
    firebase_project_id: str = "ntract1"
    firebase_auth_domain: str = "ntract1.firebaseapp.com"
    firebase_storage_bucket: str = "ntract1.firebasestorage.app"
    firebase_messaging_sender_id: str = "657981247827"
    firebase_app_id: str = "1:657981247827:web:6e6bb1903ec9588e3551a6"

    # ── Stripe ───────────────────────────────────────────────────────────────
    # Get keys from https://dashboard.stripe.com/apikeys
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""
    stripe_webhook_secret: str = ""
    # Price ID for the FinTract Pro monthly plan (create in Stripe dashboard)
    stripe_pro_price_id: str = ""

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
