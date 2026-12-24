"""Replay a real search in Boston whose follow-ups both failed."""

import json
import logging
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

    def run(*messages, answer="{}"):
        client = Client(answer)
        assistant = Assistant()
        places = Places(PLACES)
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
