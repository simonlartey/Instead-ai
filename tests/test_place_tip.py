import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import PlaceTip, TipStatus, User


def add_user(email="writer@colby.edu"):
    user = User(email=email, display_name="Writer")
    db.session.add(user)
    db.session.commit()

    return user


def build_tip(user, **overrides):
    values = {
        "place_id": "place-1",
        "place_name": "Corner Cafe",
        "author_id": user.id,
        "text": "Ask for the student menu.",
    }
    values.update(overrides)

    return PlaceTip(**values)


def test_tip_starts_pending_and_unreviewed(app):
    with app.app_context():
        tip = build_tip(add_user())
        db.session.add(tip)
        db.session.commit()

        assert tip.status is TipStatus.PENDING
        assert tip.created_at is not None
        assert tip.reviewed_at is None
        assert "pending" in repr(tip)


@pytest.mark.parametrize(
    "status",
    (TipStatus.PENDING, TipStatus.APPROVED),
)
def test_second_open_tip_for_a_place_is_refused(app, status):
    with app.app_context():
        user = add_user()
        db.session.add(build_tip(user, status=status))
        db.session.commit()
        db.session.add(build_tip(user))

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()


def test_closed_tips_do_not_block_a_new_one(app):
    with app.app_context():
        user = add_user()
        db.session.add_all(
            [
                build_tip(user, status=TipStatus.REJECTED),
                build_tip(user, status=TipStatus.REMOVED),
                build_tip(user),
                build_tip(user, place_id="place-2"),
                build_tip(add_user("other@colby.edu")),
            ]
        )
        db.session.commit()

        assert db.session.query(PlaceTip).count() == 5
