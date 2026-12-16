"""One bounded asynchronous worker. No inference runs on the event loop."""
import asyncio
from dataclasses import dataclass
from time import perf_counter_ns

from engine import validate


@dataclass
class Entry:
    text: str
    enqueued: int
    reply: asyncio.Future


class Worker:
    """Collect at most limit requests, waiting up to window_ms from the oldest arrival."""
    def __init__(self, engine, limit, window_ms, capacity=32):
        if not 1 <= limit <= capacity or capacity > 2048 or not 0 <= window_ms <= 100:
            raise ValueError('Invalid batch or capacity policy')
        self.engine = engine
        self.limit = limit
        self.window_ns = int(window_ms * 1_000_000)
        self.pending = asyncio.Queue(capacity)
        self.service = None
        self.closed = True
        self.sequence = 0

    async def __aenter__(self):
        if self.service is not None:
            raise RuntimeError('Use a new worker for a new run')
        self.closed = False
        self.service = asyncio.create_task(self._loop())
        return self

    async def __aexit__(self, *exc):
        self.closed = True
        await self.pending.join()
        await self.pending.put(None)
        await self.service

    async def route(self, text):
        validate(text)
        if self.closed:
            raise RuntimeError('No active worker')
        future = asyncio.get_running_loop().create_future()
        self.pending.put_nowait(Entry(text, perf_counter_ns(), future))
        return await future

    async def _collect(self, first):
        items = [first]
        end = first.enqueued + self.window_ns
        while len(items) < self.limit:
            if not self.pending.empty():
                items.append(self.pending.get_nowait())
                continue
            remaining = (end - perf_counter_ns()) / 1e9
            if remaining <= 0:
                break
            try:
                async with asyncio.timeout(remaining):
                    items.append(await self.pending.get())
            except TimeoutError:
                break
        return items

    async def _loop(self):
        while True:
            first = await self.pending.get()
            if first is None:
                self.pending.task_done()
                break
            group = await self._collect(first)
            active = [item for item in group if not item.reply.cancelled()]
            try:
                if active:
                    await self._execute(active)
            finally:
                for _ in group:
                    self.pending.task_done()

    async def _execute(self, items):
        self.sequence += 1
        started = perf_counter_ns()
        try:
            values = await asyncio.to_thread(self.engine, [item.text for item in items])
            if len(values) != len(items):
                raise RuntimeError('Model returned the wrong item count')
        except ValueError as error:
            # One overlength token sequence must not reject unrelated messages.
            if len(items) > 1:
                for item in items:
                    if not item.reply.cancelled():
                        await self._execute([item])
            else:
                self._fail(items, error)
            return
        except Exception as error:
            self._fail(items, error)
            return
        elapsed = perf_counter_ns()-started
        for item, value in zip(items, values):
            if not item.reply.done():
                item.reply.set_result(dict(prediction=value, batch=self.sequence,
                                           size=len(items), wait_ms=(started-item.enqueued)/1e6,
                                           service_ms=elapsed/1e6))

    @staticmethod
    def _fail(items, error):
        for item in items:
            if not item.reply.done():
                item.reply.set_exception(type(error)(str(error)) if type(error) in (RuntimeError, ValueError)
                                         else RuntimeError(type(error).__name__))
