"""What browsers may load, and how much anybody may send."""

import re
from pathlib import Path

import pytest

from app.schemas.saved_place import MAX_SAVED_PLACES
from app.security_headers import MAX_REQUEST_BYTES


ROOT = Path(__file__).parents[1]


def policy(response):
    return {
        name: values
        for name, *values in map(
            str.split,
            response.headers["Content-Security-Policy"].split(";"),
        )
    }


@pytest.mark.parametrize(
    "path",
    (
        "/", "/login", "/privacy", "/terms", "/dashboard", "/business",
        "/health/live", "/metrics", "/static/css/dashboard.css", "/nothing",
        "/api/v1/me/offers", "/login/google/authorized",
    ),
)
def test_every_answer_has_them(signed_in_client, path):
    response = signed_in_client.get(path)
    rules = policy(response)

    assert rules["script-src"] == ["'self'"]
    assert rules["style-src"] == ["'self'"]
    assert rules["object-src"] == rules["base-uri"] == ["'none'"]
    assert rules["frame-ancestors"] == ["'none'"]
    assert rules["form-action"] == ["'self'"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "geolocation=(self)" in response.headers["Permissions-Policy"]
    assert "Strict-Transport-Security" not in response.headers


def test_only_https_is_remembered(client):
    response = client.get("/", base_url="https://instead.example")

    assert response.headers["Strict-Transport-Security"]


def test_only_the_dashboard_shows_photos_of_google(signed_in_client):
    photos = "https://*.googleusercontent.com"

    assert photos in policy(signed_in_client.get("/dashboard"))["img-src"]
    assert photos not in policy(signed_in_client.get("/"))["img-src"]


def test_the_map_gets_a_new_word_each_time(app, signed_in_client):
    app.config["MAPS_JAVASCRIPT_API_KEY"] = "invented"
    words = set()

    for _ in range(2):
        response = signed_in_client.get("/dashboard")
        [word] = re.findall(
            r"'nonce-([\w-]{20,})'",
            response.headers["Content-Security-Policy"],
        )
        words.add(word)
        scripts = re.findall(r"<script[^>]*>", response.text)
        # All of them, or a part of the page would stop working.
        assert len(scripts) >= 7
        assert all(f'nonce="{word}"' in script for script in scripts)
        assert "'unsafe-inline'" not in policy(response)["script-src"]

    assert len(words) == 2
    # Other pages stay strict.
    assert policy(signed_in_client.get("/"))["script-src"] == ["'self'"]


def test_no_page_has_code_that_the_browser_refuses():
    pages = [
        *ROOT.glob("app/templates/*.html"), ROOT / "portal/index.html"
    ]
    assert len(pages) > 8

    for page in pages:
        text = page.read_text()
        scripts = re.findall(r"<script\b(.*?)>(.*?)</script>", text, re.S)
        assert all(
            "src=" in head and not body.strip() for head, body in scripts
        ), page
        assert not re.search(r"<style\b|\sstyle=|\son[a-z]+=", text), page


# Large requests


def test_too_much_is_refused_before_it_is_read(signed_in_client):
    response = signed_in_client.post(
        "/api/v1/search", data=b"x" * (MAX_REQUEST_BYTES + 1),
        content_type="application/json",
    )

    assert response.status_code == 413
    assert response.json["error"]["code"] == "request_too_large"
    assert response.headers["Content-Security-Policy"]


def test_the_largest_list_of_places_fits(signed_in_client):
    response = signed_in_client.post(
        "/api/v1/saved-places",
        json={
            "place_ids": [
                f"{number:0>255}" for number in range(MAX_SAVED_PLACES)
            ]
        },
    )

    assert int(response.request.headers["Content-Length"]) > 25_000
    assert response.status_code == 200
