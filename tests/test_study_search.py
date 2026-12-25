"""Replay a real search in Boston whose follow-ups both failed."""

import json
import logging
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.providers.assistant.fake_provider import FakeAssistantProvider
from app.providers.assistant.openai_conversation_decision_provider import (
    OpenAIConversationDecisionProvider,
)
from app.schemas.search_intent import build_search_intent
from app.services.conversation_orchestrator import (
    ConversationOrchestrator,
)
from app.services.opening_times import read_opening_hours
from tests.opening_hours_helpers import every_day
from tests.test_boston_search import BOSTON, Places, names, place, reasons


FIRST_MESSAGE = "need somewhere quiet to study"
WIFI = "A place with wifi"
OUTLET = "a place with power outlet"
LIBRARY = "Boston Public Library"
PLACES = [
    place(LIBRARY, 4.8, 3000, 1.2, "library"),
    place("Thinking Cup", 4.5, 900, 0.4, "cafe"),
]
# Answers that hold no decision that can be followed.
UNUSABLE = (
    "",
    "Sure, here you go!",
    "[]",
    "{}",
    '{"action": "search_again"}',
    '{"action": "refine_results"}',
    '{"action": "refine_results", "filter_updates": {}}',
    '{"action": "refine_results", "filter_updates": {"wifi": true}}',
    '{"action": "refine_results", "filter_updates": {"open_now": "yes"}}',
    '{"action": "run_new_search"}',
    '{"action": "clarify"}',
)


class Assistant(FakeAssistantProvider):
    def __init__(self):
        super().__init__()
        self.queries = []

    def parse_search_intent(self, query):
        self.queries.append(query)

        return build_search_intent(
            query,
            {
                "search_query": "quiet study space",
                "category": "study space",
                "preferences": ["quiet", "study_friendly"],
            },
        )


