"""Approval service with TTL and fail-closed expiry."""

from __future__ import annotations

import asyncio
from typing import Any, Callable, Coroutine

from app.config import settings
from app.store.database import ApprovalStore
from app.store.models import ApprovalStatus


ApprovalCallback = Callable[[str, ApprovalStatus, dict[str, Any]], Coroutine[Any, Any, None]]


class ApprovalService:
    def __init__(self) -> None:
        self._store = ApprovalStore()
        self._waiters: dict[str, asyncio.Future[ApprovalStatus]] = {}
        self._callback: ApprovalCallback | None = None
        self._ttl_task: asyncio.Task | None = None

    def set_callback(self, cb: ApprovalCallback) -> None:
        self._callback = cb

    async def start(self) -> None:
        self._ttl_task = asyncio.create_task(self._ttl_loop())

    async def stop(self) -> None:
        if self._ttl_task:
            self._ttl_task.cancel()
            try:
                await self._ttl_task
            except asyncio.CancelledError:
                pass

    async def request_approval(
        self,
        conversation_id: str,
        tool_name: str,
        server_name: str,
        arguments: dict,
        reason: str,
    ) -> ApprovalStatus:
        record = await self._store.create(
            {
                "conversation_id": conversation_id,
                "tool_name": tool_name,
                "server_name": server_name,
                "arguments": arguments,
                "reason": reason,
            },
            ttl_seconds=settings.approval_ttl_seconds,
        )

        future: asyncio.Future[ApprovalStatus] = asyncio.get_event_loop().create_future()
        self._waiters[record.id] = future

        if self._callback:
            await self._callback("approval_requested", {"approval": record.model_dump(mode="json")})

        try:
            status = await asyncio.wait_for(future, timeout=settings.approval_ttl_seconds)
            return status
        except asyncio.TimeoutError:
            await self._store.resolve(record.id, ApprovalStatus.EXPIRED)
            if self._callback:
                await self._callback("approval_expired", {"approval_id": record.id})
            return ApprovalStatus.EXPIRED
        finally:
            self._waiters.pop(record.id, None)

    async def resolve(self, approval_id: str, approved: bool, resolved_by: str = "admin") -> bool:
        status = ApprovalStatus.APPROVED if approved else ApprovalStatus.DENIED
        record = await self._store.resolve(approval_id, status, resolved_by)
        if not record:
            return False

        future = self._waiters.get(approval_id)
        if future and not future.done():
            future.set_result(status)

        if self._callback:
            await self._callback("approval_resolved", {"approval": record.model_dump(mode="json")})
        return True

    async def list_pending(self) -> list[dict]:
        records = await self._store.list_pending()
        return [r.model_dump(mode="json") for r in records]

    async def _ttl_loop(self) -> None:
        while True:
            try:
                expired = await self._store.expire_stale()
                for record in expired:
                    future = self._waiters.get(record.id)
                    if future and not future.done():
                        future.set_result(ApprovalStatus.EXPIRED)
                    if self._callback:
                        await self._callback("approval_expired", {"approval_id": record.id})
            except Exception:
                pass
            await asyncio.sleep(10)
