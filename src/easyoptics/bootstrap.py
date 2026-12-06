"""Composition root: wires ports to their adapters (see docs/ARCHITECTURE.md).

Configuration is read from the environment only (SEC-010).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass

import uvicorn

from easyoptics.presentation.api import create_app

# SEC-001 and T-01: the API listens only on the local machine. This is not
# configurable on purpose; the deployment ADR of F9 decides if that changes.
API_HOST = "127.0.0.1"
API_PORT_VAR = "EASYOPTICS_API_PORT"
DEFAULT_API_PORT = 8000


@dataclass(frozen=True)
class ApiSettings:
    """Where the API listens."""

    host: str
    port: int


def load_api_settings(environ: Mapping[str, str] = os.environ) -> ApiSettings:
    """Read the API settings from the environment."""
    raw_port = environ.get(API_PORT_VAR, "").strip()
    if not raw_port:
        return ApiSettings(host=API_HOST, port=DEFAULT_API_PORT)
    try:
        port = int(raw_port)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise SystemExit(
            f"{API_PORT_VAR} must be a port number between 1 and 65535, "
            f"not {raw_port!r}."
        )
    return ApiSettings(host=API_HOST, port=port)


def api_server_config(settings: ApiSettings) -> uvicorn.Config:
    """Build the server configuration for the API."""
    return uvicorn.Config(create_app(), host=settings.host, port=settings.port)


def serve_api() -> None:
    """Run the API: the `easyoptics-api` command."""
    uvicorn.Server(api_server_config(load_api_settings())).run()
