"""Correlations agree with their definitions and explain what is undefined."""

import math
from itertools import combinations
from pathlib import Path

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.correlate import CorrelationData, Pair, correlate
from tests.engine import Engine, error_code

NUMBERS = pl.DataFrame({
    "x": [1, 2, 3, 4],
    "up": [2, 4, 6, 8],
    "curve": [1, 8, 27, 64],
    "name": ["a", "b", "c", "d"],
})
ROWS = st.lists(
    st.tuples(st.integers(0, 6), st.integers(0, 6), st.none() | st.integers(0, 6)),
    max_size=40,
)


def check_progress(_step: str, fraction: float | None) -> None:
    """Accept only a possible share of the work."""
    assert fraction is None or 0 <= fraction < 1


def pairs_of(table: pl.DataFrame, method: str = "pearson") -> list[Pair]:
    """Correlate every column of a table."""
    return correlate(table, table.columns, method, check_progress)


def submit(engine: Engine, dataset: str, **parameters: JsonValue) -> OperationResult:
    """Request correlations."""
    return engine.interconnect.submit(
        engine.request("dataset.correlate", parameters, dataset, 1)
    )


def correlation(
    engine: Engine, dataset: str, **parameters: JsonValue
) -> CorrelationData:
    """Request correlations that must succeed."""
    return CorrelationData.model_validate(submit(engine, dataset, **parameters).data)


def test_known_correlations(engine: Engine, tmp_path: Path) -> None:
    """Only number columns are compared, each pair once."""
    dataset = engine.load_table(tmp_path, NUMBERS)
    found = correlation(engine, dataset)
    assert (found.method, found.matching_rows) == ("pearson", 4)
    assert found.columns == ["x", "up", "curve"]
    names = [(pair.x, pair.y, pair.rows) for pair in found.pairs]
    assert names == [("x", "up", 4), ("x", "curve", 4), ("up", "curve", 4)]
    assert [pair.value for pair in found.pairs] == pytest.approx([1, 0.95137, 0.95137])
    ranked = correlation(engine, dataset, method="spearman")
    assert [pair.value for pair in ranked.pairs] == pytest.approx([1, 1, 1])


def test_a_pair_uses_rows_filled_in_both() -> None:
    """Rows with a blank on either side are left out."""
    table = pl.DataFrame({"a": [1, 2, None, 4, 9], "b": [2, 1, 7, None, 5]})
    straight, ranked = pairs_of(table)[0], pairs_of(table, "spearman")[0]
    assert (straight.rows, ranked.rows) == (3, 3)
    assert straight.value == pytest.approx(0.9367659)
    assert ranked.value == pytest.approx(0.5)


@settings(max_examples=80, deadline=None)
@given(ROWS)
def test_ranking_once_agrees_with_ranking_each_pair(
    rows: list[tuple[int, int, int | None]],
) -> None:
    """Shared ranks are only used where they give the same answer."""
    table = pl.DataFrame(rows, schema=dict.fromkeys("abc", pl.Float64), orient="row")
    found = pairs_of(table, "spearman")
    for pair, names in zip(found, combinations("abc", 2), strict=True):
        filled = table.select(names).drop_nulls()
        wanted = filled.select(pl.corr(*names, method="spearman")).item()
        assert pair.rows == filled.height
        assert (pair.value is None) == (wanted is None or math.isnan(wanted))
        assert pair.value is None or pair.value == pytest.approx(wanted, abs=1e-9)
        assert pair.value is None or -1 <= pair.value <= 1


def test_undefined_pairs_say_why() -> None:
    """No undefined value is reported as a number."""
    same = pl.DataFrame({"a": [0.1] * 3, "b": [1, 2, 4]})
    endless = pl.DataFrame({"a": [1.0, 2.0, math.inf], "b": [1, 2, 3]})
    apart = pl.DataFrame({"a": [1, 2, None], "b": [None, 1, 2]})
    found = [pairs_of(table)[0] for table in (same, endless, apart)]
    assert [pair.reason for pair in found] == ["constant", "infinite", "too_few"]
    assert [pair.value for pair in found] == [None] * 3
    assert pairs_of(endless, "spearman")[0].value == pytest.approx(1)


