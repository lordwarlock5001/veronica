import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import models, overview, providers, users
from app.clients.upstream import Upstreams
from app.core.config import get_settings
from app.core.exceptions import AdminError

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1/admin"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=get_settings().app.log_level)
    app.state.upstreams = Upstreams()
    yield
    await app.state.upstreams.close()


def _error(status_code: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message, **extra}})


def create_app() -> FastAPI:
    app = FastAPI(title=get_settings().app.name, lifespan=lifespan)

    @app.exception_handler(AdminError)
    async def admin_error_handler(_: Request, err: AdminError) -> JSONResponse:
        extra = {"details": err.details} if err.details else {}
        return _error(err.status_code, err.code, err.message, **extra)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, err: RequestValidationError) -> JSONResponse:
        # Never echo submitted values back (passwords).
        details = [{"loc": [str(p) for p in e.get("loc", ())], "message": e.get("msg", "invalid")} for e in err.errors()]
        return _error(422, "INVALID_REQUEST", "Request validation failed.", details=details)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, err: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=err)
        return _error(500, "INTERNAL_ERROR", "An internal error occurred.")

    for module in (overview, users, models, providers):
        app.include_router(module.router, prefix=API_PREFIX)

    @app.get("/health", tags=["health"])
    async def health():
        return {"status": "ok"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings().app
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port)
