import logging
from dataclasses import replace

from app.models.conversation_action import ConversationAction
from app.models.conversation_decision import (
    ConversationDecision,
)
from app.models.search_filter_updates import SearchFilterUpdates
from app.models.search_session import SearchSession
from app.providers.assistant.conversation_decision_provider import (
    ConversationDecisionProvider,
)
from app.schemas.search_intent import MAX_QUERY_LENGTH
from app.services.request_reader import (
    add_time,
    is_question,
    leaves_named_place,
    move_search,
    names_only_a_move,
    names_only_relative_needs,
    read_plain_wishes,
    tighten,
)

logger = logging.getLogger(__name__)


class ConversationOrchestrator:
    """Decide how a follow-up search message should be handled."""

    def __init__(
        self,
        decision_provider: ConversationDecisionProvider,
    ) -> None:
        self.decision_provider = decision_provider

    def decide(
        self,
        session: SearchSession,
        message: str,
    ) -> ConversationDecision:
        normalized_message = message.strip()

        if not normalized_message:
            raise ValueError(
                "Conversation message cannot be blank."
            )

        # Distances from the named place say nothing about the user's.
        is_leaving = leaves_named_place(
            normalized_message,
            session.intent,
        )

        if not is_leaving and names_only_relative_needs(
            normalized_message
        ):
            updates = tighten(
                normalized_message,
                SearchFilterUpdates(),
                session.intent,
                session.ranked_places,
            )

            if updates.has_updates():
                return ConversationDecision(
                    action=ConversationAction.REFINE_RESULTS,
                    filter_updates=updates,
                )

        if names_only_a_move(normalized_message):
            updates = move_search(
                normalized_message,
                SearchFilterUpdates(),
                session.intent,
            )

            if updates.has_updates():
                return ConversationDecision(
                    action=ConversationAction.REFINE_RESULTS,
                    filter_updates=updates,
                )

        wishes = read_plain_wishes(normalized_message)

        if wishes is not None:
            return ConversationDecision(
                action=ConversationAction.REFINE_RESULTS,
                filter_updates=wishes,
            )

        conversation_history = [
            {
                "role": history_message.role.value,
                "content": history_message.content,
            }
            for history_message in session.conversation_history
        ]

        try:
            decision = self.decision_provider.decide(
                message=normalized_message,
                original_intent=session.intent,
                conversation_history=conversation_history,
                places=session.ranked_places,
            )
        except (TypeError, ValueError) as error:
            # The assistant answered, but not with a usable decision.
            # Only the kind of error, because its text may quote the user.
            logger.warning(
                "Reading a follow-up failed with %s. "
                "Continued without a decision.",
                type(error).__name__,
            )

            return self._decide_without(session, normalized_message)

        if decision.action is not ConversationAction.REFINE_RESULTS:
            return decision

        return replace(
            decision,
            filter_updates=move_search(
                normalized_message,
                tighten(
                    normalized_message,
                    add_time(normalized_message, decision.filter_updates),
                    session.intent,
                    session.ranked_places,
                ),
                session.intent,
            ),
        )

    @staticmethod
    def _decide_without(
        session: SearchSession,
        message: str,
    ) -> ConversationDecision:
        """Answer a question. Otherwise search for both wishes."""

        if is_question(message):
            return ConversationDecision(
                action=ConversationAction.ANSWER_EXISTING
            )

        space = max(0, MAX_QUERY_LENGTH - len(message) - 2)

        return ConversationDecision(
            action=ConversationAction.RUN_NEW_SEARCH,
            rewritten_query=(
                f"{session.original_query[:space]}, {message}"
            ),
        )
