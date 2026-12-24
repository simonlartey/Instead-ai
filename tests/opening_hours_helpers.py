"""Write opening hours the way that Google sends them."""

from datetime import datetime, timedelta


def _point(moment, **more):
    return {
        "day": (moment.weekday() + 1) % 7,
        "hour": moment.hour,
        "minute": moment.minute,
        **more,
    }


def _date(moment):
    return {
        "date": {
            "year": moment.year,
            "month": moment.month,
            "day": moment.day,
        }
    }


def dated(*spans):
    """Take spans such as ("2026-12-24 08:00", "2026-12-25 02:00")."""

    return {
        "periods": [
            {
                "open": _point(opens, **_date(opens)),
                "close": _point(closes, **_date(closes)),
            }
            for opens, closes in (
                map(datetime.fromisoformat, span) for span in spans
            )
        ]
    }


def every_day(first, opens, closes):
    """Return a week of dated hours. Hours above 24 are the next day."""

    start = datetime.fromisoformat(first)

    return dated(
        *(
            tuple(
                (start + timedelta(days=day, hours=hour)).isoformat()
                for hour in (opens, closes)
            )
            for day in range(7)
        )
    )


def weekly(*spans):
    """Take spans of (day, hour, day, hour), where Sunday is 0."""

    return {
        "periods": [
            {
                "open": {"day": day, "hour": hour, "minute": 0},
                "close": {"day": last_day, "hour": last, "minute": 0},
            }
            for day, hour, last_day, last in spans
        ]
    }


ALWAYS = {"periods": [{"open": {"day": 0, "hour": 0, "minute": 0}}]}
CLOSED_WEEK = {
    "openNow": False,
    "weekdayDescriptions": [
        f"{day}: Closed"
        for day in (
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
            "Monday",
            "Tuesday",
            "Wednesday",
        )
    ],
}
