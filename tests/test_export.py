"""Exports write exactly the chosen rows, or nothing."""

from base64 import b64encode
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import override

import polars as pl
import pytest
from polars.testing import assert_frame_equal
from pydantic import JsonValue

from dataworkbench.contracts import (
    ErrorCode,
    OperationRequest,
    OperationResult,
    RequestSource,
)
from dataworkbench.jobs import Jobs, Work, cancelled
from tests.engine import Engine, error_code, open_engine

EVERY_TYPE = pl.DataFrame({
    "code": ["007", "a,b", 'say "hi"', "", None],
    "n": [3, 1, None, 2, 5],
    "exact": [0.1 + 0.2, 1e300, 5e-324, None, -0.0],
    "large": [2**62] * 5,
    "day": [date(2024, 1, day) for day in range(1, 6)],
    "at": [datetime(2024, 1, 1, 1, 2, 3, 456789, tzinfo=UTC)] * 5,
    "*": ["line\nbreak"] * 5,
})
PNG = b"\x89PNG\r\n\x1a\nrest"


@pytest.fixture
def table(engine: Engine, tmp_path: Path) -> str:
    """Import the example table."""
    return engine.load_table(tmp_path, EVERY_TYPE)


def export(
    engine: Engine, dataset: str, path: Path, **parameters: JsonValue
) -> OperationResult:
    """Request an export."""
    request = engine.request(
        "dataset.export", {"path": str(path), **parameters}, dataset, 1
    )
    return engine.interconnect.submit(request)


def accept(step: str, _fraction: float | None) -> None:
    """Take progress reports, which must name a step."""
    assert step


class CancelledAtTheEnd(Jobs):
    """Does the work, then loses to a cancellation."""

    @override
    def run[T](self, request: OperationRequest, title: str, work: Work[T]) -> T:
        """Write the whole file before failing."""
        _ = work(accept)
        raise cancelled()


def leftovers(folder: Path) -> list[Path]:
    """List temporary files that should have gone."""
    return list(folder.glob(".*"))


@pytest.mark.parametrize("name", ["out.csv", "out.tsv", "out.parquet", "OUT.CSV"])
def test_every_value_survives(
    engine: Engine, table: str, tmp_path: Path, name: str
) -> None:
    """Importing an export gives the same table, without row identifiers."""
    path = tmp_path / name
    result = export(engine, table, path)
    assert result.error is None
    assert result.data == {"row_count": 5}
    again = engine.load_id(path)
    stored = pl.read_parquet(engine.storage.version_path(again, 1))
    assert_frame_equal(stored.drop("__row_id"), EVERY_TYPE, check_exact=True)
    assert leftovers(tmp_path) == []


def test_rows_follow_the_grid(engine: Engine, table: str, tmp_path: Path) -> None:
    """Filters and sorting apply as they do on screen."""
    path = tmp_path / "out.csv"
    result = export(
        engine,
        table,
        path,
        filters=[{"operator": "is_not_null", "column": "n"}],
        sort=[{"column": "n", "descending": True}],
    )
    assert result.data == {"row_count": 4}
    assert pl.read_csv(path)["n"].to_list() == [5, 3, 2, 1]


