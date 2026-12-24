from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select

from app.extensions import db
from app.models.saved_place import SavedPlace
from app.models.user import User
from app.providers.places.base import PlacesProvider
from app.providers.places.errors import PlacesProviderError
from app.schemas.saved_place import (
    MAX_DETAILS_PER_REQUEST,
    MAX_SAVED_PLACES,
)


class SavedPlaceLimitError(ValueError):
    """Raised when someone would have too many saved places."""


class SavedPlaceService:
    """Manage the places one person saved."""

    def __init__(self, user_id: int) -> None:
        self.user_id = user_id

    def list_place_ids(self) -> list[str]:
        """Return saved place IDs, newest first."""

        return list(
            db.session.scalars(
                select(SavedPlace.place_id)
                .where(SavedPlace.user_id == self.user_id)
                .order_by(
                    SavedPlace.saved_at.desc(),
                    SavedPlace.place_id,
                )
            )
        )

    def save(self, place_ids: list[str]) -> None:
        """Save places, oldest first. Already saved ones are kept."""

        # Makes simultaneous saves by one person wait for each other.
        db.session.get(User, self.user_id, with_for_update=True)

        saved = self.list_place_ids()
        new = [
            place_id
            for place_id in place_ids
            if place_id not in saved
        ]

        if new and len(saved) + len(new) > MAX_SAVED_PLACES:
            db.session.rollback()
            raise SavedPlaceLimitError(
                f"You can save up to {MAX_SAVED_PLACES} places. "
                "Remove one to save another."
            )

        now = datetime.now(timezone.utc)

        db.session.add_all(
            SavedPlace(
                user_id=self.user_id,
                place_id=place_id,
                saved_at=now + timedelta(microseconds=position),
            )
            for position, place_id in enumerate(new)
        )
        db.session.commit()

    def load_details(
        self,
        place_ids: list[str],
        provider: PlacesProvider,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Return place details, and the IDs that could not be loaded.

        Only places this person saved are looked up.
        """

        saved = set(self.list_place_ids())
        place_ids = [
            place_id for place_id in place_ids if place_id in saved
        ]

        def look_up(place_id: str) -> dict[str, Any] | None:
            try:
                return provider.get_place(place_id)
            except PlacesProviderError:
                return None

        # Looked up together so slow places do not add up.
        with ThreadPoolExecutor(MAX_DETAILS_PER_REQUEST) as executor:
            results = list(executor.map(look_up, place_ids))

        return (
            [place for place in results if place is not None],
            [
                place_id
                for place_id, place in zip(place_ids, results)
                if place is None
            ],
        )

    def remove(self, place_ids: list[str]) -> None:
        """Remove places. Ones that are not saved are ignored."""

        db.session.execute(
            delete(SavedPlace).where(
                SavedPlace.user_id == self.user_id,
                SavedPlace.place_id.in_(place_ids),
            )
        )
        db.session.commit()
