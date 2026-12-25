"""Take one need from a request to the counter, in a running demo.

    python infra/offer_story.py [address]

Three invented people do it: Cleo asks for something, Ada owns the
Invented Noodle Bar, and Ben works there. The demo needs invented demand
first. See docs/walkthrough-offers.md. It is safe to run again.
"""

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar


ADDRESS = (sys.argv[1:] or ["http://localhost:8000"])[0].rstrip("/")
# The messenger looks for new jobs every two seconds.
LONGEST_WAIT = 30


class Person:
    """Somebody with an own browser, signed in as an invented person."""

    def __init__(self, name):
        self.browser = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar())
        )
        page = self._send("GET", "/login").decode()
        person = re.search(
            rf'name="person"\s+value="(\d+)"\s*>Continue as {name}',
            page,
        )
        check(f"{name} is one of the invented people", person is not None)
        self._send(
            "POST",
            "/demo/sign-in",
            urllib.parse.urlencode({"person": person[1]}).encode(),
            "application/x-www-form-urlencoded",
        )

    def ask(self, method, path, data=None):
        """Return the status and the answer of the API."""

        try:
            body = self._send(
                method,
                f"/api/v1{path}",
                None if data is None else json.dumps(data).encode(),
            )
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

        return 200, json.loads(body)

    def get(self, path):
        return self.expect(200, "GET", path)

    def expect(self, status, method, path, data=None):
        found, answer = self.ask(method, path, data)

        if found != status:
            check(f"{method} {path} gives {status}, not {found}", False)

        return answer

    def _send(self, method, path, data=None, kind="application/json"):
        request = urllib.request.Request(
            ADDRESS + path,
            data=data,
            headers={"Content-Type": kind},
            method=method,
        )

        with self.browser.open(request, timeout=20) as response:
            return response.read()


def check(name, passed):
    print(f"{'ok' if passed else 'FAILED'}: {name}")

    if not passed:
        sys.exit(1)


def at_once(calls):
    """Send all of them at the same moment."""

    with ThreadPoolExecutor(len(calls)) as pool:
        return [
            job.result() for job in [pool.submit(*call) for call in calls]
        ]


def wait_for(look):
    end = time.monotonic() + LONGEST_WAIT

    while not (found := look()) and time.monotonic() < end:
        time.sleep(0.5)

    return found


def tell():
    ada, ben, cleo = Person("Ada"), Person("Ben"), Person("Cleo")

    # 1. A need.
    area = cleo.get("/communities")["communities"][0]
    wish = cleo.expect(
        200,
        "POST",
        "/needs",
        {
            "community_id": area["id"],
            "category": "meals",
            "budget_cents": 1000,
            "time_window": "late_night",
            "needs": [],
        },
    )["request"]
    cleo.expect(200, "PUT", "/me/messages/agreement", {"allowed": True})
    check("Cleo asks for a late meal and wants messages", True)

    # 2. The owner sees it, together with everybody else who asked.
    shop = next(
        item
        for item in ada.get("/me/businesses")["businesses"]
        if item["name"] == "Invented Noodle Bar"
    )
    home = f"/businesses/{shop['id']}"
    needs = ada.get(f"{home}/opportunities")["opportunities"]
    need = next(
        (
            item
            for item in needs
            if item["need"]["category"] == "meals"
            and item["need"]["time_window"] == "late_night"
        ),
        None,
    )
    check("Ada sees that late meals are missing", need is not None)

    # 3. She writes an offer.
    page = ada.get(f"{home}/offers")
    draft = {
        "opportunity_id": need["id"],
        "request_id": str(uuid.uuid4()),
        "location_id": page["location_ids"][0],
        "title": "Late-night noodles for $10",
        "details": "A bowl of noodles and a hot tea, made after 10 PM.",
        "price_cents": 1000,
        "capacity": 3,
        "interest_goal": None,
        "runs_days": 14,
    }
    created, offer = ada.ask("POST", f"{home}/offers", draft)
    _, again = ada.ask("POST", f"{home}/offers", draft)
    offer = offer["offer"]
    check(
        "Ada writes an offer, and a repeated click adds no second one",
        created == 200 and again["offer"]["id"] == offer["id"],
    )

    for action in ("submit", "publish"):
        offer = ada.expect(
            200,
            "POST",
            f"{home}/offers/{offer['id']}/actions",
            {"action": action, "version": offer["version"]},
        )["offer"]

    check("Ada publishes it", offer["state"] == "published")
    refused, _ = ben.ask("GET", f"{home}/offers")
    check("Ben can't open the offers, only take codes", refused == 404)

    # 4. The messenger tells the people who asked.
    told = wait_for(
        lambda: [
            message
            for message in cleo.get("/me/messages")["messages"]
            if message["offer_id"] == offer["id"]
        ]
    )
    check("Cleo gets one message about it", len(told) == 1)

    # 5. A place.
    claims = at_once(
        [
            (
                cleo.ask,
                "POST",
                f"/me/offers/{offer['id']}/claims",
                {"request_id": str(uuid.uuid4())},
            )
            for _ in range(5)
        ]
    )
    [seen] = [
        item
        for item in ada.get(f"{home}/offers")["offers"]
        if item["id"] == offer["id"]
    ]
    check(
        "Cleo clicks five times at once and has one place",
        {status for status, _ in claims} == {200}
        and len({answer["claim"]["id"] for _, answer in claims}) == 1
        and seen["places_taken"] == 1,
    )

    # 6. The counter.
    claim = claims[0][1]["claim"]
    code = cleo.expect(200, "POST", f"/me/claims/{claim['id']}/code")["code"]
    other = next(
        item
        for item in ada.get("/me/businesses")["businesses"]
        if item["id"] != shop["id"]
    )

    def take(person, business_id):
        return person.ask(
            "POST",
            f"/businesses/{business_id}/redemptions",
            {"code": code, "request_id": str(uuid.uuid4())},
        )[0]

    check(
        "another business can't take the code", take(ada, other["id"]) == 404
    )
    taken = at_once([(take, ben, shop["id"]), (take, ada, shop["id"])])
    check(
        "Ben and Ada take the code at once, and it works for one",
        sorted(taken) == [200, 409],
    )

    # 7. What came of it.
    results = ada.get(f"{home}/offers/{offer['id']}/results")
    check(
        "Ada sees that one person claimed it and came",
        (results["claimed"], results["came"]) == (1, 1),
    )
    check(
        "she does not see how few people were told",
        results["told_at_least"] is None,
    )

    # 8. Cleo changes her mind about messages.
    cleo.expect(200, "PUT", "/me/messages/agreement", {"allowed": False})
    check(
        "Cleo turns messages off, and hers are gone",
        cleo.get("/me/messages")["messages"] == [],
    )

    # So that the next run starts in the same way.
    cleo.expect(200, "POST", f"/me/needs/{wish['id']}/cancel")
    ada.expect(
        200,
        "POST",
        f"{home}/offers/{offer['id']}/actions",
        {"action": "end", "version": offer["version"]},
    )


if __name__ == "__main__":
    try:
        tell()
    except (urllib.error.URLError, OSError) as error:
        check(f"the demo answers ({error})", False)
