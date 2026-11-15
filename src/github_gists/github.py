from dataclasses import dataclass

import httpx2 as httpx

API_BASE_URL = "https://api.github.com"
API_VERSION = "2026-02-10"
PER_PAGE = 100


class GithubError(Exception):
    """Base exception class for upstream github failures"""


@dataclass(frozen=True)
class GistFile:
    filename: str
    raw_url: str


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
            "User-Agent": "gists-api/1.0",
        }

        if token:
            headers["Authorization"] = f"Bearer {token}"

        self._client = httpx.AsyncClient(
            base_url=API_BASE_URL,
            headers=headers,
            timeout=timeout or httpx.Timeout(timeout=10.0, connect=5.0),
        )

    async def get_user_gists(self, username: str) -> list[Gist]:
        response = await self._client.get(
            f"/users/{username}/gists",
            params={"per_page": PER_PAGE},
        )
        if response.status_code != 200:
            raise GithubError(
                f"GitHub API returned {response.status_code} for user '{username}'"
            )
        return [self._to_gist(item) for item in response.json()]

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
