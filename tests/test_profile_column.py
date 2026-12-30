"""Profiles report exact statistics for one column of the filtered rows."""

import math
import statistics
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.profile_column import ProfileData, summarise
from tests.engine import Engine, error_code

LARGE = 2**62
NO_SHAPE = "Skewness and kurtosis are not available:"
BERLIN = ZoneInfo("Europe/Berlin")
TABLE = pl.DataFrame({
    "price": [250, 450, None, 120, 800, 800, 320, 150],
    "region": ["East", "West", "East", "North", "South", "South", "East", None],
    "noisy": [1.0, math.nan, math.inf, None, 3.0, 2.0, 2.0, 2.0],
    "large": [LARGE] * 8,
    "money": [Decimal("0.10")] * 7 + [Decimal("0.30")],
    "day": [date(2024, 1, day) for day in range(1, 9)],
    "ok": [True, True, False, None, True, True, True, True],
    "kind": pl.Series(["b", "a"] * 4, dtype=pl.Categorical),
    "list": [[1]] * 7 + [None],
    "raw": [b"\x01"] * 8,
    "wait": [timedelta(hours=hour) for hour in range(8)],
    "nothing": pl.Series([None] * 8, dtype=pl.Null),
    "blank": pl.Series([None] * 8, dtype=pl.Float64),
    "*": range(8),
})


@pytest.fixture
def dataset(engine: Engine, tmp_path: Path) -> str:
    """Import the example table."""
    source = tmp_path / "orders.parquet"
    TABLE.write_parquet(source)
    return engine.load_id(source)


def submit(
    engine: Engine, dataset: str, column: str, *filters: JsonValue
) -> OperationResult:
    """Request a profile."""
    parameters: dict[str, JsonValue] = {"column": column, "filters": list(filters)}
    request = engine.request("dataset.profile_column", parameters, dataset, 1)
    return engine.interconnect.submit(request)


def profile(
    engine: Engine, dataset: str, column: str, *filters: JsonValue
) -> ProfileData:
    """Request a profile that must succeed."""
    return ProfileData.model_validate(submit(engine, dataset, column, *filters).data)


def top(found: ProfileData) -> list[tuple[JsonValue, int]]:
    """Return the most common values as pairs."""
    return [(item.value, item.count) for item in found.top_values]


def test_the_profile_matches_the_design_mockup(engine: Engine, dataset: str) -> None:
    """The price column of the wireframe yields the numbers it shows."""
    found = profile(engine, dataset, "price")
    assert (found.count, found.null_count, found.distinct) == (7, 1, 6)
    assert (found.minimum, found.maximum) == (120, 800)
    assert found.numeric is not None
    assert found.numeric.mean == pytest.approx(412.857, abs=0.001)
    assert found.numeric.median == 320
    assert found.numeric.std == pytest.approx(286.11, abs=0.01)
    assert found.numeric.sum == 2890
    assert top(found)[0] == (800, 2)


def test_a_profile_follows_the_filters(engine: Engine, dataset: str) -> None:
    """Only matching rows count."""
    east: JsonValue = {"column": "region", "operator": "eq", "value": "East"}
    found = profile(engine, dataset, "price", east)
    assert (found.matching_rows, found.count, found.null_count) == (3, 2, 1)
    assert found.numeric is not None
    assert found.numeric.sum == 570


def test_nan_and_infinity_are_kept_apart(engine: Engine, dataset: str) -> None:
    """NaN is counted separately and infinity stays out of the histogram."""
    found = profile(engine, dataset, "noisy")
    assert (found.count, found.null_count, found.nan_count) == (6, 1, 1)
    assert (found.minimum, found.maximum, found.distinct) == (1.0, "inf", 4)
    assert found.numeric is not None
    assert found.numeric.mean == "inf"
    assert found.numeric.median == 2.0
    assert sum(part.count for part in found.numeric.histogram) == 5


def test_large_totals_do_not_overflow(engine: Engine, dataset: str) -> None:
    """The sum of 64-bit integers can exceed 64 bits."""
    found = profile(engine, dataset, "large")
    assert found.numeric is not None
    assert found.numeric.sum == str(LARGE * 8)
    assert found.numeric.std == 0
    assert [part.count for part in found.numeric.histogram] == [8]


def test_decimals_stay_exact(engine: Engine, dataset: str) -> None:
    """Fixed-point totals are not rounded through binary fractions."""
    found = profile(engine, dataset, "money")
    assert found.numeric is not None
    assert (found.minimum, found.maximum) == ("0.10", "0.30")
    assert found.numeric.sum == "1.00"
    assert found.numeric.mean == pytest.approx(0.125)


