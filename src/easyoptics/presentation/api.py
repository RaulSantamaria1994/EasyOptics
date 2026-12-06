"""HTTP API. For now it only has a health endpoint (HU-001-04)."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Build the API.

    The OpenAPI schema is not served, which also turns off /docs and /redoc, so
    the health endpoint is the only route until the real ones (features 004 and
    005).
    """
    app = FastAPI(title="EasyOptics", openapi_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the API is up. It does not check the database."""
        return {"status": "ok"}

    return app
