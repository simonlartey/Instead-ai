from datetime import timedelta

from app.models.search_intent import SearchIntent
from app.models.search_session import SearchSession
from app.repositories.in_memory_search_session import (
    InMemorySearchSessionRepository,
)


OWNER_ID = 1


def create_session() -> SearchSession:
    return SearchSession(
        owner_id=OWNER_ID,
        original_query="Find a quiet cafe",
        intent=SearchIntent(
            original_query="Find a quiet cafe",
            search_query="quiet cafe",
            category="cafe",
            preferences=("quiet",),
        ),
    )


def test_repository_saves_and_retrieves_session():
    repository = InMemorySearchSessionRepository()
    session = create_session()

    repository.save(session)

    assert repository.get(session.session_id, OWNER_ID) is session


def test_repository_returns_none_for_unknown_session():
    repository = InMemorySearchSessionRepository()

    assert repository.get("missing-session", OWNER_ID) is None


def test_repository_replaces_existing_session():
    repository = InMemorySearchSessionRepository()
    original_session = create_session()

    repository.save(original_session)

    replacement_session = SearchSession(
        owner_id=OWNER_ID,
        session_id=original_session.session_id,
        original_query="Find an affordable restaurant",
        intent=SearchIntent(
            original_query="Find an affordable restaurant",
            search_query="affordable restaurant",
            category="restaurant",
            preferences=("affordable",),
        ),
    )

    repository.save(replacement_session)

    assert repository.get(original_session.session_id, OWNER_ID) is replacement_session


def test_repository_instances_do_not_share_sessions():
    first_repository = InMemorySearchSessionRepository()
    second_repository = InMemorySearchSessionRepository()
    session = create_session()

    first_repository.save(session)

    assert first_repository.get(session.session_id, OWNER_ID) is session
    assert second_repository.get(session.session_id, OWNER_ID) is None


class Clock:
    def __init__(self) -> None:
        self.seconds = 0

    def __call__(self) -> float:
        return self.seconds


def test_repository_removes_idle_sessions():
    clock = Clock()
    repository = InMemorySearchSessionRepository(
        max_idle_time=timedelta(seconds=60),
        clock=clock,
    )
    idle, used = create_session(), create_session()
    repository.save(idle)
    repository.save(used)

    clock.seconds = 59
    assert repository.get(used.session_id, OWNER_ID) is used

    clock.seconds = 60
    assert repository.get(used.session_id, OWNER_ID) is used
    assert repository.get(idle.session_id, OWNER_ID) is None


def test_saving_a_session_removes_other_idle_sessions():
    clock = Clock()
    repository = InMemorySearchSessionRepository(
        max_idle_time=timedelta(seconds=60),
        clock=clock,
    )
    repository.save(create_session())

    clock.seconds = 60
    newest = create_session()
    repository.save(newest)

    assert list(repository._sessions) == [newest.session_id]


def test_another_user_cannot_get_or_keep_a_session_alive():
    clock = Clock()
    repository = InMemorySearchSessionRepository(
        max_idle_time=timedelta(seconds=60),
        clock=clock,
    )
    session = create_session()
    repository.save(session)

    clock.seconds = 59
    assert repository.get(session.session_id, OWNER_ID + 1) is None

    clock.seconds = 60
    assert repository.get(session.session_id, OWNER_ID) is None
