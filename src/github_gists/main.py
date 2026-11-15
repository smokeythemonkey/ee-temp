from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="Github Gists API", version="0.1.0")

    @app.get("/healthz", status_code=200, tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
