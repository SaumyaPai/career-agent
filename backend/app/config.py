"""App settings, read from environment variables (see backend/.env.example)."""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    # Exact origins allowed to call the API, comma-separated in the env var.
    allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # Optional regex for Vercel preview URLs, e.g. https://career-agent-.*\.vercel\.app
    allowed_origin_regex: str | None = None

    # Postgres connection (Supabase: use the Session pooler string, it works over IPv4).
    database_url: str | None = None
    # Supabase project URL, used to check login tokens, e.g. https://abcd.supabase.co
    supabase_url: str | None = None
    # Only for projects still on the legacy shared JWT secret; new projects use signing keys.
    supabase_jwt_secret: str | None = None

    # AI providers (free tiers). Either can be empty; the app falls back to rules.
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    # Job sources (Phase 3). Adzuna: free key from developer.adzuna.com.
    adzuna_app_id: str | None = None
    adzuna_app_key: str | None = None
    # JSearch on RapidAPI (optional, free plan ~200 calls a month).
    jsearch_api_key: str | None = None

    # Daily agent (Phase 4). The scheduled GitHub job sends this in X-Cron-Secret.
    cron_secret: str | None = None
    # Where notification and email links point.
    app_url: str = "https://career-agent-ochre.vercel.app"
    # Email digest through Brevo (optional, free 300 a day).
    brevo_api_key: str | None = None
    digest_from_email: str | None = None
    # Supabase secret key: creates accounts for invited friends (sign-up is otherwise closed).
    supabase_secret_key: str | None = None
    max_users: int = 20

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
