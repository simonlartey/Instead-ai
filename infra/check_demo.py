"""Check a running demo the way a visitor uses it.

    python infra/check_demo.py [address]
"""

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar


ADDRESS = (sys.argv[1:] or ["http://localhost:8000"])[0].rstrip("/")

browser = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(CookieJar())
)


def load(path, data=None, content_type="application/json"):
    request = urllib.request.Request(
        ADDRESS + path,
        data=data,
        headers={"Content-Type": content_type} if data else {},
    )

    with browser.open(request, timeout=20) as response:
        return response.geturl(), response.read().decode()


def check(name, passed):
    print(f"{'ok' if passed else 'FAILED'}: {name}")

    if not passed:
        sys.exit(1)


try:
    _, body = load("/health/ready")
    check("the app is ready", json.loads(body) == {"status": "ready"})

    _, page = load("/login")
    person = re.search(r'name="person"\s+value="(\d+)"', page)
    check("the login page offers an invented person", person is not None)
    check("the login page does not offer Google", "Google" not in page)

    address, page = load(
        "/demo/sign-in",
        urllib.parse.urlencode({"person": person[1]}).encode(),
        "application/x-www-form-urlencoded",
    )
    check(
        "an invented person can sign in",
        "/login" not in address,
    )
    # The first person owns a business and has not chosen a workspace yet.
    check(
        "an owner starts in the business portal",
        address.endswith("/business"),
    )

    _, page = load("/dashboard")
    check("the dashboard names the person", "@demo.invalid" in page)
    check("the dashboard links to the business portal", "/business" in page)

    _, portal = load("/business")
    script = re.search(r'src="(/static/portal/[^"]+)"', portal)
    check("the portal is built", script is not None)
    check("the portal can start", bool(load(script[1])[1]))

    _, body = load("/api/v1/me/businesses")
    businesses = json.loads(body)["businesses"]
    _, body = load(f"/api/v1/businesses/{businesses[0]['id']}/opportunities")
    check(
        "a member can read opportunities",
        json.loads(body)["status"] in ("ok", "not_enough_data"),
    )

    _, body = load(
        "/api/v1/search",
        json.dumps({"query": "barber"}).encode(),
    )
    names = [place["name"] for place in json.loads(body)["results"]]
    check(
        "a search finds invented places",
        bool(names) and all(name.startswith("Sample ") for name in names),
    )

    _, body = load("/api/v1/communities")
    areas = json.loads(body)["communities"]
    check(
        "requests are possible only in invented areas",
        bool(areas) and all(area["is_synthetic"] for area in areas),
    )

    request = urllib.request.Request(
        ADDRESS + "/api/v1/me/consents",
        data=b'{"demand_sharing": true}',
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    with browser.open(request, timeout=20) as response:
        check("a person can share demand", response.status == 200)

    # This search and the request below each save an event.
    _, body = load(
        "/api/v1/search",
        json.dumps(
            {
                "query": "coffee",
                "location": {
                    "latitude": areas[0]["latitude"],
                    "longitude": areas[0]["longitude"],
                },
            }
        ).encode(),
    )
    check("a search near an area works", "results" in json.loads(body))

    _, body = load(
        "/api/v1/needs",
        json.dumps(
            {"community_id": areas[0]["id"], "category": "meals"}
        ).encode(),
    )
    check(
        "a request can be saved",
        json.loads(body)["request"]["status"] == "open",
    )
except (urllib.error.URLError, OSError) as error:
    check(f"the demo answers ({error})", False)
