from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Dict


@dataclass(slots=True)
class StoredFile:
    filename: str
    media_type: str
    content: bytes
    expires_at: float


class EphemeralFileStore:
    """A tiny in-memory, one-time download store.

    Files live only in process memory, expire automatically, and are removed
    immediately after download.
    """

    def __init__(self, ttl_seconds: int = 600) -> None:
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._items: Dict[str, StoredFile] = {}

    def put(self, filename: str, media_type: str, content: bytes) -> str:
        self.cleanup()
        token = uuid.uuid4().hex
        expires_at = time.time() + self.ttl_seconds
        with self._lock:
            self._items[token] = StoredFile(
                filename=filename,
                media_type=media_type,
                content=content,
                expires_at=expires_at,
            )
        return token

    def pop(self, token: str) -> StoredFile | None:
        self.cleanup()
        with self._lock:
            item = self._items.pop(token, None)
        if item is None:
            return None
        if item.expires_at < time.time():
            return None
        return item

    def cleanup(self) -> None:
        now = time.time()
        with self._lock:
            expired = [token for token, item in self._items.items() if item.expires_at < now]
            for token in expired:
                self._items.pop(token, None)
