"""In-process async event bus for hot-reload."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Callable, Coroutine


EventHandler = Callable[[str, dict[str, Any]], Coroutine[Any, Any, None]]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        self._handlers[event_type].append(handler)

    async def publish(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        payload = data or {}
        for handler in self._handlers.get(event_type, []):
            try:
                await handler(event_type, payload)
            except Exception:
                pass

    async def publish_and_wait(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        payload = data or {}
        tasks = [handler(event_type, payload) for handler in self._handlers.get(event_type, [])]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
