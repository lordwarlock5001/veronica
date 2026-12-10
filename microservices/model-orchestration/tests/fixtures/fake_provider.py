"""A scriptable provider used by tests. Registering it is exactly how a real new provider is added."""

import asyncio
from collections.abc import AsyncIterator

from pydantic import BaseModel, ConfigDict

from app.core.exceptions import ErrorCode, ProviderError
from app.factories.base import AdapterBackedFactory
from app.providers.base import ProviderAdapter
from app.schemas.chat import ChatMessage, Usage
from app.schemas.streaming import ProviderChunk


class FakeConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str = "Hello World"
    fail_after_chunks: int | None = None  # raise PROVIDER_UNAVAILABLE after N chunks
    hang_after_chunks: int | None = None  # stop producing (simulates a stalled provider)
    skip_finish: bool = False  # end without a finish signal (connection dropped)
    healthy: bool = True


class FakeAdapter(ProviderAdapter):
    closed_streams = 0  # how many streams ran their cleanup (provider connection closed)
    last_params: dict = {}

    def __init__(self, conn: FakeConnection) -> None:
        self.conn = conn

    async def stream(self, messages: list[ChatMessage], params: dict) -> AsyncIterator[ProviderChunk]:
        FakeAdapter.last_params = params
        pieces = self.conn.reply.split(" ")
        try:
            for i, piece in enumerate(pieces):
                if self.conn.fail_after_chunks is not None and i == self.conn.fail_after_chunks:
                    raise ProviderError(ErrorCode.PROVIDER_UNAVAILABLE, detail="fake failure")
                if self.conn.hang_after_chunks is not None and i == self.conn.hang_after_chunks:
                    await asyncio.sleep(3600)
                yield ProviderChunk(content=piece if i == 0 else f" {piece}")
                await asyncio.sleep(0)
            if not self.conn.skip_finish:
                yield ProviderChunk(finish_reason="stop", usage=Usage(input_tokens=3, output_tokens=len(pieces)))
        finally:
            FakeAdapter.closed_streams += 1

    async def health_check(self) -> None:
        if not self.conn.healthy:
            raise ProviderError(ErrorCode.PROVIDER_UNAVAILABLE, detail="fake unhealthy")


class FakeFactory(AdapterBackedFactory):
    provider = "fake"
    connection_schema = FakeConnection

    async def config(self, model_config) -> None:
        connection = self.validate_configuration(model_config)
        self._install(FakeAdapter(connection), model_config)
