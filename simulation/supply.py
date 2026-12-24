"""The shops of the towns."""

from random import Random
from typing import Any

from app.demand.choices import Category
from simulation.chance import make_chance
from simulation.profiles import MINIMUM_GROUP, Profile
from simulation.stories import CASES, TOWNS, Shop, Town


METERS_PER_DEGREE = 111_195

_FIRST_WORDS = (
    "Amber", "Birch", "Cobalt", "Dapple", "Ember", "Fable", "Garnet",
    "Hazel", "Indigo", "Juniper", "Kestrel", "Lantern", "Marble", "Nutmeg",
    "Opal", "Pebble", "Quartz", "Russet", "Saffron", "Tansy", "Umber",
    "Velvet", "Willow", "Zephyr",
)  # fmt: skip
_SECOND_WORDS = (
    "Anchor", "Badger", "Comet", "Drum", "Falcon", "Gate", "Heron", "Kite",
    "Ladder", "Moth", "Otter", "Pocket", "Raven", "Sail", "Teapot", "Wheel",
)  # fmt: skip
_KINDS = {
    Category.MEALS: "Kitchen",
    Category.COFFEE: "Coffee",
    Category.GROCERIES: "Grocery",
    Category.SHOPPING: "Supplies",
    Category.PERSONAL_CARE: "Nails",
    Category.REPAIRS: "Workshop",
    Category.STUDY_SPACE: "Reading Room",
    Category.SPORTS: "Sports Hall",
    Category.ENTERTAINMENT: "Cinema",
}


def make_towns(base: tuple, profile: Profile) -> list[dict[str, Any]]:
    towns = []

    for town in TOWNS.values():
        chance = make_chance(*base, "town", town.key)
        names = [
            f"{first} {second}"
            for first in _FIRST_WORDS
            for second in _SECOND_WORDS
        ]
        chance.shuffle(names)
        businesses = [
            _make_business(chance, town, names.pop(), case.category, shop)
            for case in CASES
            if case.town == town.key
            for shop in case.shops
            for _ in range(profile.copies)
        ]
        towns.append(
            {
                "key": town.key,
                "name": town.name,
                "latitude": town.latitude,
                "longitude": town.longitude,
                "radius_km": 15,
                "time_zone": "America/New_York",
                "minimum_group_size": MINIMUM_GROUP,
                # By name, so that the order says nothing.
                "businesses": sorted(
                    businesses, key=lambda business: business["name"]
                ),
            }
        )

    return towns


def _make_business(
    chance: Random, town: Town, name: str, category: Category, shop: Shop
) -> dict:
    north, east = (
        meters + chance.randrange(-150, 151) for meters in shop.place
    )

    return {
        "name": f"{name} {_KINDS[category]} (invented)",
        "latitude": round(town.latitude + north / METERS_PER_DEGREE, 6),
        "longitude": round(town.longitude + east / town.longitude_meters, 6),
        "hours_days_ago": _age(chance, shop.hours_days_ago),
        "hours": [
            {"weekday": weekday, "opens": opens, "closes": closes}
            for weekdays, opens, closes in shop.hours
            for weekday in weekdays
        ],
        "offer": {
            "category": category,
            "price_cents": shop.price_cents,
            "needs_met": sorted(shop.met),
            "needs_not_met": sorted(shop.not_met),
            "is_available": shop.is_available,
            "confirmed_days_ago": _age(chance, shop.confirmed_days_ago),
        },
    }


def _age(chance: Random, days: int | None) -> int | None:
    return None if days is None else days + chance.randrange(-7, 8)
