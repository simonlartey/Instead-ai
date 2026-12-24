import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import SavedPlace, User


def add_user(email):
    user = User(email=email, display_name="Student")
    db.session.add(user)
    db.session.commit()

    return user.id


def test_only_the_place_id_is_stored(app):
    assert {column.name for column in SavedPlace.__table__.c} == {
        "user_id",
        "place_id",
        "saved_at",
    }


def test_a_place_is_saved_once_per_person(app):
    with app.app_context():
        first = add_user("first@example.com")
        second = add_user("second@example.com")

        db.session.add_all(
            [
                SavedPlace(user_id=first, place_id="place-1"),
                SavedPlace(user_id=second, place_id="place-1"),
            ]
        )
        db.session.commit()
        db.session.expunge_all()

        db.session.add(
            SavedPlace(user_id=first, place_id="place-1")
        )

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()
