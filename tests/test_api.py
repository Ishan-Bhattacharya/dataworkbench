"""The HTTP API requires a token and carries typed requests."""

import os
import socket
import sys
from collections.abc import Generator
from pathlib import Path
from threading import Thread

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient

from dataworkbench.__main__ import ACCESS_VARIABLE, main, private_input
from dataworkbench.api import create_app
from dataworkbench.contracts import OperationResult
from tests.engine import JOBS, Engine

HEADERS = {"Authorization": "Bearer example"}


@pytest.fixture
def client(engine: Engine) -> Generator[TestClient]:
    """Provide a client that has not authenticated."""
    app = create_app(engine.storage, engine.metadata, JOBS, "example")
    with TestClient(app) as opened:
        yield opened


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/health"), ("GET", "/operations"), ("POST", "/operations")],
)
def test_every_route_requires_the_token(
    client: TestClient, headers: dict[str, str], method: str, path: str
) -> None:
    """A missing or wrong token is refused before anything runs."""
    assert client.request(method, path, headers=headers).status_code == 401


def test_the_schema_is_not_public(client: TestClient) -> None:
    """FastAPI's documentation routes would bypass the token."""
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_health_names_the_workspace(client: TestClient, engine: Engine) -> None:
    """Clients need the workspace identifier to build requests."""
    body = client.get("/health", headers=HEADERS).json()
    assert body == {"status": "ready", "workspace_id": engine.metadata.workspace_id}


def test_operations_are_discoverable(client: TestClient) -> None:
    """Each operation publishes its parameter schema."""
    body = client.get("/operations", headers=HEADERS).json()
    effects = {item["operation_id"]: item["effect"] for item in body}
    assert effects == {
        "dataset.import": "create",
        "file.list_sheets": "list",
        "dataset.list": "list",
        "dataset.read_page": "read",
        "dataset.profile_column": "read",
        "dataset.describe_cell": "read",
        "dataset.describe_range": "read",
        "dataset.rename": "write",
        "dataset.delete": "write",
        "chart.rename": "write",
        "dataset.summarise": "read",
        "dataset.run_test": "read",
        "dataset.correlate": "read",
        "dataset.chart": "read",
        "dataset.chart_rows": "read",
        "dataset.save_as": "write",
        "dataset.export": "write",
        "chart.save": "write",
        "chart.list": "list",
        "chart.delete": "write",
        "chart.export_image": "write",
        "clean.fill_blanks": "modify",
        "clean.remove_duplicates": "modify",
        "clean.change_type": "modify",
        "clean.edit_cell": "modify",
        "dataset.history": "read",
        "dataset.undo": "restore",
        "dataset.redo": "restore",
        "job.list": "list",
        "job.cancel": "control",
    }
    assert body[3]["parameter_schema"]["properties"]["limit"]["maximum"] == 1000


def test_a_file_can_be_imported_and_read(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    """The whole path works over HTTP."""
    source = tmp_path / "a.csv"
    _ = source.write_text("a\n7\n")

    def send(
        operation_id: str, parameters: dict[str, str], dataset_id: str | None = None
    ) -> OperationResult:
        version = None
        if dataset_id is not None:
            version = 1
        request = engine.request(operation_id, parameters, dataset_id, version)
        body = request.model_dump(mode="json")
        response = client.post("/operations", headers=HEADERS, json=body)
        assert response.status_code == 200
        return OperationResult.model_validate(response.json())

    imported = send("dataset.import", {"path": str(source)})
    page = send("dataset.read_page", {}, imported.dataset_id)
    assert page.data is not None
    assert page.data["rows"] == [[7]]


def test_starting_without_a_token_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The engine never runs unprotected."""
    monkeypatch.delenv(ACCESS_VARIABLE, raising=False)
    with pytest.raises(SystemExit, match=ACCESS_VARIABLE):
        main(["--workspace", str(tmp_path / "workspace")])
    assert not (tmp_path / "workspace").exists()


def test_the_engine_listens_only_on_loopback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Other machines cannot reach the API."""
    hosts: list[str] = []

    def record(_server: uvicorn.Server, sockets: list[socket.socket]) -> None:
        hosts.extend(item.getsockname()[0] for item in sockets)

    monkeypatch.setenv(ACCESS_VARIABLE, "example")
    monkeypatch.setattr(uvicorn.Server, "run", record)
    main(["--workspace", str(tmp_path / "workspace"), "--port", "0"])
    assert hosts == ["127.0.0.1"]


def test_only_the_engine_holds_the_pipe_from_its_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Workers inherit an empty input, or SciPy cannot load in them on Windows."""
    reader, writer = os.pipe()
    with os.fdopen(reader) as stdin, os.fdopen(writer, "w") as parent:
        monkeypatch.setattr(sys, "stdin", stdin)
        with private_input() as pipe:
            _ = parent.write("still connected")
            parent.close()
            assert stdin.read() == ""
            assert pipe.read() == b"still connected"


def test_a_managed_engine_reports_its_port_and_stops_with_its_parent(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Closing standard input is enough, so a crashed desktop leaves nothing."""
    reader, writer = os.pipe()
    printed, output = os.pipe()
    statuses: list[int] = []

    def use_then_close() -> None:
        with os.fdopen(printed) as lines:
            port = int(lines.readline())
        address = f"http://127.0.0.1:{port}/health"
        statuses.append(httpx2.get(address, headers=HEADERS).status_code)
        os.close(writer)

    monkeypatch.setenv(ACCESS_VARIABLE, "example")
    with os.fdopen(reader) as stdin, os.fdopen(output, "w") as stdout:
        monkeypatch.setattr(sys, "stdin", stdin)
        monkeypatch.setattr(sys, "stdout", stdout)
        parent = Thread(target=use_then_close)
        parent.start()
        main(["--workspace", str(tmp_path / "workspace"), "--port", "0", "--managed"])
        parent.join()
    assert statuses == [200]
    assert list((tmp_path / "workspace" / "staging").iterdir()) == []