def test_only_the_first_columns_are_compared(engine: Engine, tmp_path: Path) -> None:
    """A wide table is limited, and says so."""
    table = pl.DataFrame({f"c{index}": [index, 1, 2] for index in range(31)})
    result = submit(engine, engine.load_table(tmp_path, table))
    assert result.warnings == ["Compared the first 30 of 31 number columns."]
    found = CorrelationData.model_validate(result.data)
    assert (len(found.columns), len(found.pairs)) == (30, 435)


def test_unusual_names_nan_and_filters(engine: Engine, tmp_path: Path) -> None:
    """Names are literal, NaN counts as blank and filters apply."""
    table = pl.DataFrame({
        "*": [1, 2, 3, 4],
        "value": [1.0, 2.0, math.nan, 9.0],
        "1": [4, 3, 2, 1],
    })
    dataset = engine.load_table(tmp_path, table)
    found = correlation(engine, dataset)
    assert [pair.rows for pair in found.pairs] == [3, 4, 3]
    assert found.pairs[1].value == pytest.approx(-1)
    none: JsonValue = [{"column": "*", "operator": "gt", "value": 9}]
    empty = correlation(engine, dataset, filters=none)
    assert empty.matching_rows == 0
    assert [pair.reason for pair in empty.pairs] == ["too_few"] * 3


def test_a_table_without_numbers_has_no_pairs(engine: Engine, tmp_path: Path) -> None:
    """The rows are still counted."""
    dataset = engine.load_table(tmp_path, NUMBERS.select("name"))
    found = correlation(engine, dataset)
    assert (found.matching_rows, found.columns, found.pairs) == (4, [], [])


def test_problems_are_reported(engine: Engine, tmp_path: Path) -> None:
    """Bad filters are refused before any work starts."""
    dataset = engine.load_table(tmp_path, NUMBERS)
    unknown: JsonValue = [{"column": "missing", "operator": "is_null"}]
    bad: JsonValue = [{"column": "x", "operator": "eq", "value": "cheap"}]
    codes = [
        error_code(submit(engine, dataset, filters=filters))
        for filters in (unknown, bad)
    ]
    assert codes == [ErrorCode.COLUMN_NOT_FOUND, ErrorCode.INVALID_FILTER]


@pytest.mark.parametrize("scale", [1.0, 1e155, 1e-200, 1.7e307])
def test_the_scale_of_values_does_not_matter(scale: float) -> None:
    """Extreme values do not turn a correlation into zero."""
    right = [scale, 2 * scale, -scale, 5 * scale]
    found = pairs_of(pl.DataFrame({"a": [1, 2, 3, 4], "b": right}))[0]
    assert found.value == pytest.approx(0.46475800)


@pytest.mark.parametrize("start", [8 * 10**15, 2**60])
@pytest.mark.parametrize("method", ["pearson", "spearman"])
@pytest.mark.parametrize("blank", [[], [None]])
def test_a_small_spread_among_large_values_counts(
    start: int, method: str, blank: list[None]
) -> None:
    """Large integers keep their differences, with and without blanks."""
    steps = list(range(1000))
    left = [start + step for step in steps]
    table = pl.DataFrame({"a": left + blank, "b": steps + blank})
    found = pairs_of(table, method)[0]
    assert found.value == pytest.approx(1, abs=1e-12)


def test_nearly_equal_values_are_not_constant() -> None:
    """The smallest possible difference still counts."""
    table = pl.DataFrame({
        "a": [0.1] * 6 + [math.nextafter(0.1, 1)],
        "b": [1, 2, 3, 4, 5, 6, 8],
    })
    flags = [0.0] * 6 + [1.0]
    wanted = pairs_of(table.with_columns(a=pl.Series(flags)))[0].value
    assert pairs_of(table)[0].value == pytest.approx(wanted)
