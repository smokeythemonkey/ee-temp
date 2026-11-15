from asgi_lifespan import LifespanManager
from httpx2 import ASGITransport, AsyncClient
from pytest import fixture

from github_gists.main import create_app


@fixture
async def client():
    app = create_app()
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c
