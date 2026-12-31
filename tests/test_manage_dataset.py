"""Data can be renamed and deleted without touching anything else."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, ExecutionMode, OperationResult
from tests.engine import JOBS, Engine, error_code, open_engine


@pytest.fixture
def table(engine: Engine, tmp_path: Path) -> str:
    """Import two rows, called table.parquet."""
    return engine.load_table(tmp_path, pl.DataFrame({"n": [1, None]}))


def manage(
    engine: Engine, action: str, dataset: str, **parameters: JsonValue
) -> OperationResult:
    """Ask for something to be done to a dataset."""
    request = engine.request(f"dataset.{action}", parameters, dataset, 1)
    return engine.interconnect.submit(request)


def copied(engine: Engine, dataset: str, name: str) -> str:
    """Save a copy that must succeed."""
    copy = manage(engine, "save_as", dataset, name=name).dataset_id
    assert copy is not None
    return copy


def test_renaming(engine: Engine, table: str) -> None:
    """The name must be free, and the version stays the same."""
    _ = copied(engine, table, "Copy")
    assert error_code(manage(engine, "rename", table, name="Copy")) is (
        ErrorCode.DATASET_NAME_TAKEN
    )
    blank = manage(engine, "rename", table, name="  ")
    assert error_code(blank) is ErrorCode.INVALID_PARAMETERS
    assert engine.names() == ["table.parquet", "Copy"]
    assert manage(engine, "rename", table, name=" Orders ").error is None
    assert manage(engine, "rename", table, name="Orders").error is None
    assert engine.names() == ["Orders", "Copy"]
    assert engine.metadata.datasets()[0].current_version == 1


def test_deleting(engine: Engine, table: str, tmp_path: Path) -> None:
    """Its files, plots and open preview go; its copy and the import stay."""
    copy = copied(engine, table, "Copy")
    grandchild = copied(engine, copy, "Copy of the copy")
    chart: JsonValue = {"kind": "histogram", "x": "n"}
    request = engine.request("chart.save", {"name": "N", "chart": chart}, copy, 1)
    assert engine.interconnect.submit(request).error is None
    fill: dict[str, JsonValue] = {"column": "n", "method": "value", "value": "0"}
    preview = engine.request("clean.fill_blanks", fill, copy, 1)
    preview = preview.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    preview_id = engine.interconnect.submit(preview).preview_id
    assert preview_id is not None
    waiting = engine.storage.preview_path(preview_id)
    folder = engine.storage.version_path(copy, 1).parent
    assert (waiting.exists(), folder.exists()) == (True, True)
    assert manage(engine, "delete", copy).error is None
    assert (waiting.exists(), folder.exists()) == (False, False)
    assert engine.metadata.charts() == []
    assert engine.names() == ["table.parquet", "Copy of the copy"]
    assert error_code(manage(engine, "delete", copy)) is ErrorCode.DATASET_NOT_FOUND
    assert (tmp_path / "table.parquet").exists()
    engine.close()
    reopened = open_engine(tmp_path / "workspace")
    assert reopened.read(grandchild).error is None
    assert manage(reopened, "rename", grandchild, name="Copy").error is None
    reopened.close()


def test_deleting_stops_the_work_on_it(engine: Engine, tmp_path: Path) -> None:
    """A copy being saved is cancelled instead of failing later."""
    big = pl.DataFrame({"a": pl.int_range(0, 20_000_000, eager=True)})
    dataset = engine.load_table(tmp_path, big)
    with ThreadPoolExecutor(1) as pool:
        saving = pool.submit(manage, engine, "save_as", dataset, name="Copy")
        while not JOBS.listed():
            assert not saving.done()
        assert manage(engine, "delete", dataset).error is None
        assert error_code(saving.result(20)) is ErrorCode.CANCELLED
    assert engine.names() == []


def test_only_the_user_may_delete(engine: Engine, table: str) -> None:
    """The AI can neither rename nor delete."""
    for action, parameters in (("rename", {"name": "X"}), ("delete", {})):
        request = engine.request(f"dataset.{action}", parameters, table, 1)
        assert engine.refusal_for_ai(request) is ErrorCode.APPROVAL_REQUIRED


def test_files_in_use_go_when_the_engine_closes(
    engine: Engine, table: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows refuses to delete an open file."""
    folder = engine.storage.version_path(table, 1).parent
    with monkeypatch.context() as patch:
        patch.setattr("dataworkbench.storage.shutil.rmtree", ignore)
        assert manage(engine, "delete", table).error is None
    assert folder.exists()
    engine.storage.close()
    assert not folder.exists()


def ignore(_folder: Path, *, ignore_errors: bool) -> None:
    """Delete nothing, as when a file is in use."""
    assert ignore_errors
