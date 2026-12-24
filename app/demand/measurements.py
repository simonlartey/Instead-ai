"""Tells the events service about finished searches.

This is only for people who share, and it never makes a search slower
or stops one. An event that can't be sent soon is missed and counted.
"""

import atexit
import logging
import queue
import threading
import time
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from uuid import uuid4

import requests
from flask import current_app, g
from sqlalchemy.exc import SQLAlchemyError

from app.demand.choices import CURRENCY, describe_search
from app.demand.consent import find_consent
from app.demand.events import SCHEMA_VERSION, person_code
from app.demand.models import Community, EventSource, EventType
from app.demand.requests import list_communities
from app.extensions import db
from app.models.search_intent import SearchIntent
from app.models.user import User
from app.schemas.search import SearchLocation


logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371
PATH = "/internal/events"


class MeasurementSender:
    """Send events from one background thread."""

    def __init__(
        self,
        address: str,
        secret: str,
        *,
        timeout: float = 1,
        room: int = 100,
    ) -> None:
        self.missed = 0
        self._url = address.rstrip("/") + PATH
        self._timeout = timeout
        self._waiting: queue.Queue = queue.Queue(maxsize=room)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._session = requests.Session()
        # Without this, a proxy from the environment could see the secret.
        self._session.trust_env = False
        self._session.headers["Authorization"] = f"Bearer {secret}"

    def send(self, event: dict, request_id: str) -> None:
        """Hand the event over and return at once."""

        try:
            self._waiting.put_nowait((event, request_id))
        except queue.Full:
            self._count_missed("too many wait")
            return

        # Started here, because threads don't survive a server's fork.
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run, name="measurements", daemon=True
                )
                self._thread.start()
                atexit.register(self.close)

    def close(self, patience: float = 2) -> None:
        """Give waiting events a moment, then count the rest as missed."""

        end = time.monotonic() + patience

        while self._waiting.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.02)

        if left := self._waiting.unfinished_tasks:
            self._count_missed("the app stopped", left)

    def _run(self) -> None:
        while True:
            event, request_id = self._waiting.get()

            try:
                self._post(event, request_id)
            finally:
                self._waiting.task_done()

    def _post(self, event: dict, request_id: str) -> None:
        try:
            response = self._session.post(
                self._url,
                json=event,
                headers={"X-Request-ID": request_id},
                timeout=self._timeout,
                allow_redirects=False,
            )
        except requests.RequestException as error:
            self._count_missed(type(error).__name__, request_id=request_id)
            return

        if response.status_code not in (200, 201):
            self._count_missed(
                f"status {response.status_code}", request_id=request_id
            )

    def _count_missed(
        self,
        reason: str,
        count: int = 1,
        request_id: str | None = None,
    ) -> None:
        with self._lock:
            self.missed += count
            total = self.missed

        fields = {"reason": reason, "missed": count, "missed_total": total}

        if request_id is not None:
            fields["request_id"] = request_id

        logger.warning(
            "A finished search was not counted.", extra={"fields": fields}
        )


def record_finished_search(
    user: User,
    intent: SearchIntent,
    location: SearchLocation | None,
) -> None:
    """
    Count a finished search in local demand if the person shares.

    A search near a named place is left out, because it can be about
    another area than the chosen location.
    """

    sender = current_app.extensions.get("measurement_sender")

    if sender is None or location is None or intent.near_place:
        return

    try:
        consent = find_consent(user.id)

        if consent is None:
            return

        community = find_community(user, location)

        if community is None:
            return

        event = {
            "id": str(uuid4()),
            "schema_version": SCHEMA_VERSION,
            "event_type": EventType.SEARCH_COMPLETED,
            "source": EventSource.APP,
            "community_id": community.id,
            "person_code": person_code(consent.id),
            "budget_cents": None,
            "currency": CURRENCY,
            "outcome": None,
            "occurred_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ"
            ),
            **describe_search(intent),
        }
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception("A finished search was not counted.")
        return

    sender.send(event, g.request_id)


def find_community(user: User, location: SearchLocation) -> Community | None:
    """Return the nearest area around the location, as the page does."""

    near = [
        (distance, community)
        for community in list_communities(user)
        if (distance := _kilometers_between(location, community))
        <= community.radius_km
    ]

    return min(near, key=lambda item: item[0])[1] if near else None


def _kilometers_between(start: SearchLocation, end: Community) -> float:
    latitude = radians(end.latitude - start.latitude) / 2
    longitude = radians(end.longitude - start.longitude) / 2
    value = sin(latitude) ** 2 + (
        cos(radians(start.latitude))
        * cos(radians(end.latitude))
        * sin(longitude) ** 2
    )

    return 2 * EARTH_RADIUS_KM * asin(sqrt(value))