class Client:
    """Stand in for the OpenAI client."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = 0
        self.responses = self

    def create(self, **_request):
        self.calls += 1

        if isinstance(self.answer, Exception):
            raise self.answer

        return SimpleNamespace(output_text=self.answer)


@pytest.fixture
def talk(app, signed_in_client):
    """Search and follow up, with the given answer to each follow-up."""

    def run(*messages, answer="{}", found=PLACES):
        client = Client(answer)
        assistant = Assistant()
        places = Places(found)
        app.extensions["assistant_provider"] = assistant
        app.extensions["places_provider"] = places
        app.extensions["conversation_orchestrator"] = (
            ConversationOrchestrator(
                OpenAIConversationDecisionProvider(
                    api_key="test-key", model="test-model", client=client
                )
            )
        )
        first = signed_in_client.post(
            "/api/v1/search",
            json={"query": messages[0], "location": BOSTON},
        ).get_json()
        responses = [
            signed_in_client.post(
                f"/api/v1/search/{first['search_id']}/continue",
                json={"message": message},
            )
            for message in messages[1:]
        ]

        return SimpleNamespace(
            first=first,
            responses=responses,
            requests=places.requests,
            queries=assistant.queries,
            calls=client.calls,
        )

    return run


def test_the_two_follow_ups_add_their_needs(talk):
    talked = talk(
        FIRST_MESSAGE,
        WIFI,
        OUTLET,
        answer=json.dumps(
            {
                "action": "refine_results",
                "filter_updates": {"preferences": ["power outlet"]},
            }
        ),
    )
    wifi, outlet = talked.responses

    assert [wifi.status_code, outlet.status_code] == [200, 200]
    assert names(wifi.get_json()) == names(outlet.get_json())
    assert reasons(outlet.get_json(), LIBRARY) == {
        "Quiet: not confirmed",
        "Study friendly: not confirmed",
        "Wi-Fi: not confirmed",
        "Outlets: not confirmed",
    }
    assert outlet.get_json()["response"].endswith(
        "Google's details do not confirm Quiet, Study friendly, Wi-Fi "
        "or Outlets for all of them."
    )
    assert talked.requests[-1]["query"] == "quiet study space wifi outlets"
    assert talked.requests[-1]["latitude"] == BOSTON["latitude"]


@pytest.mark.parametrize(
    "message",
    (
        WIFI,
        OUTLET,
        "Wi-Fi please",
        "somewhere with outlets and good wifi",
        "cheap, with wifi, within a mile",
    ),
)
def test_plain_wishes_need_no_assistant(talk, message):
    talked = talk(FIRST_MESSAGE, message, answer=TimeoutError())

    assert talked.responses[0].status_code == 200
    assert talked.calls == 0


@pytest.mark.parametrize(
    "message",
    (
        "does it have wifi",
        "does it have wifi?",
        "wifi?",
        "not quiet",
        "without wifi",
        "it does not need to be quiet",
        "quieter",
        "a barber with wifi",
        "please",
    ),
)
def test_other_messages_go_to_the_assistant(talk, message):
    talked = talk(
        FIRST_MESSAGE, message, answer='{"action": "answer_existing"}'
    )

    assert talked.calls == 1
    assert talked.responses[0].get_json()["action"] == "answer_existing"


@pytest.mark.parametrize("answer", UNUSABLE)
def test_an_unusable_answer_starts_a_search_with_both_wishes(
    talk, caplog, answer
):
    message = "with a view of the river"

    with caplog.at_level(logging.WARNING):
        talked = talk(FIRST_MESSAGE, WIFI, message, answer=answer)

    response = talked.responses[-1]

    assert response.status_code == 200
    assert response.get_json()["action"] == "run_new_search"
    assert talked.queries[-1] == f"{FIRST_MESSAGE}, wifi, {message}"
    assert "Reading a follow-up failed with" in caplog.text
    assert "river" not in caplog.text


def test_a_question_is_answered_when_the_decision_is_unusable(talk):
    talked = talk(FIRST_MESSAGE, "which one is the closest?")

    assert talked.responses[0].get_json()["action"] == "answer_existing"


def test_an_outage_is_said_plainly(talk, caplog):
    talked = talk(
        FIRST_MESSAGE,
        "with a view of the river",
        answer=TimeoutError("with a view of the river"),
    )
    [response] = talked.responses

    assert response.status_code == 503
    assert response.get_json()["error"] == {
        "code": "conversation_decision_unavailable",
        "message": (
            "The search assistant can't be reached right now, so that "
            "message could not be read. Your results are still here. "
            "Try again in a moment."
        ),
    }
    assert "TimeoutError" in caplog.text
    assert "river" not in caplog.text


def test_needs_are_read_without_any_assistant(app, talk, monkeypatch):
    def fail(_assistant, _query):
        raise TimeoutError

    monkeypatch.setattr(Assistant, "parse_search_intent", fail)
    talked = talk(FIRST_MESSAGE, "with a view of the river")

    assert reasons(talked.responses[0].get_json(), LIBRARY) == {
        "Quiet: not confirmed",
        "Study friendly: not confirmed",
    }


# About 5:25 PM in Boston, on December 24.
ASKED = datetime(2026, 12, 24, 22, 25, tzinfo=timezone.utc)
MIDNIGHT_MESSAGE = "need somewhere quiet to study past midnight"
LAMONT = "Lamont Library"


def with_hours(found, closes):
    """Add the hours of each day. 26 is 2 AM on the next day."""

    hours = {
        "utcOffsetMinutes": -300,
        "currentOpeningHours": every_day("2026-12-24", 8, closes),
    }

    return {**found, "opening_hours": read_opening_hours(hours)}


@pytest.fixture
def evening(monkeypatch):
    monkeypatch.setattr(
        "app.services.search_service.current_time", lambda: ASKED
    )


LIBRARIES = [
    with_hours(place(LIBRARY, 4.8, 3000, 1.2, "library"), 20),
    with_hours(place(LAMONT, 4.5, 52, 3.2, "library"), 26),
    place("Unknown Hall", 4.0, 10, 1.0, "library"),
]


def test_the_whole_conversation(talk, evening):
    talked = talk(MIDNIGHT_MESSAGE, WIFI, OUTLET, found=LIBRARIES)
    answers = [
        talked.first["assistant_response"],
        *(answer.get_json()["response"] for answer in talked.responses),
    ]

    for text in answers:
        assert text.startswith(
            "I found 1 place open past midnight, and 1 more with details "
            "missing. The first is Lamont Library (3.2 miles away, rated "
            "4.5), then Unknown Hall (1.0 miles away, rated 4.0)."
        )
        assert "open now" not in text

    assert answers[2].endswith(
        "Google's details do not confirm Quiet, Study friendly, Wi-Fi "
        "or Outlets for all of them."
    )
    assert "Open until 2:00 AM" in reasons(talked.first, LAMONT)
    assert "opening_hours" not in talked.first["results"][0]


def test_no_place_is_open_past_midnight(talk, evening):
    talked = talk(MIDNIGHT_MESSAGE, found=[LIBRARIES[0]])

    assert talked.first["assistant_response"].startswith(
        "No place is confirmed to be open past midnight. Showing the "
        "closest matches. It is Boston Public Library"
    )
    assert "Not open past midnight" in reasons(talked.first, LIBRARY)


def test_a_time_replaces_open_now_and_the_other_way(talk, evening):
    refine = json.dumps(
        {"action": "refine_results", "filter_updates": {"open_now": True}}
    )
    talked = talk(
        MIDNIGHT_MESSAGE,
        "open now",
        "open until 1 am",
        # The assistant wrongly answers these with open_now.
        "I would rather go there tomorrow at 9 am",
        answer=refine,
        found=LIBRARIES,
    )
    now, until_1, tomorrow = (
        response.get_json() for response in talked.responses
    )

    assert now["response"].startswith("I found 3 places open now.")
    assert until_1["response"].startswith(
        "I found 1 place open until 1 AM, and 1 more"
    )
    assert until_1["filters"]["open_now"] is None
    assert tomorrow["response"].startswith(
        "I found 2 places open tomorrow at 9 AM, and 1 more"
    )
    assert "Open Friday from 8:00 AM to 8:00 PM" in reasons(
        tomorrow, LIBRARY
    )


def test_a_new_search_keeps_the_time(talk, evening):
    rewritten = json.dumps(
        {"action": "run_new_search", "rewritten_query": "a cafe"}
    )
    talked = talk(
        MIDNIGHT_MESSAGE,
        "a cafe instead of a library",
        "a cafe, any time is fine",
        answer=rewritten,
        found=LIBRARIES,
    )
    kept, dropped = (item.get_json() for item in talked.responses)

    assert "open past midnight" in kept["response"]
    assert dropped["response"].startswith("I found 3 places.")


def test_the_assistant_can_not_turn_a_time_into_now(
    talk, evening, monkeypatch
):
    def read(_assistant, query):
        return build_search_intent(
            query,
            {
                "search_query": "quiet study space",
                "open_now": True,
                "preferences": ["late_night", "open past midnight"],
            },
        )

    monkeypatch.setattr(Assistant, "parse_search_intent", read)
    talked = talk(MIDNIGHT_MESSAGE, found=LIBRARIES)

    assert reasons(talked.first, LAMONT) == {"Open until 2:00 AM"}


def test_why_the_farther_library_came_first(talk, evening):
    """Only its later hours put it first, and not its name or type."""

    in_order = [LIBRARIES[1], LIBRARIES[0]]
    same_hours = [with_hours(library, 20) for library in in_order]

    assert names(talk(MIDNIGHT_MESSAGE, found=in_order).first) == [LAMONT]
    assert names(talk(MIDNIGHT_MESSAGE, found=same_hours).first) == [
        LIBRARY,
        LAMONT,
    ]
    assert names(talk(FIRST_MESSAGE, found=in_order).first) == [
        LIBRARY,
        LAMONT,
    ]
