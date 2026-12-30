"""FastAPI entry point. Run locally with: uvicorn app.main:app --reload"""

import logging
from collections.abc import Callable

import httpx2 as httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.ai.llm import LLMRouter, build_router
from app.api.agent import router as agent_router
from app.api.jobs import router as jobs_router
from app.api.routes import router
from app.api.studio import router as studio_router
from app.auth import TokenVerifier
from app.config import Settings, get_settings
from app.diagnostics import check_database

log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    verifier: TokenVerifier | None = None,
    llm: LLMRouter | None = None,
    http_client: Callable[[], httpx.Client] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Career agent API", version=__version__)
    app.state.settings = settings
    app.state.verifier = verifier or TokenVerifier.from_settings(settings)
    app.state.llm = llm or build_router(settings)
    # Job sources are called with a fresh client per refresh; tests pass a fake one.
    app.state.http_client = http_client or (
        lambda: httpx.Client(timeout=30, headers={"User-Agent": "career-agent/1.0"})
    )

    # Added before CORS so CORS wraps it: an unexpected error still reaches the browser
    # as a readable 500 with CORS headers, instead of looking like "can't reach the server".
    @app.middleware("http")
    async def unexpected_errors(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception:
            log.exception("unhandled error on %s %s", request.method, request.url.path)
            return JSONResponse(
                {"detail": "The server had a problem. Please try again in a minute."},
                status_code=500,
            )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_origin_regex=settings.allowed_origin_regex,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition"],
        allow_credentials=True,
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness check used by the frontend status card and the wake-up ping."""
        return {"status": "ok", "version": __version__, "env": settings.app_env}

    @app.get("/health/setup")
    def health_setup() -> dict[str, object]:
        """Checks the setup values on Render, in plain language. Shows no secrets."""
        groq = bool(settings.groq_api_key)
        return {
            "database": check_database(settings.database_url),
            "login": {"status": "ok"}
            if app.state.verifier is not None
            else {"status": "missing", "hint": "Add SUPABASE_URL on Render."},
            "ai": {
                "groq": "ok" if groq else "missing",
                "gemini": "ok" if settings.gemini_api_key else "missing",
                "resume_reading": "ai" if groq else "basic rules (add GROQ_API_KEY)",
            },
            "jobs": {
                "adzuna": "ok"
                if settings.adzuna_app_id and settings.adzuna_app_key
                else "missing (add ADZUNA_APP_ID and ADZUNA_APP_KEY)",
                "jsearch": "ok" if settings.jsearch_api_key else "not set (optional)",
                "career_boards": "ok (no key needed)",
            },
            "daily": {
                "schedule": "ok" if settings.cron_secret else "missing (add CRON_SECRET)",
                "email": "ok"
                if settings.brevo_api_key and settings.digest_from_email
                else "not set (optional: BREVO_API_KEY and DIGEST_FROM_EMAIL)",
                "invites": "ok"
                if settings.supabase_secret_key
                else "missing (add SUPABASE_SECRET_KEY)",
            },
        }

    app.include_router(router)
    app.include_router(studio_router)
    app.include_router(jobs_router)
    app.include_router(agent_router)
    return app


app = create_app()
