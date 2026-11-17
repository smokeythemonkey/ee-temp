import time
from dataclasses import dataclass

import httpx2 as httpx

API_BASE_URL = "https://api.github.com"
API_VERSION = "2022-11-28"
PER_PAGE = 100


class GithubError(Exception):
    """Base exception class for upstream github failures"""


class GithubUserNotFound(GithubError):
    pass


class GithubRateLimited(GithubError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"github rate limit exceeded, retry after {retry_after}s")
        self.retry_after = retry_after


class GithubUnavailable(GithubError):
    pass


@dataclass(frozen=True)
class GistFile:
    filename: str
    raw_url: str | None


@dataclass(frozen=True)
class Gist:
    id: str
    description: str | None
    html_url: str
    public: bool
    created_at: str
    files: list[GistFile]


class GithubClient:
    def __init__(
        self,
        token: str | None = None,
        timeout: httpx.Timeout | None = None,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": "github-gists/1.0",
        }

        if token:
            headers["Authorization"] = f"Bearer {token}"

        self._client = httpx.AsyncClient(
            base_url=API_BASE_URL,
            headers=headers,
            timeout=timeout or httpx.Timeout(timeout=10.0, connect=5.0),
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def get_user_gists(self, username: str) -> list[Gist]:
        try:
            response = await self._client.get(
                f"/users/{username}/gists",
                params={"per_page": PER_PAGE},
            )

        except httpx.TimeoutException as error:
            raise GithubUnavailable("github timed out") from error
        except httpx.HTTPError as error:
            raise GithubUnavailable(f"github request failed: {error}") from error

        if response.status_code in (400, 404):
            raise GithubUserNotFound(username)
        if response.status_code in (403, 429) and self._is_rate_limited(response):
            raise GithubRateLimited(self._retry_after(response))
        if response.status_code >= 400:
            raise GithubUnavailable(f"github returned {response.status_code}")

        return [self._to_gist(item) for item in response.json()]

    @staticmethod
    def _is_rate_limited(response: httpx.Response) -> bool:
        # Primary limit: x-ratelimit-remaining hits 0 (see rate-limits doc, §2).
        if response.headers.get("x-ratelimit-remaining") == "0":
            return True
        # Secondary limits signal via Retry-After (see best-practices doc, §2).
        return "retry-after" in response.headers

    @staticmethod
    def _retry_after(response: httpx.Response) -> int:
        raw = response.headers.get("retry-after")
        if raw is not None and raw.isdigit():
            return max(1, int(raw))
        reset = response.headers.get("x-ratelimit-reset")
        if reset and reset.isdigit():
            return max(1, int(reset) - int(time.time()))
        return 60

    @staticmethod
    def _to_gist(item: dict) -> Gist:
        files = [
            GistFile(filename=name, raw_url=metadata.get("raw_url"))
            for name, metadata in item.get("files", {}).items()
        ]

        return Gist(
            id=str(item["id"]),
            description=item.get("description"),
            html_url=item["html_url"],
            public=item.get("public", False),
            created_at=item["created_at"],
            files=files,
        )
