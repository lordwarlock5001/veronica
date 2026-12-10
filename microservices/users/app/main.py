import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.database import MongoDB
from app.routers import users

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await MongoDB().connect()
    yield
    await MongoDB().close()


app = FastAPI(title=get_settings().app.name, lifespan=lifespan)
app.include_router(users.router)


@app.get("/health", tags=["health"])
async def health():
    await MongoDB().db.command("ping")
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings().app
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, reload=True)
