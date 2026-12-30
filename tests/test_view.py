"""Filters and sorting choose which rows a page shows, and in what order."""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode
from tests.engine import Engine, error_code

BIG = 2**53 + 1
TABLE = pl.DataFrame(
    {
        "n": [3, None, 1, 2, BIG],
        "f": [1.5, float("nan"), None, -2.0, 10.0],
        "s": ["East", "west", None, "a.c", "North East"],
        "ok": [True, False, None, True, False],
        "d": [date(2024, 1, day) for day in range(1, 6)],
        "t": [time(hour) for hour in range(5)],
        "at": [datetime.fromisoformat(f"2024-01-0{day}T12:00") for day in range(1, 6)],
        "tz": [datetime(2024, 1, day, 12, tzinfo=UTC) for day in range(1, 6)],
        "money": [Decimal(value) for value in ("0.10", "0.20", "0.30", "1", "2")],
        "u": pl.Series([0, 1, 2, 3, 2**64 - 1], dtype=pl.UInt64),
        "kind": pl.Series(["b", "a", "b", "c", None], dtype=pl.Categorical),
        "list": [[1], [2], [3], [4], [5]],
        "*": [0, 1, 0, 1, 0],
    },
    strict=False,
).with_columns(pl.col("tz").dt.convert_time_zone("Europe/Zurich"))


@pytest.fixture
def dataset(engine: Engine, tmp_path: Path) -> str:
    """Import the example table."""
    source = tmp_path / "table.parquet"
    TABLE.write_parquet(source)
    return engine.load_id(source)


def where(column: str, operator: str, value: JsonValue) -> dict[str, JsonValue]:
    """Build a filter that takes one value."""
    return {"column": column, "operator": operator, "value": value}


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (where("n", "eq", 3), [0]),
        (where("n", "ne", 3), [1, 2, 3, 4]),
        (where("n", "lt", 3), [2, 3]),
        (where("n", "le", 3), [0, 2, 3]),
        (where("n", "gt", 1.5), [0, 3, 4]),
        (where("n", "eq", str(BIG)), [4]),
        (where("n", "eq", str(BIG - 1)), []),
        (where("n", "lt", 2**70), [0, 2, 3, 4]),
        (where("f", "gt", 1), [0, 4]),
        (where("f", "ge", -2), [0, 3, 4]),
        (where("f", "eq", "nan"), [1]),
        (where("f", "lt", "inf"), [0, 3, 4]),
        (where("u", "ge", -1), [0, 1, 2, 3, 4]),
        (where("u", "eq", str(2**64 - 1)), [4]),
        (where("money", "eq", "0.10"), [0]),
        (where("money", "gt", 0.3), [3, 4]),
        (where("money", "lt", "1e30"), [0, 1, 2, 3, 4]),
        (where("s", "eq", "East"), [0]),
        (where("s", "contains", "EAST"), [0, 4]),
        (where("s", "contains", "."), [3]),
        (where("s", "starts_with", "W"), [1]),
        (where("s", "ends_with", "east"), [0, 4]),
        (where("s", "contains", "EAST") | {"case_sensitive": True}, []),
        (where("kind", "eq", "b"), [0, 2]),
        (where("kind", "contains", "A"), [1]),
        (where("ok", "eq", value=True), [0, 3]),
        (where("d", "ge", "2024-01-04"), [3, 4]),
        (where("t", "lt", "02:00:00"), [0, 1]),
        (where("at", "gt", "2024-01-04"), [3, 4]),
        (where("tz", "le", "2024-01-02T12:00:00+00:00"), [0, 1]),
        (where("tz", "eq", "2024-01-02T13:00:00+01:00"), [1]),
        (where("*", "eq", 1), [1, 3]),
        ({"column": "n", "operator": "is_null"}, [1]),
        ({"column": "list", "operator": "is_not_null"}, [0, 1, 2, 3, 4]),
        ({"column": "n", "operator": "in", "values": [1, "2", 7]}, [2, 3]),
    ],
)
def test_a_filter_keeps_the_matching_rows(
    engine: Engine, dataset: str, rule: dict[str, JsonValue], expected: list[int]
) -> None:
    """Values compare by the column's type, including those JSON sends as text."""
    page = engine.page(dataset, filters=[rule], columns=["d"])
    assert page.row_ids == expected
    assert page.matching_rows == len(expected)
    assert page.total_rows == 5


