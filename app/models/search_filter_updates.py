from dataclasses import dataclass, replace
from typing import Any

from app.models.search_intent import SearchIntent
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


@dataclass(frozen=True)
class SearchFilterUpdates:
    """Represent validated partial changes to search filters."""

    price_levels: tuple[int, ...] | None = None
    open_now: bool | None = None
    minimum_rating: float | None = None
    max_distance_meters: int | None = None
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
            removed=tuple(sorted(removed)),
        )

    @staticmethod
    def _parse_removed(value: Any) -> set[str]:
        if value is None:
            return set()

        if not isinstance(value, list) or not all(
            isinstance(name, str) and name in UNUSED_VALUES
            for name in value
        ):
            raise SearchValidationError(
                "Removed filters must be a list of filter names."
            )

        return set(value)

    def apply(
        self,
        current_filters: SearchFilters,
    ) -> SearchFilters:
        """Merge supplied updates into an existing filter set."""

        return replace(
            current_filters,
            **{name: UNUSED_VALUES[name] for name in self.removed},
            **self._new_values(),
        )

    def apply_to_intent(self, intent: SearchIntent) -> SearchIntent:
        """
        Forget the needs that a follow-up replaces or removes.

        The new values are kept in the filters.
        """

        return replace(
            intent,
            **{
                name: UNUSED_VALUES[name]
                for name in (*self.removed, *self._new_values())
            },
        )

    def has_updates(self) -> bool:
        return bool(self.removed or self._new_values())

    def _new_values(self) -> dict[str, Any]:
        return {
            name: value
            for name in UNUSED_VALUES
            if name not in self.removed
            and (value := getattr(self, name)) is not None
        }
