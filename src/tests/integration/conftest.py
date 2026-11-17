import subprocess
import time

import httpx2 as httpx
import pytest

BASE_URL = "http://localhost:8080"
IMAGE = "github-gists:latest"
CONTAINER = "github-gists-test"


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True)


def _is_running() -> bool:
    result = subprocess.run(
        ["docker", "ps", "--filter", f"name=^{CONTAINER}$", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() == CONTAINER


def _ensure_image() -> None:
    subprocess.run(
        ["docker", "build", "-t", IMAGE, "."],
        check=True,
    )


def _wait_until_healthy(timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    with httpx.Client(base_url=BASE_URL) as probe:
        while time.monotonic() < deadline:
            try:
                if probe.get("/healthz").status_code == 200:
                    return
            except httpx.TransportError:
                pass
            time.sleep(0.5)
    raise RuntimeError(f"container {CONTAINER} did not become healthy on {BASE_URL}")


@pytest.fixture(scope="session", autouse=True)
def docker_container():
    _ensure_image()
    if not _is_running():
        _run(
            "run",
            "--rm",
            "--name",
            CONTAINER,
            "-p",
            "8080:8080",
            "-d",
            IMAGE,
        )
    _wait_until_healthy()
    yield
    subprocess.run(["docker", "stop", CONTAINER], capture_output=True, text=True)


@pytest.fixture
async def client():
    async with httpx.AsyncClient(base_url=BASE_URL) as c:
        yield c
