from __future__ import annotations

import asyncio
import json
import threading
from typing import Any


class EventHub:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queues: set[asyncio.Queue[str]] = set()
        self._lock = threading.Lock()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
        with self._lock:
            self._queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        with self._lock:
            self._queues.discard(queue)

    def publish(self, kind: str, payload: dict[str, Any]) -> None:
        message = json.dumps({'kind': kind, 'payload': payload}, ensure_ascii=True)
        loop = self._loop
        if loop is None:
            return

        with self._lock:
            queues = list(self._queues)

        for queue in queues:
            loop.call_soon_threadsafe(self._queue_put_nowait, queue, message)

    @staticmethod
    def _queue_put_nowait(queue: asyncio.Queue[str], message: str) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(message)
