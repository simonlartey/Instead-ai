"""Search near a place that the user names, such as an airport."""

import json

import pytest

from app.models.conversation_action import ConversationAction
from app.models.conversation_decision import ConversationDecision
from app.models.search_filter_updates import SearchFilterUpdates
from app.models.search_intent import SearchIntent
from app.providers.assistant.fake_conversation_decision_provider import (
    FakeConversationDecisionProvider,
)
from app.providers.assistant.fake_provider import FakeAssistantProvider
from app.providers.places.errors import PlacesProviderError
from app.schemas.search_intent import build_search_intent
from app.services.conversation_orchestrator import (
    ConversationOrchestrator,
)
from app.services.request_reader import (
    drop_unstated_limit,
    names_only_a_move,
    read_named_place,
    read_without_assistant,
)


FIRST_MESSAGE = "place to get russian cuisine"
SECOND_MESSAGE = "i need somewhere close to logan airport"
BOSTON = {"latitude": 42.3555, "longitude": -71.0565}
LOGAN = {
    "latitude": 42.3656,
    "longitude": -71.0096,
    "address": "Boston, MA 02128, USA",
}
# Miles from the chosen location, and miles from the airport.
PLACES = {
    "Cafe St. Petersburg": (7.2, 9.1),
    "Cafe Polonia": (1.8, 3.4),
    "Nova Restaurant": (0.3, 2.6),
}


class Places:
    def __init__(self, point=LOGAN):
        self.point = point
        self.searches = []
        self.lookups = []

    def find_point(self, name, latitude=None, longitude=None):
        self.lookups.append((name, latitude, longitude))

        if isinstance(self.point, Exception):
            raise self.point

        return self.point

    def search(self, **request):
        self.searches.append(request)
        from_airport = request["latitude"] == LOGAN["latitude"]

        return [
            {
                "id": name,
                "name": name,
                "primary_type": "russian_restaurant",
                "distance_miles": miles[from_airport],
                "rating": 4.6,
                "review_count": 300,
            }
            for name, miles in PLACES.items()
        ]


class Assistant(FakeAssistantProvider):
    def parse_search_intent(self, query):
        return build_search_intent(
            query,
            {"search_query": "russian restaurant", "cuisine": "russian"},
        )


class BrokenAssistant(FakeAssistantProvider):
    def parse_search_intent(self, query):
        raise json.JSONDecodeError("Expecting value", "", 0)


@pytest.fixture
def talk(app, signed_in_client):
    def run(*messages, places, decision=None, assistant=Assistant):
        app.extensions["assistant_provider"] = assistant()
        app.extensions["places_provider"] = places
        app.extensions["conversation_orchestrator"] = (
            ConversationOrchestrator(
                FakeConversationDecisionProvider(decision)
            )
        )
        first = signed_in_client.post(
            "/api/v1/search",
            json={"query": messages[0], "location": BOSTON},
        ).get_json()
        answers = [first]

        for message in messages[1:]:
            response = signed_in_client.post(
                f"/api/v1/search/{first['search_id']}/continue",
                json={"message": message},
            )
            assert response.status_code == 200
            answers.append(response.get_json())

        return answers

    return run


def reasons(answer):
    return {
        result["name"]: [r["text"] for r in result["match_reasons"]]
        for result in answer["results"]
    }


def test_a_follow_up_is_measured_from_the_airport(talk):
    places = Places()
    [_, answer] = talk(FIRST_MESSAGE, SECOND_MESSAGE, places=places)

    assert places.lookups == [("logan airport", *BOSTON.values())]
    assert places.searches[1] == {
        "query": "russian restaurant",
        "latitude": LOGAN["latitude"],
        "longitude": LOGAN["longitude"],
        "radius_meters": 3000,
    }
    assert answer["response"] == (
        "I found 3 places. Distances are from logan airport "
        "(Boston, MA 02128, USA). The first is Nova Restaurant (2.6 "
        "miles away, rated 4.6), then Cafe Polonia (3.4 miles away, "
        "rated 4.6), then Cafe St. Petersburg (9.1 miles away, rated "
        "4.6)."
    )
    assert reasons(answer)["Cafe Polonia"] == [
        "3.40 miles from logan airport"
    ]
    assert answer["filters"]["max_distance_meters"] is None


def test_the_airport_stays_and_is_looked_up_once(talk):
    places = Places()
    [*_, answer] = talk(
        FIRST_MESSAGE,
        SECOND_MESSAGE,
        "something closer",
        places=places,
    )

    assert len(places.lookups) == 1
    assert places.searches[2]["latitude"] == LOGAN["latitude"]
    # Closer than the 2.6 miles of the first place.
    assert answer["filters"]["max_distance_meters"] == 4183


@pytest.mark.parametrize(
    "point",
    (None, PlacesProviderError("Google Places search failed.")),
)
def test_a_place_that_is_not_found_is_said_so(talk, point):
    places = Places(point)
    [_, answer] = talk(FIRST_MESSAGE, SECOND_MESSAGE, places=places)

    assert places.searches[1]["query"] == (
        "russian restaurant near logan airport"
    )
    assert places.searches[1]["latitude"] == BOSTON["latitude"]
    assert (
        "I could not find logan airport on the map, so distances are "
        "from your chosen location."
    ) in answer["response"]


def test_a_limit_from_the_assistant_is_not_used(talk):
    """The assistant once added a limit of 5,000 meters."""

    [_, answer] = talk(
        FIRST_MESSAGE,
        "highly rated and close to logan airport",
        places=Places(),
        decision=ConversationDecision(
            action=ConversationAction.REFINE_RESULTS,
            filter_updates=SearchFilterUpdates(
                minimum_rating=4.5,
                max_distance_meters=5000,
            ),
        ),
    )

    assert answer["filters"]["max_distance_meters"] is None
    assert answer["filters"]["minimum_rating"] == 4.5
    assert "Distances are from logan airport" in answer["response"]


