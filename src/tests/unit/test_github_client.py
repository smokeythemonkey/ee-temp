import time

import httpx2 as httpx
import pytest

from github_gists.github import (
    API_BASE_URL,
    API_VERSION,
    Gist,
    GithubClient,
    GithubError,
    GithubRateLimited,
    GithubUnavailable,
    GithubUserNotFound,
)


def make_gist_payload(**overrides) -> dict:
    payload = {
        "id": "abc123",
        "description": "a gist",
        "html_url": "https://gist.github.com/abc123",
        "public": True,
        "created_at": "2026-01-01T00:00:00Z",
        "files": {
            "main.py": {"raw_url": "https://gist.githubusercontent.com/raw/main.py"},
        },
    }
    payload.update(overrides)
    return payload


def build_client(handler, token: str | None = "secret") -> GithubClient:
    client = GithubClient(token=token)
    client._client = httpx.AsyncClient(
        base_url=API_BASE_URL,
        headers=client._client.headers,
        transport=httpx.MockTransport(handler),
    )
    return client


def respond_with_gists(request: httpx.Request) -> httpx.Response:
    assert request.url.path == "/users/octocat/gists"
    assert request.url.params["per_page"] == "100"
    return httpx.Response(200, json=[make_gist_payload()])


def capture_headers(seen: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.headers))
        return httpx.Response(200, json=[])

    return handler


def respond_empty(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=[])


def respond_not_found(request: httpx.Request) -> httpx.Response:
    return httpx.Response(404, json={"message": "Not Found"})


def respond_server_error(request: httpx.Request) -> httpx.Response:
    return httpx.Response(500, json={"message": "Server Error"})


def respond_rate_limited_primary(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        403,
        json={"message": "API rate limit exceeded"},
        headers={
            "x-ratelimit-remaining": "0",
            "x-ratelimit-reset": "1770000000",
        },
    )


def respond_rate_limited_secondary(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        429,
        json={"message": "You have exceeded a secondary rate limit"},
        headers={"retry-after": "30"},
    )


def respond_403_without_rate_limit_headers(request: httpx.Request) -> httpx.Response:
    return httpx.Response(403, json={"message": "Forbidden"})


async def test_get_user_gists_returns_parsed_gists():
    gists = await build_client(respond_with_gists).get_user_gists("octocat")

    assert len(gists) == 1
    gist = gists[0]
    assert isinstance(gist, Gist)
    assert gist.id == "abc123"
    assert gist.description == "a gist"
    assert gist.html_url == "https://gist.github.com/abc123"
    assert gist.public is True
    assert gist.created_at == "2026-01-01T00:00:00Z"
    assert gist.files[0].filename == "main.py"
    assert gist.files[0].raw_url == "https://gist.githubusercontent.com/raw/main.py"


async def test_get_user_gists_sends_auth_and_version_headers():
    seen: dict = {}
    await build_client(capture_headers(seen)).get_user_gists("octocat")

    assert seen["authorization"] == "Bearer secret"
    assert seen["x-github-api-version"] == API_VERSION
    assert seen["accept"] == "application/vnd.github+json"


async def test_get_user_gists_empty_list():
    assert await build_client(respond_empty).get_user_gists("octocat") == []


async def test_get_user_gists_raises_github_error_on_404():
    with pytest.raises(GithubError):
        await build_client(respond_not_found).get_user_gists("no-such-user")


async def test_get_user_gists_raises_github_error_on_500():
    with pytest.raises(GithubError):
        await build_client(respond_server_error).get_user_gists("octocat")


async def test_to_gist_handles_missing_optional_fields():
    item = make_gist_payload(description=None, public=False)
    del item["files"]

    gist = GithubClient._to_gist(item)

    assert gist.description is None
    assert gist.public is False
    assert gist.files == []


async def test_client_without_token_omits_authorization_header():
    seen: dict = {}
    client = build_client(capture_headers(seen), token=None)
    await client.get_user_gists("octocat")

    assert "authorization" not in seen


async def test_get_user_gists_raises_rate_limited_on_primary_limit():
    with pytest.raises(GithubRateLimited):
        await build_client(respond_rate_limited_primary).get_user_gists("octocat")


async def test_get_user_gists_raises_rate_limited_on_secondary_limit():
    with pytest.raises(GithubRateLimited) as exc_info:
        await build_client(respond_rate_limited_secondary).get_user_gists("octocat")

    assert exc_info.value.retry_after == 30


async def test_rate_limited_retry_after_falls_back_to_reset_header():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={
                "x-ratelimit-remaining": "0",
                "x-ratelimit-reset": str(int(time.time()) + 120),
            },
        )

    with pytest.raises(GithubRateLimited) as exc_info:
        await build_client(handler).get_user_gists("octocat")

    assert 119 <= exc_info.value.retry_after <= 120


async def test_rate_limited_retry_after_defaults_to_60():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, headers={"x-ratelimit-remaining": "0"})

    with pytest.raises(GithubRateLimited) as exc_info:
        await build_client(handler).get_user_gists("octocat")

    assert exc_info.value.retry_after == 60


async def test_403_without_rate_limit_headers_is_not_rate_limited():
    with pytest.raises(GithubUnavailable):
        await build_client(respond_403_without_rate_limit_headers).get_user_gists(
            "octocat"
        )


async def test_get_user_gists_raises_user_not_found_on_400():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"message": "Bad Request"})

    with pytest.raises(GithubUserNotFound):
        await build_client(handler).get_user_gists("bad-user")


async def test_get_user_gists_raises_unavailable_on_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(GithubUnavailable):
        await build_client(handler).get_user_gists("octocat")
