from collections.abc import Callable
from datetime import timedelta
from threading import Lock
from time import monotonic

from app.models.search_session import SearchSession
from app.repositories.search_session import SearchSessionRepository


MAX_IDLE_TIME = timedelta(hours=2)


class InMemorySearchSessionRepository(SearchSessionRepository):
    """Store search sessions in process memory until they are idle."""

    def __init__(
        self,
        max_idle_time: timedelta = MAX_IDLE_TIME,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._max_idle_seconds = max_idle_time.total_seconds()
        self._clock = clock
        self._lock = Lock()
        # Ordered from least to most recently used.
        self._sessions: dict[str, tuple[float, SearchSession]] = {}

    def save(self, session: SearchSession) -> None:
        with self._lock:
            self._remove_idle_sessions()
            self._store(session)

    def get(
        self,
        session_id: str,
        owner_id: int,
    ) -> SearchSession | None:
        with self._lock:
            self._remove_idle_sessions()
            entry = self._sessions.get(session_id)

            if entry is None:
                return None

            _, session = entry

            # Checked before the session counts as used.
            if session.owner_id != owner_id:
                return None

            self._store(session)

            return session

    def keep_places(self, session: SearchSession) -> None:
        self.save(session)

    def delete_all(self, owner_id: int) -> None:
        with self._lock:
            self._sessions = {
                session_id: entry
                for session_id, entry in self._sessions.items()
                if entry[1].owner_id != owner_id
            }

    def _store(self, session: SearchSession) -> None:
        self._sessions.pop(session.session_id, None)
        self._sessions[session.session_id] = (
            self._clock(),
            session,
        )

    def _remove_idle_sessions(self) -> None:
        oldest_allowed = self._clock() - self._max_idle_seconds

        while self._sessions:
            session_id = next(iter(self._sessions))
            last_used, _ = self._sessions[session_id]

            if last_used > oldest_allowed:
                return

            del self._sessions[session_id]
