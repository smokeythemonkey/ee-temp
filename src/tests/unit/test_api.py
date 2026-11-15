async def test_healthz_returns_ok(client):
    assert (await client.get("healthz")).status_code == 200
