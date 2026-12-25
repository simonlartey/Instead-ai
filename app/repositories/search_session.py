from abc import ABC, abstractmethod

from app.models.search_session import SearchSession


class SearchSessionRepository(ABC):
    """Interface for storing and retrieving search sessions."""

    @abstractmethod
    def save(self, session: SearchSession) -> None:
        """Store a new session or replace an existing session."""
        raise NotImplementedError

    @abstractmethod
    def get(
        self,
        session_id: str,
        owner_id: int,
    ) -> SearchSession | None:
        """
        Return a user's session, or None when it does not exist.

        Another user's session is treated as missing.
        """
        raise NotImplementedError

    @abstractmethod
    def keep_places(self, session: SearchSession) -> None:
        """Remember places that were looked up again for this session."""
        raise NotImplementedError

    @abstractmethod
    def delete_all(self, owner_id: int) -> None:
        """Delete every session of this user."""
        raise NotImplementedError
