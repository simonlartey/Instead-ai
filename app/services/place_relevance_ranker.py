import re
from collections.abc import Iterable

from app.models.search_intent import SearchIntent
from app.models.soft_needs import SOFT_NEEDS
from app.schemas.search import SearchFilters
from app.schemas.search_intent import firm_needs
from app.services.need_checker import (
    METERS_PER_MILE,
    NeedStatus,
    check_firm_needs,
    check_soft_needs,
)
from app.services.opening_times import check_opening


NEED_POINTS = {
    NeedStatus.MET: 1,
    NeedStatus.UNKNOWN: 0,
    NeedStatus.NOT_MET: -1,
}
# As much as one matching word in a place's main type.
SOFT_NEED_WEIGHT = 6

# A place with few reviews is treated as if it also had this many
# average ones, so that one perfect review does not win.
AVERAGE_RATING = 4.0
AVERAGE_REVIEWS = 20


class PlaceRelevanceRanker:
    """
    Rank places by the needs they meet, then by how well they match.

    The order is: places that are closed now, or at the time asked
    for, last,
    firm needs met, how far a place is past the distance limit,
    matching words and soft needs, distance, rating.
    """

    GENERIC_QUERY_TERMS = {
        "a",
        "an",
        "and",
        "at",
        "for",
        "in",
        "me",
        "near",
        "nearby",
        "of",
        "place",
        "places",
        "the",
        "to",
        "with",
    }

    PROXIMITY_PATTERNS = (
        r"\bnear me\b",
        r"\bnearby\b",
        r"\bclose to me\b",
        r"\bclosest\b",
        r"\bwalking distance\b",
        r"\bwalkable\b",
        r"\bwithin walking distance\b",
    )

    QUERY_SYNONYM_GROUPS = (
        {
            "affordable",
            "budget",
            "cheap",
            "inexpensive",
        },
        {
            "barber",
            "barbershop",
            "fade",
            "hair",
        },
        {
            "cafe",
            "coffee",
            "coffeehouse",
        },
        {
            "grocery",
            "groceries",
            "market",
            "supermarket",
        },
        {
            "peaceful",
            "quiet",
        },
        {
            "coworking",
            "library",
            "study",
            "workspace",
        },
        {
            "dining",
            "food",
            "restaurant",
        },
    )

    # Words that say little about what kind of place it is.
    GENERIC_KIND_TERMS = {
        "establishment",
        "food",
        "interest",
        "point",
        "service",
        "shop",
        "space",
        "spot",
        "store",
        "venue",
    }

    # A name such as "Quiet Corner" does not show that it is quiet.
    CLAIM_TERMS = {
        word
        for need, phrases in SOFT_NEEDS.items()
        for phrase in (need, *phrases)
        for word in re.findall(r"[a-z]+", phrase)
    }

    def rank(
        self,
        query: str,
        places: Iterable[dict],
        original_query: str | None = None,
        intent: SearchIntent | None = None,
    ) -> list[dict]:
        """Return places ordered from most to least relevant."""

        query_terms = self._tokenize(query)
        proximity_query = original_query or query
        prioritize_proximity = self._prioritizes_proximity(
            proximity_query
        )
        intent = intent or SearchIntent(
            original_query=proximity_query,
            search_query=query,
        )
        needs = firm_needs(intent)
        prioritize_proximity = (
            prioritize_proximity or intent.near_point is not None
        )

        return sorted(
            places,
            key=lambda place: (
                self._is_closed(place, needs),
                -self._need_points(place, intent, needs),
                self._miles_over_limit(place, needs),
                *self._sort_key(
                    place,
                    query_terms,
                    prioritize_proximity,
                    intent.soft_needs,
                ),
            ),
        )

    @staticmethod
    def _is_closed(place: dict, needs: SearchFilters) -> bool:
        if needs.open_now is True and place.get("open_now") is False:
            return True

        return (
            needs.open_at is not None
            and check_opening(place, needs.open_at).is_open is False
        )

    def _miles_over_limit(
        self,
        place: dict,
        needs: SearchFilters,
    ) -> float:
        """Say how far a place is past the distance asked for."""

        if needs.max_distance_meters is None:
            return 0.0

        distance = self._distance_or_infinity(
            place.get("distance_miles")
        )
        limit = needs.max_distance_meters / METERS_PER_MILE

        return max(0.0, distance - limit)

    def _need_points(
        self,
        place: dict,
        intent: SearchIntent,
        needs: SearchFilters,
    ) -> int:
        """Count firm needs, including the kind of place asked for."""

        checks = check_firm_needs(place, needs)

        return (
            sum(NEED_POINTS[status] for status in checks.values())
            + self._is_kind(place, intent.category)
            + self._is_kind(place, intent.cuisine)
        )

    def _is_kind(self, place: dict, kind: str | None) -> bool:
        place_terms = (
            self._tokenize(place.get("primary_type"))
            | self._tokenize(place.get("category"))
            | self._tokenize_many(place.get("types"))
        ) - self.GENERIC_KIND_TERMS
        kind_terms = self._expand(
            self._tokenize(kind) - self.GENERIC_KIND_TERMS
        )

        return bool(place_terms & kind_terms)

    def score(
        self,
        query: str,
        place: dict,
    ) -> int:
        """Calculate a deterministic relevance score for one place."""

        query_terms = self._tokenize(query)

        return self._score_terms(query_terms, place)

    def _sort_key(
        self,
        place: dict,
        query_terms: set[str],
        prioritize_proximity: bool,
        soft_needs: tuple[str, ...],
    ) -> tuple:
        relevance_score = self._score_terms(
            query_terms,
            place,
        ) + SOFT_NEED_WEIGHT * sum(
            NEED_POINTS[status]
            for status in check_soft_needs(place, soft_needs).values()
        )
        review_count = self._number_or_zero(
            place.get("review_count")
        )
        rating = self._weigh_rating(
            self._number_or_zero(place.get("rating")),
            review_count,
        )
        distance = self._distance_or_infinity(
            place.get("distance_miles")
        )

        distance_tier = self._distance_tier(
            distance,
            prioritize_proximity=prioritize_proximity,
        )

        if prioritize_proximity:
            return (
                -relevance_score,
                distance,
                -rating,
                -review_count,
                str(place.get("name", "")).lower(),
            )

        return (
            -relevance_score,
            distance_tier,
            -rating,
            -review_count,
            distance,
            str(place.get("name", "")).lower(),
        )

    @staticmethod
    def _weigh_rating(rating: float, review_count: float) -> float:
        if not rating:
            return 0.0

        return (
            rating * review_count + AVERAGE_RATING * AVERAGE_REVIEWS
        ) / (review_count + AVERAGE_REVIEWS)

    @classmethod
    def _distance_tier(
        cls,
        distance: float,
        *,
        prioritize_proximity: bool,
    ) -> int:
        """Group comparable places into practical distance bands."""

        if distance == float("inf"):
            return 5

        thresholds = (
            (1.0, 2.0, 5.0, 10.0)
            if prioritize_proximity
            else (2.0, 5.0, 10.0, 25.0)
        )

        for tier, maximum_distance in enumerate(
            thresholds
        ):
            if distance <= maximum_distance:
                return tier

        return 4

    @classmethod
    def _prioritizes_proximity(
        cls,
        query: object,
    ) -> bool:
        if not isinstance(query, str):
            return False

        normalized_query = query.lower()

        return any(
            re.search(pattern, normalized_query)
            for pattern in cls.PROXIMITY_PATTERNS
        )

    def _score_terms(
        self,
        query_terms: set[str],
        place: dict,
    ) -> int:
        if not query_terms:
            return 0

        name_terms = (
            self._tokenize(place.get("name")) - self.CLAIM_TERMS
        )
        category_terms = self._tokenize(
            place.get("category")
        )
        primary_type_terms = self._tokenize(
            place.get("primary_type")
        )
        type_terms = self._tokenize_many(
            place.get("types")
        )

        return sum(
            6 * bool(words & primary_type_terms)
            + 5 * bool(words & category_terms)
            + 4 * bool(words & type_terms)
            + 2 * bool(words & name_terms)
            for words in self._word_groups(query_terms)
        )

    def _word_groups(self, terms: set[str]) -> list[set[str]]:
        """
        Put words that mean the same together, so each counts once.

        Otherwise a "fast food restaurant" beats every other
        restaurant in a search for food.
        """

        groups = [
            group
            for group in self.QUERY_SYNONYM_GROUPS
            if terms & group
        ]
        others = terms.difference(*groups)

        return groups + [{term} for term in others]

    def _tokenize_many(self, values: object) -> set[str]:
        if not isinstance(values, list):
            return set()

        terms: set[str] = set()

        for value in values:
            terms.update(self._tokenize(value))

        return terms

    def _expand(self, terms: set[str]) -> set[str]:
        expanded_terms = set(terms)

        for synonym_group in self.QUERY_SYNONYM_GROUPS:
            if terms & synonym_group:
                expanded_terms.update(synonym_group)

        return expanded_terms

    def _tokenize(self, value: object) -> set[str]:
        if not isinstance(value, str):
            return set()

        normalized = value.lower().replace("_", " ")
        terms = set(
            re.findall(r"[a-z0-9]+", normalized)
        )

        return terms - self.GENERIC_QUERY_TERMS

    @staticmethod
    def _number_or_zero(value: object) -> float:
        if isinstance(value, bool):
            return 0.0

        if isinstance(value, (int, float)):
            return float(value)

        return 0.0

    @staticmethod
    def _distance_or_infinity(value: object) -> float:
        if isinstance(value, bool):
            return float("inf")

        if isinstance(value, (int, float)):
            return float(value)

        return float("inf")