def test_an_empty_result_keeps_its_header(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """A filter that matches nothing still gives a valid file."""
    path = tmp_path / "out.csv"
    nothing: JsonValue = [{"operator": "gt", "column": "n", "value": 99}]
    assert export(engine, table, path, filters=nothing).data == {"row_count": 0}
    assert pl.read_csv(path).columns == EVERY_TYPE.columns


def test_an_existing_file_needs_consent(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """Without agreement the old file stays as it was."""
    path = tmp_path / "out.csv"
    _ = path.write_text("old")
    assert error_code(export(engine, table, path)) is ErrorCode.FILE_EXISTS
    assert path.read_text() == "old"
    assert export(engine, table, path, replace=True).error is None
    assert len(pl.read_csv(path)) == 5


def test_cancelling_keeps_the_old_file(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """The new file only replaces the old one once everything succeeded."""
    path = tmp_path / "out.csv"
    _ = path.write_text("old")
    engine.close()
    stopped = open_engine(tmp_path / "workspace", jobs=CancelledAtTheEnd())
    result = export(stopped, table, path, replace=True)
    stopped.close()
    assert error_code(result) is ErrorCode.CANCELLED
    assert path.read_text() == "old"
    assert leftovers(tmp_path) == []


def test_text_formats_refuse_what_they_cannot_hold(
    engine: Engine, tmp_path: Path
) -> None:
    """The columns are named, and Parquet still works."""
    source = tmp_path / "odd.parquet"
    odd = pl.DataFrame({
        "tags": [[1]],
        "wait": [timedelta(days=1)],
        "raw": [b"\xff"],
        "fine": [1],
    })
    odd.write_parquet(source)
    dataset = engine.load_id(source)
    result = export(engine, dataset, tmp_path / "out.csv")
    assert error_code(result) is ErrorCode.EXPORT_REFUSED
    assert result.error is not None
    assert result.error.message.startswith("tags, wait, raw cannot")
    assert not (tmp_path / "out.csv").exists()
    assert export(engine, dataset, tmp_path / "out.parquet").error is None
    assert_frame_equal(pl.read_parquet(tmp_path / "out.parquet"), odd)


@pytest.mark.parametrize("name", ["out.xlsx", "out", "workspace/x.csv", "."])
def test_unsuitable_destinations(
    engine: Engine, table: str, tmp_path: Path, name: str
) -> None:
    """Unknown formats, folders and the workspace itself are refused."""
    result = export(engine, table, tmp_path / name, replace=True)
    assert error_code(result) is ErrorCode.EXPORT_REFUSED


def test_a_dataset_cannot_be_overwritten(engine: Engine, table: str) -> None:
    """Even when asked to replace it, a stored version stays."""
    stored = engine.storage.version_path(table, 1)
    before = stored.read_bytes()
    result = export(engine, table, stored, replace=True)
    assert error_code(result) is ErrorCode.EXPORT_REFUSED
    assert stored.read_bytes() == before


def test_a_missing_folder_is_explained(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """The reason reaches the user."""
    result = export(engine, table, tmp_path / "missing" / "out.csv")
    assert error_code(result) is ErrorCode.FILE_UNWRITABLE


@pytest.mark.parametrize("place", ["filters", "sort"])
def test_unknown_columns(
    engine: Engine, table: str, tmp_path: Path, place: str
) -> None:
    """A wrong column stops the export before it starts."""
    rule: dict[str, JsonValue] = {"column": "gone"}
    if place == "filters":
        rule["operator"] = "is_null"
    rules: dict[str, JsonValue] = {place: [rule]}
    result = export(engine, table, tmp_path / "out.csv", **rules)
    assert error_code(result) is ErrorCode.COLUMN_NOT_FOUND


@pytest.mark.parametrize("source", [RequestSource.AI, RequestSource.REPLAY])
def test_only_the_user_exports(
    engine: Engine, table: str, tmp_path: Path, source: RequestSource
) -> None:
    """Nothing else may write files on this computer."""
    path = tmp_path / "out.csv"
    request = engine.request("dataset.export", {"path": str(path)}, table, 1)
    result = engine.interconnect.submit(request.model_copy(update={"source": source}))
    assert error_code(result) is ErrorCode.APPROVAL_REQUIRED
    assert not path.exists()


def save_image(
    engine: Engine, dataset: str, path: Path, image: bytes
) -> OperationResult:
    """Request a chart image."""
    parameters: dict[str, JsonValue] = {
        "path": str(path),
        "image": b64encode(image).decode(),
    }
    return engine.interconnect.submit(
        engine.request("chart.export_image", parameters, dataset, 1)
    )


@pytest.mark.parametrize(("name", "image"), [("a.png", PNG), ("a.svg", b"<svg></svg>")])
def test_images_are_written(
    engine: Engine, table: str, tmp_path: Path, name: str, image: bytes
) -> None:
    """The bytes arrive unchanged."""
    path = tmp_path / name
    assert save_image(engine, table, path, image).error is None
    assert path.read_bytes() == image
    assert error_code(save_image(engine, table, path, image)) is ErrorCode.FILE_EXISTS


@pytest.mark.parametrize("name", ["a.svg", "a.exe"])
def test_images_must_match_their_name(
    engine: Engine, table: str, tmp_path: Path, name: str
) -> None:
    """A PNG under another name is refused."""
    result = save_image(engine, table, tmp_path / name, PNG)
    assert error_code(result) is ErrorCode.EXPORT_REFUSED


def test_a_failed_write_is_explained(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """A folder that cannot be written to leaves nothing behind."""
    result = save_image(engine, table, tmp_path / "missing" / "a.png", PNG)
    assert error_code(result) is ErrorCode.FILE_UNWRITABLE
