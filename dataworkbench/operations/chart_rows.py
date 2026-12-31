"""Find the rows behind chosen marks of a chart."""

from base64 import b64encode

import polars as pl
from pydantic import Field, JsonValue

from dataworkbench.contracts import (
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.operations.chart import (
    SLOT,
    Calculated,
    ChartParameters,
    X,
    calculate,
)
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import Filter, SortKey, visible_row_ids

MAX_MARKS = 5000
BYTE = 8
BIT = "bit"


class Mark(Contract):
    """One point of a chart, by its place. `x` proves that the chart is the same."""

    series: int = Field(ge=0)
    point: int = Field(ge=0)
    x: JsonValue


class ChartRowsParameters(ChartParameters):
    """The chart as it was drawn, the chosen marks, and what the grid shows.

    Without `grid_filters` the grid has the filters of the chart.
    """

    marks: list[Mark] = Field(min_length=1, max_length=MAX_MARKS)
    sort: list[SortKey] = Field(default_factory=list[SortKey])
    grid_filters: list[Filter] | None = None


class ChartRowsData(Contract):
    """One bit for each row of the grid in display order, lowest bit first."""

    matching_rows: int
    selected_rows: int
    hidden_rows: int
    mask: str


def packed(flags: pl.Series) -> str:
    """Pack booleans into bytes, encoded as text."""
    padding = pl.repeat(value=False, n=-len(flags) % BYTE, eager=True)
    bits = pl.concat([flags, padding]).cast(pl.UInt8).to_frame(BIT)
    places = [
        pl.col(BIT).gather_every(BYTE, place) * pl.lit(2**place, dtype=pl.UInt8)
        for place in range(BYTE)
    ]
    whole = bits.select(pl.sum_horizontal(places).cast(pl.UInt8)).to_series()
    return b64encode(bytes(whole.to_list())).decode()


def is_drawn(chart: Calculated, mark: Mark) -> bool:
    """Tell whether a mark is part of the chart."""
    series = chart.data.series
    if mark.series >= len(series) or mark.point >= len(series[mark.series].x):
        return False
    return series[mark.series].x[mark.point] == mark.x


def rows_behind(chart: Calculated, marks: list[Mark]) -> pl.Series:
    """Return the identifiers of the rows that the marks were calculated from."""
    if not all(is_drawn(chart, mark) for mark in marks):
        raise OperationFailedError(
            ErrorCode.CHART_CHANGED, "The chart has changed. Select the marks again."
        )
    drawing = chart.drawing
    chosen = pl.concat(
        drawing.marks[mark.series].slice(mark.point, 1) for mark in marks
    )
    return drawing.rows.join(chosen, on=[X, SLOT], how="semi").get_column(ROW_ID)


def chart_rows(context: ExecutionContext, parameters: ChartRowsParameters) -> Outcome:
    """Mark the rows of the grid that belong to the chosen marks."""
    version = context.require_target()
    filters = parameters.grid_filters
    if filters is None:
        filters = parameters.filters
    _ = version.select([item.column for item in (*filters, *parameters.sort)])
    found = rows_behind(calculate(context, parameters), parameters.marks)
    path = context.storage.version_path(version.dataset_id, version.number)
    shown = visible_row_ids(pl.scan_parquet(path), filters, parameters.sort)
    flags = shown.is_in(found.implode())
    selected = int(flags.sum())
    data = ChartRowsData(
        matching_rows=len(shown),
        selected_rows=selected,
        hidden_rows=len(found) - selected,
        mask=packed(flags),
    )
    return Outcome(data.model_dump(mode="json"), version.dataset_id)


CHART_ROWS = OperationDefinition(
    "dataset.chart_rows", 1, EffectType.READ, ChartRowsParameters, chart_rows
)
