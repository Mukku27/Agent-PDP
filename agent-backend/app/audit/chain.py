"""Hash-chained tamper-evident audit log."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_entry(prev_hash: str, payload: str) -> str:
    return hashlib.sha256(f"{prev_hash}:{payload}".encode()).hexdigest()


@dataclass
class AuditEntry:
    id: str
    timestamp: str
    event_type: str
    conversation_id: str
    payload: dict[str, Any]
    prev_hash: str
    entry_hash: str
    seq: int = 0


class AuditChain:
    GENESIS_HASH = "0" * 64

    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []
        self._last_hash = self.GENESIS_HASH

    @property
    def last_hash(self) -> str:
        return self._last_hash

    def append(
        self,
        event_type: str,
        conversation_id: str,
        payload: dict[str, Any],
    ) -> AuditEntry:
        entry_id = str(uuid4())
        ts = _utcnow()
        body = json.dumps(
            {"id": entry_id, "timestamp": ts, "event_type": event_type, "conversation_id": conversation_id, "payload": payload},
            sort_keys=True,
            default=str,
        )
        entry_hash = _hash_entry(self._last_hash, body)
        entry = AuditEntry(
            id=entry_id,
            timestamp=ts,
            event_type=event_type,
            conversation_id=conversation_id,
            payload=payload,
            prev_hash=self._last_hash,
            entry_hash=entry_hash,
        )
        self._entries.append(entry)
        entry.seq = len(self._entries)
        self._last_hash = entry_hash
        return entry

    def load(self, entries: list[AuditEntry]) -> None:
        ordered = sorted(entries, key=lambda entry: entry.seq)
        self._entries = ordered
        self._last_hash = ordered[-1].entry_hash if ordered else self.GENESIS_HASH

    def verify_integrity(self) -> tuple[bool, str]:
        prev = self.GENESIS_HASH
        for entry in self._entries:
            if entry.prev_hash != prev:
                return False, f"Chain broken at entry {entry.id}: prev_hash mismatch"
            body = json.dumps(
                {
                    "id": entry.id,
                    "timestamp": entry.timestamp,
                    "event_type": entry.event_type,
                    "conversation_id": entry.conversation_id,
                    "payload": entry.payload,
                },
                sort_keys=True,
                default=str,
            )
            expected = _hash_entry(prev, body)
            if entry.entry_hash != expected:
                return False, f"Chain broken at entry {entry.id}: hash mismatch"
            prev = entry.entry_hash
        return True, "Chain integrity verified"

    def get_entries(self, conversation_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        entries = self._entries
        if conversation_id:
            entries = [e for e in entries if e.conversation_id == conversation_id]
        return [
            {
                "id": e.id,
                "timestamp": e.timestamp,
                "event_type": e.event_type,
                "conversation_id": e.conversation_id,
                "payload": e.payload,
                "prev_hash": e.prev_hash,
                "entry_hash": e.entry_hash,
                "seq": e.seq,
            }
            for e in entries[-limit:]
        ]
