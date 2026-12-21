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

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
