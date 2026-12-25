import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from app.models.search_execution_result import (
    SearchExecutionResult,
)
from app.models.search_session import SearchSession
from app.models.search_intent import NearbyPoint, SearchIntent
from app.providers.assistant.base import AssistantProvider
from app.providers.places.base import PlacesProvider
from app.providers.places.errors import PlacesProviderError
from app.schemas.search import SearchRequest
from app.schemas.search_intent import apply_filters, firm_needs
from app.services.answer_writer import write_answer
from app.services.conversation_manager import ConversationManager
from app.services.match_explainer import explain_match
from app.services.place_filter import PlaceFilter
from app.services.place_relevance_ranker import (
    PlaceRelevanceRanker,
)
from app.services.request_reader import (
    add_stated_needs,
    add_stated_time,
    continue_from,
    drop_unstated_limit,
    read_without_assistant,
)


logger = logging.getLogger(__name__)

# "Close to" a named place favors places nearer than a plain search does.
NEAR_RADIUS_METERS = 3000


def current_time() -> datetime:
    return datetime.now(timezone.utc)


class SearchService:
    """Coordinate place retrieval, ranking, and response creation."""

    def __init__(
        self,
        places_provider: PlacesProvider,
        assistant_provider: AssistantProvider | None = None,
        conversation_manager: ConversationManager | None = None,
        relevance_ranker: PlaceRelevanceRanker | None = None,
        place_filter: PlaceFilter | None = None,
        clock: Callable[[], datetime] | None = None,
    ):
        self.places_provider = places_provider
        self.assistant_provider = assistant_provider
        self.conversation_manager = conversation_manager
        self.relevance_ranker = (
            relevance_ranker or PlaceRelevanceRanker()
        )
        self.place_filter = place_filter or PlaceFilter()
        self.clock = clock or current_time

    def search(
        self,
        search_request: SearchRequest,
        owner_id: int | None = None,
    ) -> dict:
        execution = self.execute(search_request)

        session = None

        if self.conversation_manager is not None:
            session = self.conversation_manager.start_session(
                owner_id=owner_id,
                original_query=search_request.query,
                intent=execution.intent,
                location=search_request.location,
                filters=search_request.filters,
                places=execution.places,
                ranked_places=execution.ranked_places,
                assistant_response=execution.assistant_response,
            )

        return {
            "search_id": (
                session.session_id
                if session is not None
                else f"search_{uuid4().hex}"
            ),
            "query": search_request.query,
            "result_count": len(
                execution.ranked_places
            ),
            "results": execution.ranked_places,
            "assistant_response": (
                execution.assistant_response
            ),
            "filter_status": {
                "mode": execution.filter_mode,
                "title": execution.filter_title,
                "message": execution.filter_message,
            },
        }

    def look_up_again(self, session: SearchSession) -> None:
        """Find the places of a chat that another process started."""

        assert self.conversation_manager is not None
        self.conversation_manager.add_places(
            session,
            self.execute(
                SearchRequest(
                    query=session.original_query,
                    location=session.location,
                    filters=session.filters,
                ),
                intent=session.intent,
            ),
        )

    def execute(
        self,
        search_request: SearchRequest,
        intent: SearchIntent | None = None,
        previous: SearchIntent | None = None,
        message: str = "",
    ) -> SearchExecutionResult:
        """
        Run a search.

        A follow-up passes the intent it refines, so that the request
        is not interpreted again. One that starts a new search passes
        the previous intent and its message instead.
        """

        latitude = None
        longitude = None

        if search_request.location is not None:
            latitude = search_request.location.latitude
            longitude = search_request.location.longitude

        if intent is None:
            intent = add_stated_time(
                self._parse_search_intent(search_request.query)
            )

            if previous is not None:
                intent = continue_from(previous, message, intent)

        intent = apply_filters(intent, search_request.filters)
        intent = self._note_time(intent)

        intent = self._find_near_point(intent, latitude, longitude)
        search_text = intent.search_query
        radius_meters = intent.max_distance_meters

        if intent.near_point is not None:
            latitude = intent.near_point.latitude
            longitude = intent.near_point.longitude
            radius_meters = radius_meters or NEAR_RADIUS_METERS
        elif intent.near_place:
            # Google may still know the place by its name.
            search_text = f"{search_text} near {intent.near_place}"

        results = self.places_provider.search(
            query=search_text,
            latitude=latitude,
            longitude=longitude,
            radius_meters=radius_meters,
        )

        filter_result = self.place_filter.apply_with_fallback(
            results,
            firm_needs(intent),
        )

        filtered_results = filter_result.places

        ranked_results = self.relevance_ranker.rank(
            query=intent.search_query,
            places=filtered_results,
            original_query=search_request.query,
            intent=intent,
        )
        ranked_results = [
            self._add_match_reasons(place, intent)
            for place in ranked_results
        ]

        return SearchExecutionResult(
            intent=intent,
            places=filtered_results,
            ranked_places=[
                self._leave_out_hours(place) for place in ranked_results
            ],
            assistant_response=write_answer(
                intent,
                filter_result,
                ranked_results,
            ),
            filter_mode=filter_result.mode,
            filter_title=filter_result.title,
            filter_message=filter_result.message,
        )

    def _note_time(self, intent: SearchIntent) -> SearchIntent:
        """Remember when "tonight" was first said in a conversation."""

        if intent.open_at is None:
            return intent

        now = self.clock()

        return replace(
            intent,
            open_at=replace(
                intent.open_at,
                asked_at=intent.open_at.asked_at or now,
                checked_at=now,
            ),
        )

    def _find_near_point(
        self,
        intent: SearchIntent,
        latitude: float | None,
        longitude: float | None,
    ) -> SearchIntent:
        """Look up a named place once. Follow-ups use the same point."""

        if not intent.near_place or intent.near_point is not None:
            return intent

        try:
            point = self.places_provider.find_point(
                intent.near_place,
                latitude=latitude,
                longitude=longitude,
            )
        except PlacesProviderError as error:
            self._log_failure("Finding a named place", error)
            point = None

        if point is None:
            return intent

        return replace(intent, near_point=NearbyPoint(**point))

    @staticmethod
    def _add_match_reasons(
        place: dict,
        intent: SearchIntent,
    ) -> dict:
        """Replace general reasons when the request states needs."""

        reasons = explain_match(place, intent)

        return {**place, "match_reasons": reasons} if reasons else place

    @staticmethod
    def _leave_out_hours(place: dict) -> dict:
        """They were only for checking, and can't be sent as JSON."""

        return {
            name: value
            for name, value in place.items()
            if name != "opening_hours"
        }

    def _parse_search_intent(
        self,
        query: str,
    ) -> SearchIntent:
        if self.assistant_provider is not None:
            try:
                intent = self.assistant_provider.parse_search_intent(
                    query
                )
            except Exception as error:
                self._log_failure("Reading a request", error)
            else:
                intent = drop_unstated_limit(intent)
                completed = add_stated_needs(intent)

                if completed != intent:
                    logger.warning(
                        "The assistant left out a need that the "
                        "request states. It was added."
                    )

                return completed

        return add_stated_needs(read_without_assistant(query))

    @staticmethod
    def _log_failure(task: str, error: Exception) -> None:
        """Log the kind of error only. Its message may quote the user."""

        logger.warning(
            "%s failed with %s. Search continued without it.",
            task,
            type(error).__name__,
        )
