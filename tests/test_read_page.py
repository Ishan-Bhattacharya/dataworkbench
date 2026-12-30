"""Pages return exact slices with values JSON can carry safely."""

import tempfile
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode
from dataworkbench.json_values import to_json
from tests.engine import Engine, error_code, open_engine


@pytest.fixture
def dataset(engine: Engine, tmp_path: Path) -> str:
    """Import ten rows of three columns."""
    source = tmp_path / "numbers.csv"
    numbers = range(10)
    pl.DataFrame({"a": numbers, "b": numbers, "c": numbers}).write_csv(source)
    return engine.load_id(source)


def test_a_page_holds_the_requested_rows_and_columns(
    engine: Engine, dataset: str
) -> None:
    """Column order follows the request, not the file."""
    page = engine.page(dataset, offset=8, limit=5, columns=["c", "a"])
    assert page.total_rows == 10
    assert [column.name for column in page.columns] == ["c", "a"]
    assert page.row_ids == [8, 9]
    assert page.rows == [[8, 8], [9, 9]]


def test_an_offset_past_the_end_is_an_empty_page(engine: Engine, dataset: str) -> None:
    """Scrolling too far is not an error."""
    page = engine.page(dataset, offset=99)
    assert page.row_ids == []
    assert page.rows == []


@pytest.mark.parametrize(
    "parameters",
    [{"limit": 1001}, {"limit": 0}, {"offset": -1}, {"columns": ["a", "a"]}],
)
def test_out_of_range_parameters_are_rejected(
    engine: Engine, dataset: str, parameters: dict[str, JsonValue]
) -> None:
    """Limits protect the engine from oversized pages."""
    result = engine.read(dataset, **parameters)
    assert error_code(result) is ErrorCode.INVALID_PARAMETERS


@pytest.mark.parametrize("name", ["missing", "__row_id", "^.*$", "*"])
def test_unknown_columns_are_rejected(engine: Engine, dataset: str, name: str) -> None:
    """Names are matched literally and the internal column stays private."""
    result = engine.read(dataset, columns=[name])
    assert error_code(result) is ErrorCode.COLUMN_NOT_FOUND


def test_unknown_datasets_and_versions_are_rejected(
    engine: Engine, dataset: str
) -> None:
    """Both failures have their own code."""
    later = engine.request("dataset.read_page", {}, dataset, 2)
    assert error_code(engine.read("missing")) is ErrorCode.DATASET_NOT_FOUND
    result = engine.interconnect.submit(later)
    assert error_code(result) is ErrorCode.VERSION_NOT_FOUND


def test_columns_named_like_patterns_are_read_literally(
    engine: Engine, tmp_path: Path
) -> None:
    """Polars gives `*` and `^...$` a special meaning that must not leak."""
    source = tmp_path / "patterns.csv"
    _ = source.write_text("*,^.*$,plain\n1,2,3\n")
    dataset_id = engine.load_id(source)
    assert engine.page(dataset_id).rows == [[1, 2, 3]]
    assert engine.page(dataset_id, columns=["^.*$"]).rows == [[2]]
    assert engine.page(dataset_id, columns=["*"]).rows == [[1]]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (True, True),
        ("text", "text"),
        (2**53 - 1, 2**53 - 1),
        (2**53, "9007199254740992"),
        (-(2**63), "-9223372036854775808"),
        (1.5, 1.5),
        (float("nan"), "nan"),
        (float("inf"), "inf"),
        (float("-inf"), "-inf"),
        (Decimal("0.10"), "0.10"),
        (date(2024, 1, 2), "2024-01-02"),
        (time(3, 4), "03:04:00"),
        (datetime(2024, 1, 2, 3, 4, tzinfo=UTC), "2024-01-02T03:04:00+00:00"),
        (timedelta(days=1), "1 day, 0:00:00"),
        (b"\x00\xff", "00ff"),
        ([1, None, 2**60], [1, None, "1152921504606846976"]),
        ({"x": float("nan")}, {"x": "nan"}),
    ],
)
def test_values_keep_their_meaning_in_json(value: object, expected: JsonValue) -> None:
    """Nothing is rounded and special numbers differ from missing ones."""
    assert to_json(value) == expected


def test_special_values_survive_import_and_paging(
    engine: Engine, tmp_path: Path
) -> None:
    """The conversion applies to real pages, not only single values."""
    source = tmp_path / "special.csv"
    _ = source.write_text("n,f\n9223372036854775807,NaN\n,inf\n")
    rows = engine.page(engine.load_id(source)).rows
    assert rows == [["9223372036854775807", "nan"], [None, "inf"]]


@settings(max_examples=25, deadline=None)
@given(
    values=st.lists(st.integers(-(2**53) + 1, 2**53 - 1), min_size=1, max_size=60),
    limit=st.integers(1, 20),
)
def test_pages_cover_every_row_once_in_order(values: list[int], limit: int) -> None:
    """Joining consecutive pages rebuilds the file."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pl.DataFrame({"value": values}).write_csv(root / "values.csv")
        engine = open_engine(root / "workspace")
        dataset_id = engine.load_id(root / "values.csv")
        pages = [
            engine.page(dataset_id, offset=offset, limit=limit)
            for offset in range(0, len(values), limit)
        ]
        engine.metadata.close()
    assert [row for page in pages for row in page.rows] == [[v] for v in values]
    row_ids = [row_id for page in pages for row_id in page.row_ids]
    assert row_ids == list(range(len(values)))
