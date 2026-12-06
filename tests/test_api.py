import threading
import time
from collections.abc import Iterator

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient
from starlette.routing import Route

from easyoptics.bootstrap import (
    API_PORT_VAR,
    ApiSettings,
    api_server_config,
    load_api_settings,
)
from easyoptics.presentation.api import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_health_reports_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_the_only_route() -> None:
    paths = [route.path for route in create_app().routes if isinstance(route, Route)]
    assert paths == ["/health"]


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_automatic_docs_are_off(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_default_settings_listen_on_localhost() -> None:
    assert load_api_settings({}) == ApiSettings(host="127.0.0.1", port=8000)


def test_environment_changes_only_the_port() -> None:
    settings = load_api_settings({API_PORT_VAR: "8123", "HOST": "0.0.0.0"})
    assert settings == ApiSettings(host="127.0.0.1", port=8123)


@pytest.mark.parametrize("value", ["abc", "0", "65536", "-1", "80.5"])
def test_invalid_port_fails_clearly(value: str) -> None:
    with pytest.raises(SystemExit, match=API_PORT_VAR):
        load_api_settings({API_PORT_VAR: value})


@pytest.fixture
def running_server() -> Iterator[uvicorn.Server]:
    """The API served with the settings of bootstrap.py, on a free port."""
    settings = load_api_settings({})
    # Port 0 asks the OS for a free port; the host stays the one from bootstrap.
    config = api_server_config(ApiSettings(host=settings.host, port=0))
    config.log_level = "warning"
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            pytest.fail("The API server did not start.")
        time.sleep(0.05)
    try:
        yield server
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def test_api_listens_only_on_localhost(running_server: uvicorn.Server) -> None:
    """T-01: by default the API is not reachable from outside the machine."""
    addresses = [
        sock.getsockname()
        for listener in running_server.servers
        for sock in listener.sockets
    ]
    assert addresses
    assert {address[0] for address in addresses} == {"127.0.0.1"}

    port = addresses[0][1]
    response = httpx2.get(f"http://127.0.0.1:{port}/health")
    assert response.json() == {"status": "ok"}
