from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from app.models.conversation_message import (
    ConversationMessage,
    MessageRole,
)
from app.models.search_intent import SearchIntent
from app.schemas.search import (
    SearchFilters,
    SearchLocation,
)


@dataclass
class SearchSession:
    owner_id: int
    original_query: str
    intent: SearchIntent
    location: SearchLocation | None = None
    filters: SearchFilters = field(
        default_factory=SearchFilters
    )
    places: list[dict[str, Any]] = field(default_factory=list)
    ranked_places: list[dict[str, Any]] = field(default_factory=list)
    conversation_history: list[ConversationMessage] = field(
        default_factory=list
    )
    session_id: str = field(
        default_factory=lambda: str(uuid4())
    )
    # Not if it comes from another process. Then they are looked up again.
    has_places: bool = True
    # Changes with each save.
    version: str = ""

    def add_message(
        self,
        role: MessageRole,
        content: str,
    ) -> None:
        self.conversation_history.append(
            ConversationMessage(
                role=role,
                content=content,
            )
        )