def test_the_search_can_return_to_the_chosen_location(talk):
    places = Places()
    talk(
        FIRST_MESSAGE,
        SECOND_MESSAGE,
        "actually near me instead",
        places=places,
        decision=ConversationDecision(
            action=ConversationAction.REFINE_RESULTS,
            filter_updates=SearchFilterUpdates.from_dict(
                {"remove": ["near_place"]}
            ),
        ),
    )

    assert places.searches[2]["latitude"] == BOSTON["latitude"]


def test_a_first_request_works_without_the_assistant(talk):
    places = Places()
    [answer] = talk(
        "russian food near Logan Airport within 3 miles",
        places=places,
        assistant=BrokenAssistant,
    )

    assert places.searches[0]["query"] == "russian food"
    assert places.lookups[0][0] == "Logan Airport"
    assert reasons(answer)["Nova Restaurant"] == [
        "2.60 miles from Logan Airport, within the 3.00 mile limit"
    ]


@pytest.mark.parametrize(
    ("text", "name"),
    (
        ("close to Logan Airport", "Logan Airport"),
        ("sushi near Fenway Park open now", "Fenway Park"),
        ("closer to the Colby campus, please", "the Colby campus"),
        ("coffee next to 10 St. James Ave", "10 St. James Ave"),
        ("ramen near me", None),
        ("near here", None),
        ("near a park", None),
        ("near the water", None),
        ("near the first one", None),
        ("not near Fenway Park", None),
        ("a cheap place", None),
        ("close to logan airport instead", "logan airport"),
        ("sushi near logan airport tonight", "logan airport"),
        ("near Fenway Park right now", "Fenway Park"),
        ("near logan airport. cheap please", "logan airport"),
        ("near Mt. Auburn Hospital", "Mt. Auburn Hospital"),
        ("near MIT if possible", "MIT"),
        ("near Boston so I can study", "Boston"),
        ("near the river and cheap", None),
        ("near the airport please", None),
        ("next to each other", None),
        ("near one of the parks", None),
        ("near your first pick", None),
        ("near public transport", None),
    ),
)
def test_named_places_are_read(text, name):
    assert read_named_place(text) == name


@pytest.mark.parametrize(
    ("message", "expected"),
    (
        (SECOND_MESSAGE, True),
        ("Something near Fenway Park?", True),
        ("sushi near Fenway Park", False),
        ("near Barnes and Noble", False),
        ("closer", False),
        ("close to Logan Airport instead", True),
        ("Is it near Logan Airport?", False),
        ("actually near me", True),
    ),
)
def test_only_a_plain_move_skips_the_assistant(message, expected):
    assert names_only_a_move(message) is expected


@pytest.mark.parametrize(
    ("text", "limit"),
    (
        ("russian food close to logan airport", None),
        ("coffee nearby", None),
        ("coffee I can walk to", 5000),
        ("coffee within 3 miles", 5000),
        ("I'm hungry, coffee close to Fenway", None),
        ("coffee within 500 feet", 5000),
    ),
)
def test_only_a_stated_limit_is_kept(text, limit):
    intent = SearchIntent(text, "food", max_distance_meters=5000)

    assert drop_unstated_limit(intent).max_distance_meters == limit


def test_the_name_is_left_out_of_the_words_to_search_for():
    intent = read_without_assistant("tacos near Fenway Park")

    assert intent.search_query == "tacos"
    assert intent.near_place == "Fenway Park"


@pytest.mark.parametrize("message", ("something closer to me", "near me"))
def test_near_me_returns_to_the_chosen_location(talk, message):
    places = Places()
    [_, _, answer] = talk(
        FIRST_MESSAGE,
        SECOND_MESSAGE,
        message,
        places=places,
    )

    assert places.searches[2]["latitude"] == BOSTON["latitude"]
    # The old distances were from the airport, so they set no limit.
    assert answer["filters"]["max_distance_meters"] is None


def new_search(query):
    return ConversationDecision(
        action=ConversationAction.RUN_NEW_SEARCH,
        rewritten_query=query,
    )


def test_a_new_search_stays_near_the_airport(app, signed_in_client, talk):
    places = Places()
    [first, _] = talk(FIRST_MESSAGE, SECOND_MESSAGE, places=places)
    app.extensions["conversation_orchestrator"] = ConversationOrchestrator(
        FakeConversationDecisionProvider(new_search("quiet sushi"))
    )

    def ask(message):
        return signed_in_client.post(
            f"/api/v1/search/{first['search_id']}/continue",
            json={"message": message},
        ).get_json()

    answer = ask("quiet sushi")
    assert places.searches[-1]["latitude"] == LOGAN["latitude"]
    assert len(places.lookups) == 1
    assert "Distances are from logan airport" in answer["response"]

    ask("quiet sushi near Fenway Park")
    assert places.lookups[-1][0] == "Fenway Park"

    ask("quiet sushi near me")
    assert places.searches[-1]["latitude"] == BOSTON["latitude"]


@pytest.mark.parametrize(
    ("message", "radius"),
    (
        ("quiet sushi", None),
        ("quiet sushi within 2 miles", 3219),
    ),
)
def test_a_rewritten_request_adds_no_limit(talk, message, radius):
    places = Places()
    talk(
        FIRST_MESSAGE,
        message,
        places=places,
        decision=new_search("quiet sushi within 2 miles"),
    )

    assert places.searches[1]["radius_meters"] == radius
