"""The engine works as a separate program, from source or as it is installed."""

import json
import os
import subprocess
import sys
import tomllib
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import polars as pl
import psutil
import pytest
from pydantic import JsonValue

from dataworkbench.__main__ import ACCESS_VARIABLE
from dataworkbench.contracts import (
    ExecutionMode,
    OperationRequest,
    OperationResult,
    RequestSource,
)
from dataworkbench.operations.read_page import PageData
from tests.workbook import number, words, write_workbook

PACKAGED = "DATAWORKBENCH_ENGINE"
SYSTEM_VARIABLES = ("HOME", "USERPROFILE", "SYSTEMROOT", "TEMP", "TMP")
HEADERS = {"Authorization": "Bearer example"}
FILL: dict[str, JsonValue] = {"column": "value", "method": "value", "value": 9}
COPY: dict[str, JsonValue] = {
    "name": "Only a",
    "filters": [{"operator": "eq", "column": "group", "value": "a"}],
}
ROWS = 40
QUESTIONS: list[dict[str, JsonValue]] = [
    {"kind": "one_average", "column": "value", "value": 3},
    {"kind": "one_average", "column": "value", "value": 3, "test": "wilcoxon"},
    {
        "kind": "two_groups",
        "column": "value",
        "group": "group",
        "first": "a",
        "second": "b",
    },
    {"kind": "many_groups", "column": "value", "group": "shop"},
    {
        "kind": "many_groups",
        "column": "value",
        "group": "shop",
        "test": "kruskal",
    },
    {"kind": "paired", "first": "value", "second": "other"},
    {"kind": "two_categories", "first": "group", "second": "size"},
    {
        "kind": "two_categories",
        "first": "group",
        "second": "size",
        "test": "fisher",
    },
    {"kind": "two_numbers", "x": "value", "y": "other"},
    {"kind": "two_numbers", "x": "value", "y": "other", "test": "spearman"},
]


def program() -> list[str]:
    """Return the packaged engine when one is named, else the source."""
    packaged = os.environ.get(PACKAGED)
    if packaged is None:
        return [sys.executable, "-m", "dataworkbench"]
    return [str(Path(packaged).resolve())]


def environment() -> dict[str, str]:
    """Leave out PATH and every Python setting, which users do not have."""
    kept = {name: os.environ[name] for name in SYSTEM_VARIABLES if name in os.environ}
    return {**kept, ACCESS_VARIABLE: "example"}


@dataclass(frozen=True)
class Running:
    """An engine process that answers requests."""

    process: psutil.Popen
    client: httpx2.Client
    workspace_id: str

    def send(self, request: OperationRequest) -> OperationResult:
        """Submit a request that must succeed."""
        body = request.model_dump(mode="json")
        response = self.client.post("/operations", json=body)
        result = OperationResult.model_validate(response.json())
        assert result.error is None, result.error
        return result

    def request(
        self,
        operation_id: str,
        parameters: dict[str, JsonValue],
        dataset_id: str | None = None,
        version: int | None = None,
    ) -> OperationRequest:
        """Build a request as the window does."""
        return OperationRequest(
            request_id="request-1",
            source=RequestSource.GUI,
            workspace_id=self.workspace_id,
            dataset_id=dataset_id,
            input_version=version,
            operation_id=operation_id,
            parameters=parameters,
        )

    def load(self, path: Path) -> str:
        """Import a file and return its dataset."""
        result = self.send(self.request("dataset.import", {"path": str(path)}))
        assert result.dataset_id is not None
        return result.dataset_id

    def rows(self, dataset_id: str, version: int) -> list[list[JsonValue]]:
        """Read every row of a version."""
        request = self.request("dataset.read_page", {}, dataset_id, version)
        return PageData.model_validate(self.send(request).data).rows

    def finish_preview(self, request: OperationRequest, mode: ExecutionMode) -> None:
        """Preview a change, then commit or discard it."""
        preview = request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
        preview_id = self.send(preview).preview_id
        update = {"execution_mode": mode, "preview_id": preview_id}
        _ = self.send(request.model_copy(update=update))

    def stop(self) -> None:
        """Close the pipe, as the window does, and wait for a clean end."""
        self.process.stdin.close()
        assert self.process.wait(10) == 0


