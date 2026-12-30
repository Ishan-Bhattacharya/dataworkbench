"""Charts are calculated by the engine, and every limit is stated."""

import math
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.chart import ChartData, Series
from tests.engine import Engine, error_code

LARGE = 2**62
ORDERS = pl.DataFrame({
    "region": ["East", "West", "East", "North", "South", "South", "East", None],
    "qty": [2, 1, 3, 5, 1, 1, 2, 4],
    "price": [250, 450, None, 120, 800, 800, 320, 150],
    "noisy": [1.0, math.nan, math.inf, None, 3.0, 2.0, 2.0, 2.0],
    "large": [LARGE] * 8,
    "day": [date(2024, 1, 1 + day // 2) for day in range(8)],
    "clock": [time(hour) for hour in range(8)],
    "list": [[1]] * 8,
    "blank": pl.Series([None] * 8, dtype=pl.Float64),
    "huge": [-1.7e308, 1.7e308, *[0.0] * 6],
    "*": range(8),
})


def add(engine: Engine, folder: Path, table: pl.DataFrame) -> str:
    """Import a table."""
    source = folder / "table.parquet"
    table.write_parquet(source)
    return engine.load_id(source)


@pytest.fixture
def orders(engine: Engine, tmp_path: Path) -> str:
    """Import the example table."""
    return add(engine, tmp_path, ORDERS)


def submit(
    engine: Engine, dataset: str, *filters: JsonValue, **chart: JsonValue
) -> OperationResult:
    """Request a chart."""
    parameters: dict[str, JsonValue] = {"chart": chart, "filters": list(filters)}
    request = engine.request("dataset.chart", parameters, dataset, 1)
    return engine.interconnect.submit(request)


def draw(
    engine: Engine, dataset: str, *filters: JsonValue, **chart: JsonValue
) -> tuple[ChartData, str]:
    """Request a chart that must succeed, with its notes as one text."""
    result = submit(engine, dataset, *filters, **chart)
    assert result.error is None
    return ChartData.model_validate(result.data), " ".join(result.warnings)


def points(series: Series) -> dict[JsonValue, JsonValue]:
    """Pair the positions of a series with its values."""
    return dict(zip(map(str, series.x), series.y, strict=True))


def test_bars_show_the_largest_first(engine: Engine, orders: str) -> None:
    """Totals per region match the design mockup."""
    chart, notes = draw(
        engine, orders, kind="bar", x="region", y="price", measure="sum"
    )
    assert chart.axis == "category"
    assert chart.categories == ["South", "East", "West", "North"]
    [bars] = chart.series
    assert points(bars) == {"South": 1600, "East": 570, "West": 450, "North": 120}
    assert (chart.matching_rows, chart.plotted_rows) == (8, 6)
    assert "Left out 2 of 8 rows" in notes


@pytest.mark.parametrize(
    ("measure", "expected"),
    [("mean", 285), ("median", 285), ("min", 250), ("max", 320)],
)
def test_each_measure(engine: Engine, orders: str, measure: str, expected: int) -> None:
    """East has the prices 250 and 320."""
    chart, _ = draw(engine, orders, kind="bar", x="region", y="price", measure=measure)
    assert points(chart.series[0])["East"] == expected


def test_counting_needs_no_value_column(engine: Engine, orders: str) -> None:
    """Rows are counted even where other columns are blank."""
    chart, _ = draw(engine, orders, kind="bar", x="region", measure="count")
    assert points(chart.series[0]) == {"East": 3, "South": 2, "North": 1, "West": 1}


def test_a_chart_follows_the_filters(engine: Engine, orders: str) -> None:
    """Only matching rows are drawn."""
    rule: JsonValue = {"column": "qty", "operator": "ge", "value": 3}
    chart, _ = draw(engine, orders, rule, kind="bar", x="region", measure="count")
    assert points(chart.series[0]) == {"East": 1, "North": 1}
    assert chart.matching_rows == 3


def test_numbered_categories_keep_their_order(engine: Engine, orders: str) -> None:
    """Quantities and dates read from low to high, not by size."""
    chart, _ = draw(engine, orders, kind="bar", x="qty", measure="count")
    assert chart.categories == [1, 2, 3, 4, 5]


def test_large_totals_stay_exact(engine: Engine, orders: str) -> None:
    """Sums beyond 64 bits are sent as text."""
    chart, _ = draw(engine, orders, kind="bar", x="day", y="large", measure="sum")
    assert chart.series[0].y == [str(LARGE * 2)] * 4


def test_only_the_largest_categories_are_kept(engine: Engine, tmp_path: Path) -> None:
    """The panel says how many categories are missing."""
    names = [f"c{index:02}" for index in range(40) for _ in range(index + 1)]
    dataset = add(engine, tmp_path, pl.DataFrame({"name": names}))
    chart, notes = draw(engine, dataset, kind="bar", x="name", measure="count")
    assert chart.categories == [f"c{index:02}" for index in range(39, 9, -1)]
    assert chart.plotted_rows == sum(range(11, 41))
    assert "largest 30 of 40 categories" in notes


def test_colours_split_the_bars(engine: Engine, orders: str) -> None:
    """A blank colour is a group of its own."""
    chart, _ = draw(
        engine, orders, kind="bar", x="qty", measure="count", color="region"
    )
    names = [series.name for series in chart.series]
    assert names == [None, "East", "North", "South", "West"]
    assert {series.group for series in chart.series} == {"value"}
    assert points(chart.series[1]) == {"2": 2, "3": 1}


def test_rare_colours_are_grouped(engine: Engine, tmp_path: Path) -> None:
    """The grouped series is distinct from a real value called Other."""
    colours = ["Other", *"abcdefg"] * 2 + ["y", "z"]
    table = pl.DataFrame({"x": ["one"] * 18, "colour": colours})
    dataset = add(engine, tmp_path, table)
    chart, notes = draw(
        engine, dataset, kind="bar", x="x", measure="count", color="colour"
    )
    assert [series.name for series in chart.series] == ["Other", *"abcdefg", None]
    assert [series.group for series in chart.series] == ["value"] * 8 + ["other"]
    assert [series.y for series in chart.series] == [[2]] * 9
    assert "8 most common of 10 values of colour" in notes


def test_lines_follow_time(engine: Engine, orders: str) -> None:
    """Each day becomes one point, in order."""
    chart, notes = draw(engine, orders, kind="line", x="day", y="qty", measure="sum")
    assert chart.axis == "time"
    assert chart.series[0].x == [f"2024-01-0{day}" for day in range(1, 5)]
    assert chart.series[0].y == [3, 8, 2, 6]
    assert not notes


def test_long_time_lines_use_wider_intervals(engine: Engine, tmp_path: Path) -> None:
    """Ten years of days become weeks or months, and no row is lost."""
    days = [date(2014, 1, 1) + timedelta(days=day) for day in range(3650)]
    dataset = add(engine, tmp_path, pl.DataFrame({"day": days}))
    chart, notes = draw(engine, dataset, kind="line", x="day", measure="count")
    assert chart.series[0].x[1] == "2014-02-01"
    assert chart.series[0].y[:2] == [31, 28]
    assert "intervals of 1 month" in notes
    assert chart.plotted_rows == 3650


def test_zoned_moments_are_grouped(engine: Engine, tmp_path: Path) -> None:
    """Grouping keeps the time zone of the column."""
    start = datetime(2024, 1, 1, tzinfo=UTC)
    moments = [start + timedelta(seconds=step) for step in range(2000)]
    column = pl.Series(moments).dt.convert_time_zone("Asia/Kolkata")
    dataset = add(engine, tmp_path, pl.DataFrame({"at": column}))
    chart, notes = draw(engine, dataset, kind="line", x="at", measure="count")
    assert chart.series[0].x[0] == "2024-01-01T05:30:00+05:30"
    assert "intervals of 10 seconds" in notes


def test_long_number_lines_use_round_intervals(engine: Engine, tmp_path: Path) -> None:
    """Whole numbers are grouped by a step of 1, 2 or 5 times a power of ten."""
    dataset = add(engine, tmp_path, pl.DataFrame({"x": range(1001)}))
    chart, notes = draw(engine, dataset, kind="line", x="x", measure="count")
    assert chart.series[0].x[:3] == [0, 2, 4]
    assert "intervals of 2" in notes


def test_scatter_draws_every_pair(engine: Engine, orders: str) -> None:
    """Rows keep their values; the same column may be used twice."""
    chart, _ = draw(engine, orders, kind="scatter", x="price", y="qty")
    assert chart.series[0].x == [250, 450, 120, 800, 800, 320, 150]
    same, _ = draw(engine, orders, kind="scatter", x="*", y="*", color="*")
    assert same.plotted_rows == 8


def test_scatter_samples_large_tables(engine: Engine, tmp_path: Path) -> None:
    """The same request always draws the same points."""
    dataset = add(engine, tmp_path, pl.DataFrame({"x": range(6000)}))
    first, notes = draw(engine, dataset, kind="scatter", x="x", y="x")
    second, _ = draw(engine, dataset, kind="scatter", x="x", y="x")
    assert first == second
    assert first.plotted_rows == len(set(map(str, first.series[0].x))) == 5000
    assert "sample of 5,000 of 6,000 rows" in notes


def test_histogram_colours_share_their_bars(engine: Engine, orders: str) -> None:
    """Every colour is counted over the same intervals."""
    chart, _ = draw(engine, orders, kind="histogram", x="price", color="region")
    assert len({tuple(map(str, series.x)) for series in chart.series}) == 1
    assert len({tuple(map(str, series.x_end)) for series in chart.series}) == 1
    assert sum(sum(map(int, map(str, part.y))) for part in chart.series) == 7


def test_nan_and_infinity_are_left_out(engine: Engine, orders: str) -> None:
    """They have no place on an axis."""
    chart, notes = draw(engine, orders, kind="histogram", x="noisy")
    assert chart.plotted_rows == 5
    assert "Left out 3 of 8 rows" in notes


def test_nothing_to_draw_is_an_empty_chart(engine: Engine, orders: str) -> None:
    """A blank column gives no series, for every kind."""
    charts: list[dict[str, JsonValue]] = [
        {"kind": "histogram", "x": "blank"},
        {"kind": "scatter", "x": "blank", "y": "qty", "color": "region"},
        {"kind": "line", "x": "blank", "measure": "count"},
        {"kind": "bar", "x": "blank", "measure": "count"},
    ]
    for wanted in charts:
        chart, _ = draw(engine, orders, **wanted)
        assert (chart.series, chart.plotted_rows) == ([], 0)


@pytest.mark.parametrize(
    "chart",
    [
        {"kind": "bar", "x": "region", "y": "region", "measure": "sum"},
        {"kind": "bar", "x": "region", "measure": "sum"},
        {"kind": "bar", "x": "list", "measure": "count"},
        {"kind": "bar", "x": "region", "measure": "count", "color": "list"},
        {"kind": "line", "x": "region", "measure": "count"},
        {"kind": "line", "x": "clock", "measure": "count"},
        {"kind": "scatter", "x": "day", "y": "qty"},
        {"kind": "histogram", "x": "region"},
        {"kind": "histogram", "x": "huge"},
    ],
)
def test_unsuitable_columns_are_refused(
    engine: Engine, orders: str, chart: dict[str, JsonValue]
) -> None:
    """The error names the problem instead of drawing something wrong."""
    result = submit(engine, orders, **chart)
    assert error_code(result) == ErrorCode.INVALID_CHART


def test_an_unknown_column_is_refused(engine: Engine, orders: str) -> None:
    """Columns can disappear after an undo."""
    result = submit(engine, orders, kind="histogram", x="gone")
    assert error_code(result) == ErrorCode.COLUMN_NOT_FOUND
