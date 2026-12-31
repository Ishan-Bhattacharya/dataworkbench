"""A mark of a chart leads to exactly the rows it was calculated from."""

from base64 import b64decode
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.chart import ChartData
from dataworkbench.operations.chart_rows import ChartRowsData, packed
from tests.engine import Engine, error_code

ROWS = 6000
START = datetime(2024, 1, 1, tzinfo=UTC)
TABLE = pl.DataFrame({
    "id": range(ROWS),
    "name": [f"n{row % 40}" for row in range(ROWS)],
    "color": [[None, "a", "b"][row % 3] for row in range(ROWS)],
    "shade": [f"s{row % 11}" for row in range(ROWS)],
    "value": [float(row * 7919 % 1000) / 7 for row in range(ROWS)],
    "gap": [[row, None][row % 5 == 0] for row in range(ROWS)],
    "same": [1.5] * ROWS,
    "at": [START + timedelta(minutes=row) for row in range(ROWS)],
})
CHARTS: list[dict[str, JsonValue]] = [
    {"kind": "bar", "x": "name", "measure": "count"},
    {"kind": "bar", "x": "name", "measure": "count", "color": "color"},
    {"kind": "bar", "x": "color", "measure": "count", "color": "shade"},
    {"kind": "line", "x": "value", "measure": "count", "color": "color"},
    {"kind": "line", "x": "id", "measure": "count"},
    {"kind": "line", "x": "at", "measure": "count", "color": "shade"},
    {"kind": "histogram", "x": "value", "color": "color"},
    {"kind": "histogram", "x": "same"},
    {"kind": "histogram", "x": "gap"},
]


@pytest.fixture
def table(engine: Engine, tmp_path: Path) -> str:
    """Import the example table."""
    return engine.load_table(tmp_path, TABLE)


def draw(engine: Engine, dataset: str, chart: JsonValue) -> ChartData:
    """Request a chart that must succeed."""
    request = engine.request("dataset.chart", {"chart": chart}, dataset, 1)
    return ChartData.model_validate(engine.interconnect.submit(request).data)


def submit(
    engine: Engine,
    dataset: str,
    chart: JsonValue,
    marks: JsonValue,
    **view: JsonValue,
) -> OperationResult:
    """Request the rows behind some marks."""
    parameters: dict[str, JsonValue] = {"chart": chart, "marks": marks, **view}
    return engine.interconnect.submit(
        engine.request("dataset.chart_rows", parameters, dataset, 1)
    )


