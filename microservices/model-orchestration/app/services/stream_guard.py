"""Runs a provider stream under deadlines and a cancel signal.

The provider generator is consumed by its own producer task and handed over through a small
queue. Cancelling the producer task is then the single way to stop a stream, whatever the
reason (client disconnect, cancel request, timeout): the generator's cleanup runs in the task
that owns it, which closes the provider connection and stops generation."""

import asyncio
import contextlib
from collections.abc import AsyncIterator

from app.core.exceptions import ErrorCode, ProviderError, StreamCancelled
from app.schemas.streaming import ProviderChunk

KEEPALIVE = object()
_DONE = object()


async def _pump(source: AsyncIterator[ProviderChunk], queue: asyncio.Queue) -> None:
    try:
        async for chunk in source:
            await queue.put(chunk)
        await queue.put(_DONE)
    except asyncio.CancelledError:
        raise
    except BaseException as err:  # handed to the consumer, which re-raises it
        await queue.put(err)
    finally:
        aclose = getattr(source, "aclose", None)
        if aclose:
            with contextlib.suppress(Exception):
                await aclose()


async def guarded_stream(
    source: AsyncIterator[ProviderChunk],
    cancel_event: asyncio.Event,
    *,
    first_chunk_timeout: float,
    idle_timeout: float,
    keepalive_interval: float,
) -> AsyncIterator[ProviderChunk | object]:
    """Yield the source's chunks, or KEEPALIVE when nothing arrived for keepalive_interval.

    Raises StreamCancelled when cancel_event is set, and REQUEST_TIMEOUT when the provider is
    silent for longer than first_chunk_timeout (before the first chunk) or idle_timeout."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=64)
    producer = asyncio.create_task(_pump(source, queue))
    cancel_wait = asyncio.create_task(cancel_event.wait())
    get: asyncio.Task | None = None
    received_any = False
    last_activity = loop.time()
    try:
        while True:
            if get is None:
                get = asyncio.create_task(queue.get())
            limit = idle_timeout if received_any else first_chunk_timeout
            remaining = last_activity + limit - loop.time()
            if remaining <= 0:
                raise ProviderError(ErrorCode.REQUEST_TIMEOUT, detail=f"no data from provider for {limit:.0f}s")
            done, _ = await asyncio.wait(
                {get, cancel_wait}, timeout=min(remaining, keepalive_interval), return_when=asyncio.FIRST_COMPLETED
            )
            if cancel_wait in done:
                raise StreamCancelled()
            if get not in done:
                yield KEEPALIVE
                continue
            item = get.result()
            get = None
            if item is _DONE:
                return
            if isinstance(item, BaseException):
                raise item
            received_any = True
            last_activity = loop.time()
            yield item
    finally:
        for task in (get, cancel_wait, producer):
            if task is not None:
                task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await producer
