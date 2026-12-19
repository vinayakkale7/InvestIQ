from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.api.errors import register_error_handlers
from app.api.router import api_router
from app.core.config import Settings
from app.db.session import open_database


def create_app(settings: Settings | None = None) -> CORSMiddleware:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(api: FastAPI) -> AsyncIterator[None]:
        with open_database(settings) as sessions:
            api.state.db_sessions = sessions
            try:
                yield
            finally:
                api.state.db_sessions = None

    api = FastAPI(title="InvestIQ API", version="0.1.0", lifespan=lifespan)
    api.include_router(api_router)
    register_error_handlers(api)

    # Wrap the entire app so error responses carry the same CORS policy.
    return CORSMiddleware(
        api,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )


app = create_app()
