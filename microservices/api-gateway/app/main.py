import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, proxy, users
from app.clients.upstream import Upstreams
from app.core.config import get_settings
from app.core.exceptions import ErrorCode, GatewayError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=get_settings().app.log_level)
    app.state.upstreams = Upstreams()
    yield
    await app.state.upstreams.close()


def _error(status_code: int, code: str, message: str, headers: dict | None = None, **extra) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"error": {"code": code, "message": message, **extra}}, headers=headers
    )


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app.name, lifespan=lifespan)
    if settings.app.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.app.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["X-Request-ID", "Retry-After"],
        )

    @app.exception_handler(GatewayError)
    async def gateway_error_handler(_: Request, err: GatewayError) -> JSONResponse:
        return _error(err.status_code, err.code, err.message, err.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, err: RequestValidationError) -> JSONResponse:
        # FastAPI's default 422 echoes submitted values, which would reflect passwords.
        details = [
            {"loc": [str(p) for p in e.get("loc", ())], "message": e.get("msg", "invalid")} for e in err.errors()
        ]
        return _error(422, ErrorCode.INVALID_REQUEST, "Request validation failed.", details=details)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, err: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=err)
        return _error(500, ErrorCode.INTERNAL_ERROR, "An internal error occurred.")

    # users.router holds /api/v1/users/{id}; proxy.router adds /api/v1/users/{id}/models.
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(proxy.router)

    @app.get("/health", tags=["health"])
    async def health():
        """Liveness: the gateway process is up."""
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def ready(request: Request):
        """Readiness: both upstream services answer their /health."""
        upstreams: Upstreams = request.app.state.upstreams
        result = {}
        for name, client in (("users", upstreams.users), ("model_orchestration", upstreams.models), ("admin", upstreams.admin), ("conversations", upstreams.conversations)):
            try:
                result[name] = "ok" if (await client.get("/health", timeout=3)).status_code == 200 else "down"
            except Exception:
                result[name] = "down"
        healthy = all(v == "ok" for v in result.values())
        return JSONResponse(status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", **result})

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings().app
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port)
