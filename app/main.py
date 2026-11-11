import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.api import api_router
from app.api.endpoints.health import router as health_router
from app.core.config import Settings
from app.services.engine_loader import get_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=settings.log_level)
        app.state.loaded = get_engine(settings)
        logging.getLogger(__name__).info("Engine started: %s", app.state.loaded.mode)
        yield

    app = FastAPI(title="Альфа-Курс API", version="1.0.0", lifespan=lifespan)
    app.include_router(api_router)
    app.include_router(health_router)

    @app.middleware("http")
    async def engine_errors(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:
            logging.getLogger(__name__).error("Request failed: %s %s (error_type=%s)",
                                             request.method, request.url.path, type(exc).__name__)
            return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    # CORS is outside error handling so frontend browsers can read failed requests too.
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_credentials=settings.cors_allow_credentials,
                       allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])

    return app


app = create_app()