@pytest.mark.parametrize(
    "rule",
    [
        where("n", "eq", "three"),
        where("n", "eq", value=True),
        where("n", "eq", str(10**60)),
        where("s", "eq", 1),
        where("ok", "eq", 1),
        where("d", "eq", "2024-13-01"),
        where("d", "eq", 20240101),
        where("at", "eq", "2024-01-01T12:00:00+00:00"),
        where("tz", "eq", "2024-01-01T12:00:00"),
        where("money", "eq", "nan"),
        where("money", "eq", "1e-60"),
        where("money", "eq", "1e999999"),
        where("money", "eq", value=True),
        where("list", "eq", 1),
        where("n", "contains", "1"),
    ],
)
def test_a_value_that_does_not_fit_the_column_is_explained(
    engine: Engine, dataset: str, rule: dict[str, JsonValue]
) -> None:
    """The error names the column instead of returning no rows."""
    result = engine.read(dataset, filters=[rule])
    assert error_code(result) is ErrorCode.INVALID_FILTER
    assert result.error is not None
    assert str(rule["column"]) in result.error.message


def test_filters_combine_and_page_over_the_matches(
    engine: Engine, dataset: str
) -> None:
    """Every filter must match, and the offset counts matching rows."""
    filters: list[JsonValue] = [where("d", "gt", "2024-01-01"), where("*", "eq", 0)]
    page = engine.page(dataset, filters=filters, offset=1, limit=1, columns=["*"])
    assert page.matching_rows == 2
    assert page.row_ids == [4]
    assert page.rows == [[0]]


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        ([{"column": "n"}], [2, 3, 0, 4, 1]),
        ([{"column": "n", "descending": True}], [4, 0, 3, 2, 1]),
        ([{"column": "f", "descending": True}], [4, 0, 3, 1, 2]),
        ([{"column": "kind"}], [1, 0, 2, 3, 4]),
        ([{"column": "*", "descending": True}], [1, 3, 0, 2, 4]),
        ([{"column": "*"}, {"column": "d", "descending": True}], [4, 2, 0, 3, 1]),
    ],
)
def test_sorting_puts_blanks_last_and_keeps_ties_in_file_order(
    engine: Engine, dataset: str, keys: list[JsonValue], expected: list[int]
) -> None:
    """Missing values and NaN come last in both directions."""
    page = engine.page(dataset, sort=keys)
    assert page.row_ids == expected
    dates = [row[4] for row in page.rows]
    assert dates == [f"2024-01-0{row_id + 1}" for row_id in expected]


def test_sorted_pages_join_up(engine: Engine, dataset: str) -> None:
    """Pages of a filtered, sorted view neither repeat nor skip a row."""
    pages = [
        engine.page(
            dataset,
            filters=[where("d", "gt", "2024-01-01")],
            sort=[{"column": "*"}],
            offset=offset,
            limit=2,
        )
        for offset in (0, 2, 4)
    ]
    assert [page.row_ids for page in pages] == [[2, 4], [1, 3], []]


def test_unknown_and_unsortable_columns_are_rejected(
    engine: Engine, dataset: str
) -> None:
    """Both failures have their own code."""
    unknown: list[dict[str, JsonValue]] = [
        {"filters": [where("missing", "eq", 1)]},
        {"sort": [{"column": "missing"}]},
        {"sort": [{"column": "__row_id"}]},
    ]
    for parameters in unknown:
        result = engine.read(dataset, **parameters)
        assert error_code(result) is ErrorCode.COLUMN_NOT_FOUND
    nested = engine.read(dataset, sort=[{"column": "list"}])
    assert error_code(nested) is ErrorCode.INVALID_SORT
