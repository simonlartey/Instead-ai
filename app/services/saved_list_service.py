from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.saved_list import SavedList, SavedListPlace
from app.models.saved_place import SavedPlace
from app.models.user import User
from app.schemas.saved_list import MAX_SAVED_LISTS

UNSAVED_PLACE = "Save the place before adding it to a list."


class SavedListNotFoundError(LookupError):
    """Raised when a person has no such list."""


class SavedListConflictError(ValueError):
    """Raised when a list can't be changed as asked."""


class SavedListService:
    """Manage the lists of one person."""

    def __init__(self, user_id: int) -> None:
        self.user_id = user_id

    def list_all(self) -> list[dict[str, Any]]:
        """Return every list by name, with the IDs of its places."""

        lists = db.session.scalars(
            select(SavedList)
            .where(SavedList.user_id == self.user_id)
            .order_by(func.lower(SavedList.name))
        ).all()
        place_ids = {saved_list.id: [] for saved_list in lists}

        for list_id, place_id in db.session.execute(
            select(SavedListPlace.list_id, SavedListPlace.place_id)
            .where(SavedListPlace.user_id == self.user_id)
            .order_by(SavedListPlace.place_id)
        ):
            place_ids[list_id].append(place_id)

        return [
            {
                "id": saved_list.id,
                "name": saved_list.name,
                "place_ids": place_ids[saved_list.id],
            }
            for saved_list in lists
        ]

    def create(self, name: str) -> int:
        """Make an empty list and return its ID."""

        self._lock()

        count = db.session.scalar(
            select(func.count())
            .select_from(SavedList)
            .where(SavedList.user_id == self.user_id)
        )

        if count >= MAX_SAVED_LISTS:
            self._refuse(
                f"You can have up to {MAX_SAVED_LISTS} lists. "
                "Delete one to make another."
            )

        self._require_new_name(name)
        saved_list = SavedList(user_id=self.user_id, name=name)
        db.session.add(saved_list)
        db.session.commit()

        return saved_list.id

    def rename(self, list_id: int, name: str) -> None:
        self._lock()
        saved_list = self._get(list_id)
        self._require_new_name(name, except_id=list_id)
        saved_list.name = name
        db.session.commit()

    def delete(self, list_id: int) -> None:
        """Delete a list. Its places stay saved."""

        self._lock()
        db.session.delete(self._get(list_id))
        db.session.commit()

    def add_places(self, list_id: int, place_ids: list[str]) -> None:
        """Add saved places. Ones already in the list are kept."""

        self._lock()
        self._get(list_id)

        saved = set(
            db.session.scalars(
                select(SavedPlace.place_id).where(
                    SavedPlace.user_id == self.user_id,
                    SavedPlace.place_id.in_(place_ids),
                )
            )
        )

        if len(saved) < len(place_ids):
            self._refuse(UNSAVED_PLACE)

        present = set(
            db.session.scalars(
                select(SavedListPlace.place_id).where(
                    SavedListPlace.list_id == list_id
                )
            )
        )
        db.session.add_all(
            SavedListPlace(
                list_id=list_id,
                place_id=place_id,
                user_id=self.user_id,
            )
            for place_id in place_ids
            if place_id not in present
        )

        try:
            db.session.commit()
        except IntegrityError:
            # A place was removed on another device in the meantime.
            self._refuse(UNSAVED_PLACE)

    def remove_places(self, list_id: int, place_ids: list[str]) -> None:
        """Take places out of a list. They stay saved."""

        self._get(list_id)
        db.session.execute(
            delete(SavedListPlace).where(
                SavedListPlace.list_id == list_id,
                SavedListPlace.place_id.in_(place_ids),
            )
        )
        db.session.commit()

    def _lock(self) -> None:
        """Make simultaneous changes by one person wait."""

        db.session.get(User, self.user_id, with_for_update=True)

    def _get(self, list_id: int) -> SavedList:
        saved_list = db.session.scalar(
            select(SavedList).where(
                SavedList.id == list_id,
                SavedList.user_id == self.user_id,
            )
        )

        if saved_list is None:
            db.session.rollback()
            raise SavedListNotFoundError("The list does not exist.")

        return saved_list

    def _require_new_name(
        self,
        name: str,
        except_id: int | None = None,
    ) -> None:
        same_name = db.session.scalar(
            select(SavedList.id).where(
                SavedList.user_id == self.user_id,
                func.lower(SavedList.name) == func.lower(name),
            )
        )

        if same_name not in (None, except_id):
            self._refuse("You already have a list with this name.")

    @staticmethod
    def _refuse(message: str) -> None:
        db.session.rollback()

        raise SavedListConflictError(message)