def test_other_types_have_no_numeric_part(engine: Engine, dataset: str) -> None:
    """Text, dates, categories and booleans report range and common values."""
    region = profile(engine, dataset, "region")
    assert region.numeric is None
    assert top(region) == [("East", 3), ("South", 2), ("North", 1), ("West", 1)]
    day = profile(engine, dataset, "day")
    assert (day.minimum, day.maximum) == ("2024-01-01", "2024-01-08")
    assert top(profile(engine, dataset, "ok")) == [(True, 6), (False, 1)]
    assert top(profile(engine, dataset, "kind")) == [("a", 4), ("b", 4)]
    assert profile(engine, dataset, "*").maximum == 7


def test_nested_columns_only_report_counts(engine: Engine, dataset: str) -> None:
    """Lists have no order or common values to show."""
    found = profile(engine, dataset, "list")
    assert (found.count, found.null_count) == (7, 1)
    assert (found.distinct, found.minimum, top(found)) == (None, None, [])


def test_unusual_types_can_be_profiled(engine: Engine, dataset: str) -> None:
    """Parquet files may hold bytes, durations and untyped empty columns."""
    assert top(profile(engine, dataset, "raw")) == [("01", 8)]
    assert profile(engine, dataset, "wait").maximum == "7:00:00"
    nothing = profile(engine, dataset, "nothing")
    assert (nothing.count, nothing.null_count, top(nothing)) == (0, 8, [])


def test_a_column_without_values_is_not_an_error(engine: Engine, dataset: str) -> None:
    """Statistics that need a value are missing rather than zero."""
    found = profile(engine, dataset, "blank")
    assert (found.count, found.null_count, found.distinct) == (0, 8, 0)
    assert found.minimum is None
    assert found.numeric is not None
    assert (found.numeric.mean, found.numeric.std) == (None, None)
    assert found.numeric.histogram == []


def test_problems_are_reported(engine: Engine, dataset: str) -> None:
    """Unknown columns and bad filters keep their usual codes."""
    bad: JsonValue = {"column": "price", "operator": "eq", "value": "cheap"}
    unknown: JsonValue = {"column": "missing", "operator": "is_null"}
    codes = [
        error_code(submit(engine, dataset, "missing")),
        error_code(submit(engine, dataset, "price", unknown)),
        error_code(submit(engine, dataset, "price", bad)),
    ]
    assert codes == [
        ErrorCode.COLUMN_NOT_FOUND,
        ErrorCode.COLUMN_NOT_FOUND,
        ErrorCode.INVALID_FILTER,
    ]


@settings(max_examples=60, deadline=None)
@given(st.lists(st.integers(-(10**6), 10**6), min_size=2, max_size=80))
def test_statistics_agree_with_the_standard_library(values: list[int]) -> None:
    """An independent implementation gives the same answers."""
    found = summarise(pl.Series(values))
    assert found.sum == sum(values)
    assert found.mean == pytest.approx(statistics.fmean(values), abs=1e-6)
    assert found.median == pytest.approx(statistics.median(values))
    assert found.std == pytest.approx(statistics.stdev(values), abs=1e-6)
    assert sum(part.count for part in found.histogram) == len(values)
    assert found.histogram[0].start == min(values)
    assert found.histogram[-1].end == max(values)


def test_a_range_too_wide_for_floats_has_no_histogram() -> None:
    """The bin width would be infinite."""
    assert summarise(pl.Series([-1.7e308, 1.7e308])).histogram == []


def test_numbers_report_spread(engine: Engine, dataset: str) -> None:
    """Percentiles interpolate between the nearest values."""
    numeric = profile(engine, dataset, "price").numeric
    assert numeric is not None
    assert (numeric.q1, numeric.q3, numeric.iqr) == (200, 625, 425)
    assert [numeric.p5, numeric.p95] == pytest.approx([129, 800])
    assert (numeric.zeros, numeric.negatives, numeric.outliers) == (0, 0, 0)


def test_outliers_zeros_and_negatives_are_counted() -> None:
    """An outlier lies more than 1.5 interquartile ranges from the quartiles."""
    found = summarise(pl.Series([0, -1, 1, 2, 3, 100]))
    assert (found.zeros, found.negatives, found.outliers) == (1, 1, 1)
    exact = summarise(pl.Series([Decimal("0.00"), Decimal("-0.01")]))
    assert (exact.zeros, exact.negatives) == (1, 1)


