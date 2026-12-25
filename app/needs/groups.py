"""Keeps groups of similar sentences, each with a number that stays.

Sentences that are in a group stay there. Only new ones are placed, so
a run never changes what a number means. The center of a group is made
from the sentences that are left, so nothing of a deleted one stays.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert

from app.demand.choices import CATEGORY_LABELS, NEED_LABELS, Category, Need
from app.demand.models import Community, DemandEvent, NeedPhrase
from app.extensions import db
from app.needs.grouping import Group, Kind, Meaning, join_nearest
from app.needs.models import (
    NeedGroup,
    NeedGroupMember,
    NeedReading,
    NeedVector,
)
from app.needs.reading import Asks
from app.needs.rules import list_wanted_words
from app.needs.saving import METHOD, VECTOR_METHOD


# Raise the number when the same sentences would get other groups.
GROUP_METHOD = f"center-1, {METHOD}, {VECTOR_METHOD}"

WORDS_IN_A_NAME = 3

# Any number that no other code uses for a lock.
_LOCK = 5_201_303


def group_sentences() -> int:
    """
    Place the new sentences of every invented area.

    Return how many there were.
    """

    # One run at a time.
    db.session.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    db.session.execute(
        delete(NeedGroup).where(NeedGroup.method != GROUP_METHOD)
    )
    count = sum(
        _place_new_sentences(area_id)
        for area_id in db.session.scalars(
            select(Community.id)
            .where(Community.is_synthetic)
            .order_by(Community.id)
        ).all()
    )
    db.session.execute(
        delete(NeedGroup).where(
            ~exists().where(NeedGroupMember.group_id == NeedGroup.id)
        )
    )
    _name_groups()
    db.session.commit()

    return count


def list_groups() -> list[tuple[str, NeedGroup]]:
    """Return the area and the group, only for groups of enough people."""

    return [
        (row[0], row[1])
        for row in db.session.execute(
            select(Community.name, NeedGroup)
            .join(Community, Community.id == NeedGroup.community_id)
            .where(NeedGroup.people_at_least > 0)
            .order_by(
                Community.name, NeedGroup.people_at_least.desc(), NeedGroup.id
            )
        )
    ]


def describe_group(group: NeedGroup) -> str:
    """Name it by its own words, or by its values if it has none."""

    values = [
        CATEGORY_LABELS[Category(group.category)],
        *(NEED_LABELS[Need(need)] for need in group.needs),
    ]
    words = f": {', '.join(group.words)}" if group.words else ""

    return ", ".join(values) + words


def _place_new_sentences(area_id: int) -> int:
    rows = db.session.execute(
        select(
            NeedVector.event_id,
            NeedVector.vector,
            NeedReading.category,
            NeedReading.needs,
            NeedGroupMember.group_id,
        )
        .join(DemandEvent, DemandEvent.id == NeedVector.event_id)
        .join(NeedReading, NeedReading.event_id == NeedVector.event_id)
        .outerjoin(
            NeedGroupMember, NeedGroupMember.event_id == NeedVector.event_id
        )
        .where(
            DemandEvent.community_id == area_id,
            NeedVector.method == VECTOR_METHOD,
            NeedReading.method == METHOD,
            NeedReading.asks == Asks.SOMETHING,
        )
        .order_by(DemandEvent.occurred_at, DemandEvent.id)
    ).all()
    new = [row for row in rows if row.group_id is None]
    known: dict[int, Group] = {}

    for row in rows:
        if row.group_id is None:
            continue

        if row.group_id in known:
            known[row.group_id].add(row.vector)
        else:
            known[row.group_id] = Group.start(_to_meaning(row))

    ids = list(known)
    groups = list(known.values())
    places = join_nearest([_to_meaning(row) for row in new], groups)
    ids += _add_groups(area_id, groups[len(ids) :])

    if new:
        db.session.execute(
            insert(NeedGroupMember),
            [
                {"event_id": row.event_id, "group_id": ids[place]}
                for row, place in zip(new, places, strict=True)
            ],
        )

    return len(new)


def _to_meaning(row: Any) -> Meaning:
    needs = tuple(sorted(Need(need) for need in row.needs))

    return Meaning(Kind(Category(row.category), needs), row.vector)


def _add_groups(area_id: int, groups: Iterable[Group]) -> list[int]:
    added = [
        NeedGroup(
            community_id=area_id,
            method=GROUP_METHOD,
            category=group.kind.category,
            needs=list(group.kind.needs),
        )
        for group in groups
    ]
    db.session.add_all(added)
    db.session.flush()

    return [group.id for group in added]


def _name_groups() -> None:
    """Count the people of each group again, and choose its words."""

    sentences: dict[int, dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )

    for row in db.session.execute(
        select(
            NeedGroupMember.group_id, DemandEvent.person_code, NeedPhrase.text
        )
        .join(DemandEvent, DemandEvent.id == NeedGroupMember.event_id)
        .join(NeedPhrase, NeedPhrase.event_id == NeedGroupMember.event_id)
    ):
        sentences[row.group_id][row.person_code] |= list_wanted_words(row.text)

    for group, minimum in db.session.execute(
        select(NeedGroup, Community.minimum_group_size).join(
            Community, Community.id == NeedGroup.community_id
        )
    ).all():
        people = sentences[group.id]
        group.people_at_least = len(people) // minimum * minimum
        group.words = choose_words(list(people.values()), minimum)


def choose_words(people: Sequence[set[str]], minimum: int) -> list[str]:
    """
    Return the words that most people of a group use.

    Each is used by enough different people, so it is never the word of
    a single one.
    """

    counts = Counter(word for words in people for word in words)
    enough = [word for word, count in counts.items() if count >= minimum]

    return sorted(enough, key=lambda word: (-counts[word], word))[
        :WORDS_IN_A_NAME
    ]
