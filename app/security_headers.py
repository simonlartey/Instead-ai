"""Tells browsers what a page may load, and refuses very large requests.

If somebody ever gets their own text into a page as code, the browser
does not run it. See docs/adr/0028-security-headers.md.
"""

import secrets

from flask import Flask, Response, g, jsonify, request
from flask.typing import ResponseReturnValue


# The largest thing that anybody sends is a full list of saved places,
# with about 26 KB.
MAX_REQUEST_BYTES = 64 * 1024

_EVERYWHERE = {
    "default-src": "'self'",
    "script-src": "'self'",
    "style-src": "'self'",
    # Small pictures in the built portal are part of its files.
    "img-src": "'self' data:",
    "connect-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'none'",
    "form-action": "'self'",
    "frame-ancestors": "'none'",
}

# Photos of places are sent on to Google's own address.
_PHOTOS = {"img-src": "'self' data: https://*.googleusercontent.com"}

_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    # For browsers that don't know frame-ancestors.
    "X-Frame-Options": "DENY",
    # Google checks for which site the key of the map is used.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": (
        "geolocation=(self), camera=(), microphone=(), payment=(), usb=()"
    ),
}


def set_up_security_headers(app: Flask) -> None:
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES
    app.before_request(_refuse_large_requests)
    app.after_request(_add_headers)
    app.register_error_handler(413, _answer_too_large)


def allow_photos() -> None:
    """Let this page show photos of places."""

    g.page_policy = _EVERYWHERE | _PHOTOS


def allow_google_maps() -> str:
    """
    Let this page load Google Maps, and return the word for its scripts.

    Google lists what the map needs:
    https://developers.google.com/maps/documentation/javascript/content-security-policy
    Only scripts with the word run, and what they load themselves. It is
    new for each answer, so nobody can know it before.
    """

    word = secrets.token_urlsafe(16)
    google = "https://*.googleapis.com https://*.gstatic.com"
    g.page_policy = _EVERYWHERE | {
        "script-src": (
            f"'nonce-{word}' 'strict-dynamic' 'unsafe-eval' https: blob:"
        ),
        "style-src": "'self' 'unsafe-inline' https://fonts.googleapis.com",
        "img-src": (
            f"{_PHOTOS['img-src']} {google} https://*.google.com"
        ),
        "connect-src": (
            f"'self' {google} https://*.google.com data: blob:"
        ),
        "font-src": "'self' https://fonts.gstatic.com",
        "frame-src": "https://*.google.com",
        "worker-src": "blob:",
    }

    return word


def _refuse_large_requests() -> ResponseReturnValue | None:
    # Before anything reads it. Without a length, reading stops there.
    if (request.content_length or 0) > MAX_REQUEST_BYTES:
        return _answer_too_large(None)

    return None


def _answer_too_large(_: object) -> ResponseReturnValue:
    return jsonify(
        {
            "error": {
                "code": "request_too_large",
                "message": "This is too large to send.",
            }
        }
    ), 413


def _add_headers(response: Response) -> Response:
    policy = g.get("page_policy", _EVERYWHERE)
    response.headers["Content-Security-Policy"] = "; ".join(
        f"{name} {value}" for name, value in policy.items()
    )

    for name, value in _HEADERS.items():
        response.headers[name] = value

    # Only over HTTPS, so that a copy on this computer keeps working.
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"

    return response