@pytest.mark.parametrize("values", [[0.1] * 3, [1.0, math.inf, 2.0], [LARGE] * 2])
def test_shape_is_missing_when_it_is_undefined(values: list[float]) -> None:
    """Equal and infinite values have no shape."""
    found = summarise(pl.Series(values))
    assert (found.skewness, found.kurtosis) == (None, None)


@pytest.mark.parametrize("start", [0, 8 * 10**15, LARGE])
def test_shape_does_not_depend_on_the_size_of_values(start: int) -> None:
    """A small spread among large values is measured as exactly as any other."""
    found = summarise(pl.Series([start + step for step in (0, 1, 2, 3, 9)]))
    assert found.skewness == pytest.approx(1.1384199577, abs=1e-6)
    wide = summarise(pl.Series([-1.7e308, 0.0, 1.7e308]))
    assert [wide.skewness, wide.kurtosis] == pytest.approx([0, -1.5])


def test_undefined_totals_are_missing() -> None:
    """No statistic is reported as the text nan."""
    found = summarise(pl.Series([-math.inf, 1.0, 2.0, math.inf]))
    assert (found.mean, found.std, found.sum) == (None, None, None)
    assert summarise(pl.Series([0.1] * 7)).std == 0


def test_a_missing_shape_is_explained(engine: Engine, dataset: str) -> None:
    """The warning names the reason."""
    same = submit(engine, dataset, "large").warnings
    assert same == [f"{NO_SHAPE} every value is the same."]
    infinite = submit(engine, dataset, "noisy").warnings
    assert infinite == [
        "Some statistics are not available: the column holds infinite values."
    ]
    assert submit(engine, dataset, "price").warnings == []


@settings(max_examples=60, deadline=None)
@given(st.lists(st.integers(-1000, 1000), min_size=2, max_size=80, unique=True))
def test_shape_matches_its_definition(values: list[int]) -> None:
    """Skewness and kurtosis follow from the central moments."""
    middle = statistics.fmean(values)
    second, third, fourth = (
        statistics.fmean([(value - middle) ** power for value in values])
        for power in (2, 3, 4)
    )
    found = summarise(pl.Series(values))
    assert found.skewness == pytest.approx(third / second**1.5, abs=1e-6)
    assert found.kurtosis == pytest.approx(fourth / second**2 - 3, abs=1e-6)


def test_text_reports_lengths(engine: Engine, tmp_path: Path) -> None:
    """Characters are counted, not bytes, and spaces count as empty."""
    table = pl.DataFrame({"note": ["é", "abc", "", "  ", None]})
    text = profile(engine, engine.load_table(tmp_path, table), "note").text
    assert text is not None
    assert (text.shortest, text.longest, text.mean_length) == (0, 3, 1.5)
    assert text.empty == 2


def test_a_span_measures_elapsed_time(
    engine: Engine, dataset: str, tmp_path: Path
) -> None:
    """The day on which summer time starts lasts 23 hours."""
    assert profile(engine, dataset, "day").span_seconds == 7 * 86400
    assert profile(engine, dataset, "price").span_seconds is None
    moments = [
        datetime(2024, 3, 31, tzinfo=BERLIN),
        datetime(2024, 4, 1, tzinfo=BERLIN),
    ]
    series = pl.Series("at", moments, dtype=pl.Datetime("us", "Europe/Berlin"))
    clock = engine.load_table(tmp_path, series.to_frame())
    assert profile(engine, clock, "at").span_seconds == 23 * 3600


def test_true_values_are_counted(engine: Engine, dataset: str) -> None:
    """Only true/false columns report a share."""
    assert profile(engine, dataset, "ok").true_count == 6
    assert profile(engine, dataset, "price").true_count is None


def test_no_matching_rows_is_not_an_error(engine: Engine, dataset: str) -> None:
    """Every statistic that needs a value is missing."""
    none: JsonValue = {"column": "price", "operator": "gt", "value": 9999}
    numeric = profile(engine, dataset, "price", none).numeric
    assert numeric is not None
    assert (numeric.q1, numeric.p95, numeric.iqr) == (None, None, None)
    assert (numeric.skewness, numeric.outliers, numeric.zeros) == (None, None, 0)
    text = profile(engine, dataset, "region", none).text
    assert text is not None
    assert (text.shortest, text.mean_length, text.empty) == (None, None, 0)
    assert profile(engine, dataset, "day", none).span_seconds is None
    assert profile(engine, dataset, "ok", none).true_count == 0
