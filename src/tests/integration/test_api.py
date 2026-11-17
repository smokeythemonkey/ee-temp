async def test_healthz_endpoint_reports_service_healthy(client):
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_username_endpoint_returns_octocats_public_gists(client):
    response = await client.get("/octocat")
    assert response.status_code == 200
    gists = response.json()
    assert isinstance(gists, list)
    assert len(gists) > 0
    for gist in gists:
        assert gist["html_url"].startswith("https://gist.github.com/octocat/")
        assert gist["public"] is True
        assert isinstance(gist["id"], str)
        assert isinstance(gist["created_at"], str)
        assert isinstance(gist["files"], list)
        for gist_file in gist["files"]:
            assert isinstance(gist_file["filename"], str)
            assert gist_file["raw_url"] is None or gist_file["raw_url"].startswith(
                "https://"
            )


async def test_username_endpoint_returns_all_gists_for_user_with_many(client):
    response = await client.get("/defunkt")
    assert response.status_code == 200
    gists = response.json()
    assert len(gists) > 1
    gist = gists[0]
    assert gist["html_url"].startswith("https://gist.github.com/defunkt/")
    assert gist["public"] is True
    assert gist["files"], "expected at least one file in the gist"
    filenames = {gist_file["filename"] for gist_file in gist["files"]}
    assert all(isinstance(name, str) and name for name in filenames)


async def test_username_endpoint_returns_404_for_unknown_user(client):
    response = await client.get("/this-user-should-not-exist-9f8e7d6c5b")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()
