import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.dependencies import get_model_factory
from app.api.routes import access, chat, models, providers
from app.core.config import get_settings
from app.core.exceptions import ErrorCode, OrchestrationError
from app.core.logging import setup_logging
from app.database.mongodb import MongoDB
from app.factories import default_registry
from app.repositories.access_repository import AccessRepository
from app.repositories.model_repository import ModelRepository
from app.services.model_service import ModelService

logger = logging.getLogger(__name__)


async def _health_monitor(interval: float) -> None:
    """Periodically tests every active model so health status stays fresh."""
    settings = get_settings()
    while True:
        await asyncio.sleep(interval)
        db = MongoDB().db
        service = ModelService(
            ModelRepository(db), AccessRepository(db), get_model_factory(), default_registry, settings.inference
        )
        try:
            await service.test_all_active()
        except Exception:
            logger.exception("Background health check failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    setup_logging(settings.app.log_level)
    await MongoDB().connect()
    monitor = None
    if settings.inference.health_check_interval_seconds > 0:
        monitor = asyncio.create_task(_health_monitor(settings.inference.health_check_interval_seconds))
    yield
    if monitor:
        monitor.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await monitor
    await get_model_factory().close()
    await MongoDB().close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app.name, lifespan=lifespan)
    if settings.app.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.app.cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["X-Request-ID"],
        )

    @app.exception_handler(OrchestrationError)
    async def orchestration_error_handler(_: Request, err: OrchestrationError) -> JSONResponse:
        if err.detail:
            logger.warning("Request failed", extra={"fields": {"code": err.code, "detail": err.detail}})
        headers = {"WWW-Authenticate": "Bearer"} if err.status_code == 401 else None
        return JSONResponse(
            status_code=err.status_code,
            content={"error": {"code": err.code, "message": err.message}},
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, err: RequestValidationError) -> JSONResponse:
        # FastAPI's default 422 echoes the submitted values back, which would reflect any
        # secret that was (wrongly) put in a request. Only locations and messages are returned.
        details = [
            {"loc": [str(p) for p in e.get("loc", ())], "message": e.get("msg", "invalid"), "type": e.get("type")}
            for e in err.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={"error": {"code": ErrorCode.INVALID_CONFIGURATION, "message": "Request validation failed.", "details": details}},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, err: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=err)
        internal = OrchestrationError(ErrorCode.INTERNAL_ERROR)
        return JSONResponse(status_code=500, content={"error": {"code": internal.code, "message": internal.message}})

    app.include_router(models.router)
    app.include_router(access.router)
    app.include_router(chat.router)
    app.include_router(providers.router)

    @app.get("/health", tags=["health"])
    async def health():
        await MongoDB().db.command("ping")
        return {"status": "ok", "providers": default_registry.providers()}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings().app
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port)