def launch(folder: Path) -> psutil.Popen:
    """Start the engine with its log in a folder."""
    options = ["--managed", "--port", "0", "--workspace", str(folder / "workspace")]
    with (folder / "engine.log").open("a") as log:
        return psutil.Popen(
            [*program(), *options],
            env=environment(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
        )


@contextmanager
def running(folder: Path) -> Generator[Running]:
    """Start the engine and end it even if the test fails."""
    process = launch(folder)
    try:
        port = process.stdout.readline().strip()
        assert port, (folder / "engine.log").read_text()
        address = f"http://127.0.0.1:{port}"
        with httpx2.Client(base_url=address, headers=HEADERS, timeout=60) as client:
            workspace_id = str(client.get("/health").json()["workspace_id"])
            yield Running(process, client, workspace_id)
    finally:
        process.stdin.close()
        process.stdout.close()
        if process.is_running():
            process.kill()
        _ = process.wait(10)


def example(folder: Path) -> Path:
    """Write numbers and categories with one blank."""
    folder.mkdir()
    lines = [
        f"{'ab'[index % 2]},{index * (1 + index % 2)},{index % 7},"
        f"{'xyz'[index % 3]},{'ST'[index % 5 // 3]}"
        for index in range(1, ROWS)
    ]
    source = folder / "données.csv"
    _ = source.write_text(
        "\n".join(["group,value,other,shop,size", "a,,1,x,S", *lines]), encoding="utf-8"
    )
    return source


def test_a_dataset_survives_cleaning_and_a_restart(tmp_path: Path) -> None:
    """Every kind of work succeeds, and closing the app loses nothing."""
    folder = tmp_path / "data é 1"
    source = example(folder)
    target = folder / "exported.csv"
    with running(folder) as engine:
        dataset = engine.load(source)
        original = engine.rows(dataset, 1)
        fill = engine.request("clean.fill_blanks", FILL, dataset, 1)
        engine.finish_preview(fill, ExecutionMode.COMMIT)
        assert engine.rows(dataset, 2)[0] == ["a", 9, 1, "x", "S"]
        _ = engine.send(engine.request("dataset.undo", {}, dataset, 2))
        engine.finish_preview(fill, ExecutionMode.DISCARD)
        _ = engine.send(engine.request("dataset.correlate", {}, dataset, 1))
        for question in QUESTIONS:
            asked: dict[str, JsonValue] = {"question": question}
            _ = engine.send(engine.request("dataset.run_test", asked, dataset, 1))
        for replace in (False, True):
            export: dict[str, JsonValue] = {"path": str(target), "replace": replace}
            _ = engine.send(engine.request("dataset.export", export, dataset, 1))
        copy = engine.send(engine.request("dataset.save_as", COPY, dataset, 1))
        assert copy.dataset_id is not None
        engine.stop()
    assert len(target.read_text().splitlines()) == ROWS + 1
    with running(folder) as engine:
        assert engine.rows(dataset, 1) == original
        copied = engine.rows(copy.dataset_id, 1)
        assert copied == [row for row in original if row[0] == "a"]
        engine.stop()


def test_an_excel_sheet_is_read(tmp_path: Path) -> None:
    """The packaged engine contains the Excel reader."""
    folder = tmp_path / "data"
    folder.mkdir()
    rows = [[words("name"), words("count")], [words("é"), number(3)]]
    source = write_workbook(folder / "book.xlsx", {"S": rows})
    with running(folder) as engine:
        assert engine.rows(engine.load(source), 1) == [["é", 3]]
        engine.stop()


def test_closing_the_pipe_stops_every_process(tmp_path: Path) -> None:
    """No worker stays behind when the window closes or crashes."""
    folder = tmp_path / "data"
    source = example(folder)
    with running(folder) as engine:
        _ = engine.load(source)
        children = engine.process.children(recursive=True)
        assert children
        engine.stop()
        _, alive = psutil.wait_procs(children, timeout=10)
        assert not alive


def test_times_keep_their_zone(tmp_path: Path) -> None:
    """Windows has no time zones of its own, so the engine must bring them."""
    folder = tmp_path / "data"
    folder.mkdir()
    source = folder / "times.parquet"
    moment = datetime(2026, 7, 1, 12, tzinfo=UTC)
    zoned = pl.Series("at", [moment]).dt.convert_time_zone("Europe/Berlin")
    zoned.to_frame().write_parquet(source)
    with running(folder) as engine:
        dataset = engine.load(source)
        assert engine.rows(dataset, 1) == [["2026-07-01T14:00:00+02:00"]]
        profile = engine.request("dataset.profile_column", {"column": "at"}, dataset, 1)
        assert engine.send(profile).data is not None
        engine.stop()


@pytest.mark.skipif(PACKAGED not in os.environ, reason="only an installer has the file")
def test_the_app_brings_the_licences_of_its_libraries() -> None:
    """Every library that the project names is listed with its licence."""
    folder = Path(os.environ[PACKAGED]).parent.parent
    lines = (folder / "THIRD-PARTY-LICENCES.txt").read_text("utf-8").splitlines()
    listed = {line.split(" ")[0].lower() for line in lines}
    project = Path(__file__).parent.parent
    python = tomllib.loads((project / "pyproject.toml").read_text("utf-8"))
    shell = tomllib.loads((project / "src-tauri" / "Cargo.toml").read_text("utf-8"))
    interface = json.loads((project / "package.json").read_text("utf-8"))
    engine = {name.split(">=")[0] for name in python["project"]["dependencies"]}
    declared = engine | set(shell["dependencies"]) | set(interface["dependencies"])
    assert declared <= listed
