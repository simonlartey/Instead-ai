from dataclasses import dataclass, replace
from typing import Any

from app.models.search_intent import SearchIntent
from app.models.stated_time import StatedTime
from app.schemas.search import (
    SearchFilters,
    SearchValidationError,
)


# The value of each filter when it is not in use.
UNUSED_VALUES = {
    "price_levels": (),
    "open_now": None,
    "minimum_rating": None,
    "max_distance_meters": None,
}
MAX_PLACE_LENGTH = 100


@dataclass(frozen=True)
class SearchFilterUpdates:
    """Represent validated partial changes to search filters."""

    price_levels: tuple[int, ...] | None = None
    open_now: bool | None = None
    minimum_rating: float | None = None
    max_distance_meters: int | None = None
    near_place: str | None = None
    # Added to the ones that a search already has.
    soft_needs: tuple[str, ...] = ()
    open_at: StatedTime | None = None
    removed: tuple[str, ...] = ()

    @classmethod
    def from_dict(
        cls,
        data: Any,
    ) -> "SearchFilterUpdates":
        if not isinstance(data, dict):
            raise SearchValidationError(
                "Filter updates must be an object."
            )

        filters = SearchFilters.from_dict(data)
        removed = cls._parse_removed(data.get("remove"))
        near_place = data.get("near_place")
        price_levels = filters.price_levels or None
        open_now = filters.open_now

        if data.get("price_levels") == []:
            removed.add("price_levels")

        # "It does not need to be open" is not a wish for closed places.
        if open_now is False:
            removed.add("open_now")
            open_now = None

        return cls(
            price_levels=price_levels,
            open_now=open_now,
            minimum_rating=filters.minimum_rating,
            max_distance_meters=filters.max_distance_meters,
            near_place=(
                near_place.strip()[:MAX_PLACE_LENGTH] or None
                if isinstance(near_place, str)
                else None
            ),
            removed=tuple(sorted(removed)),
        )

    @staticmethod
    def _parse_removed(value: Any) -> set[str]:
        """Keep the known names, so one bad name loses nothing else."""

        if not isinstance(value, list):
            return set()

        return {
            name
            for name in value
            if isinstance(name, str)
            and (name in UNUSED_VALUES or name == "near_place")
        }

    def apply(
        self,
        current_filters: SearchFilters,
    ) -> SearchFilters:
        """Merge supplied updates into an existing filter set."""

        # Another time replaces "open now".
        if self.open_at is not None:
            current_filters = replace(current_filters, open_now=None)

        return replace(
            current_filters,
            **{
                name: UNUSED_VALUES[name]
                for name in self.removed
                if name in UNUSED_VALUES
            },
            **self._new_values(),
        )

    def apply_to_intent(self, intent: SearchIntent) -> SearchIntent:
        """
        Forget the needs that a follow-up replaces or removes.

        The new values are kept in the filters. A named place, soft
        needs and a time other than now are not filters, so they are
        kept here.
        """

        intent = self._change_time(self._add_soft_needs(intent))

        if self.near_place or "near_place" in self.removed:
            intent = replace(
                intent,
                near_place=self.near_place,
                near_point=None,
            )

        return replace(
            intent,
            **{
                name: UNUSED_VALUES[name]
                for name in (*self.removed, *self._new_values())
                if name in UNUSED_VALUES
            },
        )

    def has_updates(self) -> bool:
        return bool(
            self.removed
            or self.near_place
            or self.soft_needs
            or self.open_at
            or self._new_values()
        )

    def _change_time(self, intent: SearchIntent) -> SearchIntent:
        if self.open_at is not None:
            return replace(intent, open_at=self.open_at, open_now=None)

        if self.open_now or "open_now" in self.removed:
            return replace(intent, open_at=None)

        return intent

    def _add_soft_needs(self, intent: SearchIntent) -> SearchIntent:
        """Add them to the words too, so that Google can use them."""

        added = [
            need
            for need in self.soft_needs
            if need not in intent.soft_needs
        ]
        words = [need.replace("_", " ") for need in added]

        return replace(
            intent,
            original_query=", ".join((intent.original_query, *words)),
            search_query=" ".join((intent.search_query, *words)),
            soft_needs=(*intent.soft_needs, *added),
        )

    def _new_values(self) -> dict[str, Any]:
        return {
            name: value
            for name in UNUSED_VALUES
            if name not in self.removed
            and (value := getattr(self, name)) is not None
        }