def positions(result: OperationResult) -> list[int]:
    """Unpack the places of the selected rows in the grid."""
    assert result.error is None
    data = ChartRowsData.model_validate(result.data)
    mask = b64decode(data.mask)
    found = [
        row for row in range(data.matching_rows) if mask[row // 8] >> (row % 8) & 1
    ]
    assert len(found) == data.selected_rows
    assert len(mask) == (data.matching_rows + 7) // 8
    return found


def mark(chart: ChartData, series: int, point: int) -> dict[str, JsonValue]:
    """Choose a point as the interface does."""
    return {"series": series, "point": point, "x": chart.series[series].x[point]}


@pytest.mark.parametrize("length", [0, 1, 7, 8, 9, 23])
def test_bits_are_packed_lowest_first(length: int) -> None:
    """Every length unpacks to the same flags."""
    flags = [place % 3 == 0 for place in range(length)]
    mask = b64decode(packed(pl.Series(flags, dtype=pl.Boolean)))
    assert [mask[at // 8] >> (at % 8) & 1 == 1 for at in range(length)] == flags


@pytest.mark.parametrize("chart", CHARTS)
def test_marks_cover_the_rows_they_count(
    engine: Engine, table: str, chart: JsonValue
) -> None:
    """The count drawn at a mark is the number of rows selected."""
    drawn = draw(engine, table, chart)
    last = len(drawn.series) - 1
    middle = len(drawn.series[last].x) // 2
    for series, point in {(0, 0), (last, middle)}:
        found = positions(submit(engine, table, chart, [mark(drawn, series, point)]))
        assert len(found) == drawn.series[series].y[point]


@pytest.mark.parametrize("chart", CHARTS)
def test_all_marks_cover_every_drawn_row(
    engine: Engine, table: str, chart: JsonValue
) -> None:
    """No row is missed and none is counted twice."""
    drawn = draw(engine, table, chart)
    marks: list[JsonValue] = [
        mark(drawn, series, point)
        for series in range(len(drawn.series))
        for point in range(len(drawn.series[series].x))
    ]
    assert len(positions(submit(engine, table, chart, marks))) == drawn.plotted_rows


def test_the_right_rows_in_the_order_of_the_grid(engine: Engine, table: str) -> None:
    """Filters and sorting move the selection with the rows."""
    chart: JsonValue = {"kind": "bar", "x": "name", "measure": "count"}
    rules: JsonValue = [{"operator": "lt", "column": "id", "value": 100}]
    request = engine.request(
        "dataset.chart", {"chart": chart, "filters": rules}, table, 1
    )
    drawn = ChartData.model_validate(engine.interconnect.submit(request).data)
    chosen: JsonValue = [mark(drawn, 0, 0)]
    name = drawn.series[0].x[0]
    down: JsonValue = [{"column": "id", "descending": True}]
    found = positions(submit(engine, table, chart, chosen, filters=rules, sort=down))
    ids = TABLE["id"].to_list()[99::-1]
    assert [TABLE["name"][ids[at]] for at in found] == [name] * len(found)
    assert len(found) == drawn.series[0].y[0]


def test_a_sampled_point_is_one_row(engine: Engine, table: str) -> None:
    """Points of a scatter chart are rows, even with equal values."""
    chart: JsonValue = {"kind": "scatter", "x": "same", "y": "id", "color": "color"}
    drawn = draw(engine, table, chart)
    chosen = [mark(drawn, 1, 3), mark(drawn, 2, 5)]
    found = positions(submit(engine, table, chart, [*chosen]))
    assert found == sorted([
        int(str(drawn.series[1].y[3])),
        int(str(drawn.series[2].y[5])),
    ])


@pytest.mark.parametrize(
    "wrong",
    [
        {"series": 0, "point": 0, "x": "other"},
        {"series": 9, "point": 0, "x": "n0"},
        {"series": 0, "point": 99, "x": "n0"},
    ],
)
def test_marks_of_another_chart_are_refused(
    engine: Engine, table: str, wrong: JsonValue
) -> None:
    """Wrong rows are never shown for an outdated chart."""
    result = submit(engine, table, CHARTS[0], [wrong])
    assert error_code(result) is ErrorCode.CHART_CHANGED


def test_marks_of_an_empty_chart_are_refused(engine: Engine, table: str) -> None:
    """A chart without points has no marks."""
    nothing: JsonValue = [{"operator": "lt", "column": "id", "value": 0}]
    old: JsonValue = [{"series": 0, "point": 0, "x": "n0"}]
    result = submit(engine, table, CHARTS[0], old, filters=nothing)
    assert error_code(result) is ErrorCode.CHART_CHANGED


def test_unknown_sort_columns(engine: Engine, table: str) -> None:
    """The order must name a real column."""
    chosen: JsonValue = [mark(draw(engine, table, CHARTS[0]), 0, 0)]
    result = submit(engine, table, CHARTS[0], chosen, sort=[{"column": "gone"}])
    assert error_code(result) is ErrorCode.COLUMN_NOT_FOUND


def test_rows_that_the_grid_hides_are_counted(engine: Engine, table: str) -> None:
    """A chart may cover rows that the filters of the grid leave out."""
    chart: JsonValue = {"kind": "bar", "x": "name", "measure": "count"}
    drawn = draw(engine, table, chart)
    chosen: JsonValue = [mark(drawn, 0, 0)]
    shown: JsonValue = [{"operator": "lt", "column": "id", "value": 100}]
    result = submit(engine, table, chart, chosen, grid_filters=shown)
    name = drawn.series[0].x[0]
    expected = [row for row in range(100) if TABLE["name"][row] == name]
    assert positions(result) == expected
    data = ChartRowsData.model_validate(result.data)
    assert data.matching_rows == 100
    assert data.selected_rows + data.hidden_rows == drawn.series[0].y[0]
    unknown: JsonValue = [{"operator": "is_null", "column": "gone"}]
    refused = submit(engine, table, chart, chosen, grid_filters=unknown)
    assert error_code(refused) is ErrorCode.COLUMN_NOT_FOUND
