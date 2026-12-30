"""The dataset summary describes the filtered rows and every column."""

import math
from collections.abc import Callable
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, ExecutionMode, OperationResult
from dataworkbench.operations.summarise import SummaryData
from tests.engine import Engine, error_code

TABLE = pl.DataFrame({
    "id": [1, 2, 3, 3],
    "*": ["a", "b", None, None],
    "value": [5, 5, 5, 5],
    "empty": pl.Series([None] * 4, dtype=pl.Float64),
    "list": [[1], [1], [2], [2]],
})


@pytest.fixture
def dataset(load: Callable[[pl.DataFrame], str]) -> str:
    """Import the example table."""
    return load(TABLE)


def submit(engine: Engine, dataset: str, *filters: JsonValue) -> OperationResult:
    """Request a summary."""
    parameters: dict[str, JsonValue] = {"filters": list(filters)}
    return engine.interconnect.submit(
        engine.request("dataset.summarise", parameters, dataset, 1)
    )


def summary(engine: Engine, dataset: str, *filters: JsonValue) -> SummaryData:
    """Request a summary that must succeed."""
    return SummaryData.model_validate(submit(engine, dataset, *filters).data)


def flags(found: SummaryData) -> list[str | None]:
    """Return the flag of each column."""
    return [column.flag for column in found.columns]


def ids(operator: str, value: int) -> JsonValue:
    """Build a filter on the id column."""
    return {"column": "id", "operator": operator, "value": value}


def test_a_summary_describes_every_column(engine: Engine, dataset: str) -> None:
    """Rows, duplicates, blanks, distinct values and flags are reported."""
    found = summary(engine, dataset)
    assert (found.matching_rows, found.duplicate_rows, found.blank_cells) == (4, 1, 6)
    assert flags(found) == [None, None, "constant", "blank", None]
    assert [column.distinct for column in found.columns] == [3, 2, 1, 0, None]
    assert [column.null_count for column in found.columns] == [0, 2, 0, 4, 0]
    assert [column.column.name for column in found.columns] == TABLE.columns


def test_a_summary_follows_the_filters(engine: Engine, dataset: str) -> None:
    """Only matching rows count."""
    found = summary(engine, dataset, ids("le", 2))
    assert (found.matching_rows, found.duplicate_rows) == (2, 0)
    assert flags(found)[:2] == ["unique", "unique"]


def test_duplicates_match_what_cleaning_removes(engine: Engine, dataset: str) -> None:
    """The count is what removing duplicates would remove."""
    request = engine.request("clean.remove_duplicates", {}, dataset, 1)
    preview = request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    change = engine.interconnect.submit(preview).data
    assert change is not None
    assert change["affected_rows"] == summary(engine, dataset).duplicate_rows


def test_too_few_rows_have_no_flags(engine: Engine, dataset: str) -> None:
    """One row is neither constant nor unique in a useful sense."""
    none = summary(engine, dataset, ids("gt", 9))
    assert (none.matching_rows, none.duplicate_rows, none.blank_cells) == (0, 0, 0)
    assert flags(none) == [None] * 5
    assert flags(summary(engine, dataset, ids("eq", 1)))[:3] == [None] * 3


def test_nan_is_not_a_distinct_value(engine: Engine, tmp_path: Path) -> None:
    """NaN is neither blank nor a value."""
    table = pl.DataFrame({"noisy": [math.nan, 1.0, 1.0]})
    found = summary(engine, engine.load_table(tmp_path, table)).columns[0]
    assert (found.null_count, found.distinct) == (0, 1)


def test_problems_are_reported(engine: Engine, dataset: str) -> None:
    """Bad filters are refused before any work starts."""
    unknown: JsonValue = {"column": "missing", "operator": "is_null"}
    bad: JsonValue = {"column": "id", "operator": "eq", "value": "cheap"}
    codes = [error_code(submit(engine, dataset, rule)) for rule in (unknown, bad)]
    assert codes == [ErrorCode.COLUMN_NOT_FOUND, ErrorCode.INVALID_FILTER]
