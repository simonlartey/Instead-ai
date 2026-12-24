from dataclasses import dataclass
from typing import Any

from app.schemas.search import SearchFilters
from app.services.need_checker import NeedStatus, check_firm_needs


NEED_DESCRIPTIONS = {
    "open_now": "open now",
    "price": "in your price range",
    "distance": "within your distance",
    "rating": "at your minimum rating",
}


@dataclass
class PlaceFilterResult:
    """Describe the outcome of applying the firm needs."""

    places: list[dict[str, Any]]
    mode: str
    title: str | None = None
    message: str | None = None


class PlaceFilter:
    """Keep the places that can meet the firm needs of a search."""

    def apply_with_fallback(
        self,
        places: list[dict[str, Any]],
        needs: SearchFilters,
    ) -> PlaceFilterResult:
        """
        Leave out places that are known to miss a need.

        A place with an unknown detail stays, because it may fit. When
        no place is known to meet every need, the closest ones are
        returned with a message about what was missed.
        """

        if not places:
            return PlaceFilterResult(
                places=[],
                mode="empty",
                title="No matching places found",
                message=(
                    "Try changing your wording or broadening "
                    "your search."
                ),
            )

        checks = [check_firm_needs(place, needs) for place in places]
        possible = [
            place
            for place, check in zip(places, checks, strict=True)
            if NeedStatus.NOT_MET not in check.values()
        ]

        if any(self._meets_all(check) for check in checks):
            return PlaceFilterResult(places=possible, mode="exact")

        return PlaceFilterResult(
            places=possible or list(places),
            mode="fallback",
            title="No place is a full match",
            message=self._describe_missed_needs(checks),
        )

    @staticmethod
    def _meets_all(check: dict[str, NeedStatus]) -> bool:
        return all(
            status is NeedStatus.MET for status in check.values()
        )

    @staticmethod
    def _describe_missed_needs(
        checks: list[dict[str, NeedStatus]],
    ) -> str:
        sentences = []

        for need in checks[0]:
            description = NEED_DESCRIPTIONS[need]
            statuses = {check[need] for check in checks}

            if NeedStatus.MET in statuses:
                continue

            if NeedStatus.UNKNOWN in statuses:
                sentences.append(
                    f"No place is confirmed to be {description}."
                )
            else:
                sentences.append(f"No place is {description}.")

        if not sentences:
            needs = " and ".join(
                NEED_DESCRIPTIONS[need] for need in checks[0]
            )
            sentences.append(f"No place is confirmed to be {needs}.")

        sentences.append("Showing the closest matches.")

        return " ".join(sentences)
