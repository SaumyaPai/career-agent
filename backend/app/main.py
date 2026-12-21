"""FastAPI entry point. Run locally with: uvicorn app.main:app --reload"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.ai.llm import LLMRouter, build_router
from app.api.routes import router
from app.auth import TokenVerifier
from app.config import Settings, get_settings


def create_app(
    settings: Settings | None = None,
    *,
    verifier: TokenVerifier | None = None,
    llm: LLMRouter | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Career agent API", version=__version__)
    app.state.settings = settings
    app.state.verifier = verifier or TokenVerifier.from_settings(settings)
    app.state.llm = llm or build_router(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_origin_regex=settings.allowed_origin_regex,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=True,
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness check used by the frontend status card and the wake-up ping."""
        return {"status": "ok", "version": __version__, "env": settings.app_env}

    app.include_router(router)
    return app


app = create_app()
