"""In-memory session store keyed by session_id (TTL, max sessions). No database (MVP scope)."""

import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from typing import TypeVar

from backend.shared.config import settings
from backend.shared.models.session import ProjectSession

DEFAULT_MAX_SESSIONS = 200
T = TypeVar("T")


class SessionStore:
    def __init__(
        self,
        ttl_minutes: float = settings.session_ttl_minutes,
        max_sessions: int = DEFAULT_MAX_SESSIONS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_minutes * 60
        self._max = max_sessions
        self._clock = clock
        self._items: OrderedDict[str, tuple[float, ProjectSession]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    def save(self, session: ProjectSession) -> None:
        with self._lock:
            self._purge()
            self._items[session.session_id] = (self._clock(), session)
            self._items.move_to_end(session.session_id)
            while len(self._items) > self._max:
                self._items.popitem(last=False)  # evict the least recently used session

    def get(self, session_id: str) -> ProjectSession | None:
        with self._lock:
            self._purge()
            item = self._items.get(session_id)
            if item is None:
                return None
            self._items[session_id] = (self._clock(), item[1])  # touching extends the TTL
            self._items.move_to_end(session_id)
            return item[1]

    def update(
        self, session_id: str, change: Callable[[ProjectSession], tuple[ProjectSession, T]]
    ) -> tuple[ProjectSession, T] | None:
        """Read, change and save one session atomically (one change at a time per store).

        Returns None if the session is unknown. If `change` raises, nothing is saved.
        """
        with self._lock:
            self._purge()
            item = self._items.get(session_id)
            if item is None:
                return None
            new, extra = change(item[1])
            self._items[session_id] = (self._clock(), new)
            self._items.move_to_end(session_id)
            return new, extra

    def __len__(self) -> int:
        with self._lock:
            self._purge()
            return len(self._items)

    def _purge(self) -> None:
        now = self._clock()
        expired = [k for k, (t, _) in self._items.items() if now - t > self._ttl]
        for k in expired:
            del self._items[k]


store = SessionStore()
