import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from github_gists.github import (
    GithubClient,
    GithubError,
    GithubRateLimited,
    GithubUnavailable,
    GithubUserNotFound,
)


class GistFileResponse(BaseModel):
    filename: str
    raw_url: str | None


class GistResponse(BaseModel):
    id: str
    description: str | None
    html_url: str
    public: bool
    created_at: str
    files: list[GistFileResponse]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    app.state.github_client = GithubClient(token=os.environ.get("GITHUB_TOKEN"))
    try:
        yield
    finally:
        await app.state.github_client.close()


def create_app() -> FastAPI:
    app = FastAPI(title="github-gists", version="0.1.0", lifespan=lifespan)

    @app.get("/healthz", status_code=200, tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/{username}", response_model=list[GistResponse], tags=["gists"])
    async def get_user_gists(request: Request, username: str) -> list[GistResponse]:
        client: GithubClient = request.app.state.github_client
        try:
            gists = await client.get_user_gists(username)
        except GithubUserNotFound as error:
            raise HTTPException(
                status_code=404, detail=f"user not found: {username}"
            ) from error
        except GithubRateLimited as error:
            raise HTTPException(
                status_code=429,
                detail=str(error),
                headers={"Retry-After": str(error.retry_after)},
            ) from error
        except GithubUnavailable as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        except GithubError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        return [
            GistResponse(
                id=gist.id,
                description=gist.description,
                html_url=gist.html_url,
                public=gist.public,
                created_at=gist.created_at,
                files=[
                    GistFileResponse(filename=f.filename, raw_url=f.raw_url)
                    for f in gist.files
                ],
            )
            for gist in gists
        ]

    return app


app = create_app()
