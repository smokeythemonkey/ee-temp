import httpx2 as httpx
import pytest

from github_gists.github import (
    API_BASE_URL,
    API_VERSION,
    Gist,
    GithubClient,
    GithubError,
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
