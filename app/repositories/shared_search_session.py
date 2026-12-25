"""Keeps chats in Redis, so that every process can go on with them.

Nothing that came from Google is saved there, because Google does not
allow it: no places, and no answer, as it names them. Whoever goes on
with a chat in another process looks the places up again.
"""

import json
import logging
from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import uuid4

from redis import Redis, RedisError

from app.models.conversation_message import MessageRole
from app.models.search_intent import SearchIntent
from app.models.search_session import SearchSession
from app.models.stated_time import StatedTime
from app.repositories.in_memory_search_session import (
    MAX_IDLE_TIME,
    InMemorySearchSessionRepository,
)
from app.repositories.search_session import SearchSessionRepository
from app.schemas.search import SearchFilters, SearchLocation


logger = logging.getLogger(__name__)

# A chat of another format is treated as missing.
FORMAT = 1


class SharedSearchSessionRepository(SearchSessionRepository):
    """
    The chat in Redis, and the places in the memory of this process.

    Each change gets a new version. The places in memory are used only
    if they belong to the version in Redis.
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._memory = InMemorySearchSessionRepository()

    def save(self, session: SearchSession) -> None:
        session.version = uuid4().hex
        self._memory.save(session)

        try:
            self._redis.set(
                _key(session.owner_id, session.session_id),
                _write(session),
                ex=MAX_IDLE_TIME,
            )
        except RedisError as error:
            self._warn(error)

    def get(self, session_id: str, owner_id: int) -> SearchSession | None:
        known = self._memory.get(session_id, owner_id)

        try:
            saved = self._redis.getex(
                _key(owner_id, session_id), ex=MAX_IDLE_TIME
            )
        except RedisError as error:
            self._warn(error)
            # Good enough, as other processes can't change it now.
            return known

        session = _read(saved, session_id, owner_id) if saved else None

        if session is None or (known and known.version == session.version):
            return known

        return session

    def keep_places(self, session: SearchSession) -> None:
        self._memory.save(session)

    def delete_all(self, owner_id: int) -> None:
        self._memory.delete_all(owner_id)
        delete_chats(self._redis, owner_id)

    @staticmethod
    def _warn(error: RedisError) -> None:
        logger.warning(
            "Redis can't keep a chat. It stays in this process.",
            extra={"fields": {"error": type(error).__name__}},
        )


def delete_chats(redis: Redis, owner_id: int) -> None:
    """Delete every chat of this person."""

    # The name of a session holds no character with a meaning here.
    for key in redis.scan_iter(_key(owner_id, "*"), count=1000):
        redis.delete(key)


def _key(owner_id: int, session_id: str) -> str:
    return f"instead:chat:{owner_id}:{session_id}"


def _write(session: SearchSession) -> str:
    intent = asdict(session.intent)
    # Where the named place is came from Google. It is looked up again.
    del intent["near_point"]

    return json.dumps(
        {
            "format": FORMAT,
            "version": session.version,
            "query": session.original_query,
            "intent": intent,
            "filters": asdict(session.filters),
            "location": session.location and asdict(session.location),
            "said": [
                message.content
                for message in session.conversation_history
                if message.role == MessageRole.USER
            ],
        },
        default=datetime.isoformat,
    )


def _read(
    saved: str | bytes, session_id: str, owner_id: int
) -> SearchSession | None:
    data = json.loads(saved)

    if data["format"] != FORMAT:
        return None

    location = data["location"]
    session = SearchSession(
        owner_id=owner_id,
        original_query=data["query"],
        intent=SearchIntent(**_restore(data["intent"])),
        location=SearchLocation(**location) if location else None,
        filters=SearchFilters(**_restore(data["filters"])),
        session_id=session_id,
        has_places=False,
        version=data["version"],
    )

    for text in data["said"]:
        session.add_message(MessageRole.USER, text)

    return session


def _restore(values: dict[str, Any]) -> dict[str, Any]:
    """Turn lists into tuples, and the stated time into its class."""

    restored = {
        name: tuple(value) if isinstance(value, list) else value
        for name, value in values.items()
    }

    if time := restored.get("open_at"):
        for name in ("asked_at", "checked_at"):
            if time[name]:
                time[name] = datetime.fromisoformat(time[name])

        restored["open_at"] = StatedTime(**time)

    return restored
