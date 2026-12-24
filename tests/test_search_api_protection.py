import pytest


SEARCH = {"query": "Quiet cafe near campus"}


@pytest.mark.parametrize(
    ("method", "path"),
    (
        ("post", "/api/v1/search"),
        ("get", "/api/v1/search/example"),
        ("post", "/api/v1/search/example/continue"),
        ("post", "/api/v1/discovery"),
        ("get", "/api/v1/place-photo"),
    ),
)
def test_search_endpoints_require_sign_in(client, method, path):
    response = getattr(client, method)(path)

    assert response.status_code == 401
    assert (
        response.get_json()["error"]["code"]
        == "authentication_required"
    )


def test_signed_out_search_does_not_call_provider(app, client):
    class FailingProvider:
        def search(self, **kwargs):
            raise AssertionError("Provider must not be called.")

    app.extensions["places_provider"] = FailingProvider()

    assert (
        client.post("/api/v1/search", json=SEARCH).status_code
        == 401
    )
