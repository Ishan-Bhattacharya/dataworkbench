"""Calculate the points of a chart over the rows that match the filters."""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Annotated, Literal

import polars as pl
from pydantic import Field, JsonValue

from dataworkbench.contracts import (
    ColumnInfo,
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.json_values import to_json
from dataworkbench.operations.profile_column import bin_position, extent, histogram
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import Filter, cells, matching

MAX_CATEGORIES = 30
MAX_COLORS = 8
MAX_LINE_POINTS = 500
MAX_POINTS = 5000
SAMPLE_SEED = 0
X, Y, COLOR, SLOT = "x", "y", "color", "slot"
DAY = 86400.0
INTERVALS = [
    (0.001, "1ms", "1 millisecond"),
    (0.01, "10ms", "10 milliseconds"),
    (0.1, "100ms", "100 milliseconds"),
    (1.0, "1s", "1 second"),
    (10.0, "10s", "10 seconds"),
    (60.0, "1m", "1 minute"),
    (600.0, "10m", "10 minutes"),
    (3600.0, "1h", "1 hour"),
    (6 * 3600.0, "6h", "6 hours"),
    (DAY, "1d", "1 day"),
    (7 * DAY, "1w", "1 week"),
    (30 * DAY, "1mo", "1 month"),
    (91 * DAY, "1q", "3 months"),
    (365 * DAY, "1y", "1 year"),
    (3652 * DAY, "10y", "10 years"),
    (36524 * DAY, "100y", "100 years"),
]

type Measure = Literal["count", "sum", "mean", "median", "min", "max"]


class MeasuredChart(Contract):
    """One value for each position. Only counting works without `y`."""

    kind: Literal["bar", "line"]
    x: str
    measure: Measure
    y: str | None = None
    color: str | None = None


class ScatterChart(Contract):
    """Two number columns against each other."""

    kind: Literal["scatter"]
    x: str
    y: str
    color: str | None = None


class HistogramChart(Contract):
    """How the values of one number column are spread."""

    kind: Literal["histogram"]
    x: str
    color: str | None = None


type Chart = Annotated[
    MeasuredChart | ScatterChart | HistogramChart, Field(discriminator="kind")
]


class ChartParameters(Contract):
    """What to draw, over which rows."""

    chart: Chart
    filters: list[Filter] = Field(default_factory=list[Filter])


class Series(Contract):
    """Points of one colour. `x_end` is only used by histograms."""

    group: Literal["all", "value", "other"]
    name: JsonValue = None
    x: list[JsonValue]
    y: list[JsonValue]
    x_end: list[JsonValue] = Field(default_factory=list[JsonValue])


class ChartData(Contract):
    """Everything needed to draw a chart. `categories` are in display order."""

    axis: Literal["category", "number", "time"]
    matching_rows: int
    plotted_rows: int
    categories: list[JsonValue] = Field(default_factory=list[JsonValue])
    series: list[Series]


@dataclass(frozen=True)
class Group:
    """One colour. A blank value has no name but is not `other`."""

    kind: Literal["all", "value", "other"]
    name: JsonValue = None


@dataclass(frozen=True)
class Rows:
    """Rows to draw. The slot of a row is its position in `groups`."""

    frame: pl.DataFrame
    groups: list[Group]


@dataclass(frozen=True)
class Drawing:
    """Calculated series, the rows they cover and the limits applied.

    `rows` holds each drawn row with the X and SLOT of its mark, and `marks`
    holds the X and SLOT of every point, one frame for each series.
    """

    series: list[Series]
    rows: pl.DataFrame
    marks: list[pl.DataFrame]
    notes: list[str] = field(default_factory=list[str])
    categories: list[JsonValue] = field(default_factory=list[JsonValue])


def refuse(message: str) -> OperationFailedError:
    """Explain why a chart cannot be drawn."""
    return OperationFailedError(ErrorCode.INVALID_CHART, message)


def is_moment(dtype: pl.DataType) -> bool:
    """Tell whether a column holds dates, with or without a time."""
    return dtype.base_type() in {pl.Date, pl.Datetime}


def values_of(frame: pl.DataFrame, column: str) -> list[JsonValue]:
    """Read a column as JSON values."""
    return [to_json(value) for value in frame.get_column(column)]


MEASURES: Mapping[Measure, Callable[[pl.Expr], pl.Expr]] = {
    "sum": pl.Expr.sum,
    "mean": pl.Expr.mean,
    "median": pl.Expr.median,
    "min": pl.Expr.min,
    "max": pl.Expr.max,
}


def measured(measure: Measure, frame: pl.DataFrame) -> pl.Expr:
    """Reduce the rows of a group to one value. Whole-number sums stay exact."""
    if measure == "count":
        return pl.len().alias(Y)
    values = pl.col(Y)
    if measure == "sum" and frame.schema[Y].is_integer():
        values = values.cast(pl.Int128)
    if measure in {"mean", "median"}:
        values = values.cast(pl.Float64)
    return MEASURES[measure](values).alias(Y)


def by_group(rows: Rows) -> list[tuple[Group, pl.DataFrame]]:
    """Split the rows by colour, leaving out colours without rows."""
    parts = [
        rows.frame.filter(pl.col(SLOT) == slot) for slot in range(len(rows.groups))
    ]
    pairs = zip(rows.groups, parts, strict=True)
    return [(group, part) for group, part in pairs if not part.is_empty()]


def marks_of(rows: Rows) -> list[pl.DataFrame]:
    """List the marks of each series, in the order of its points."""
    return [part.select(X, SLOT) for _group, part in by_group(rows)]


def to_series(rows: Rows) -> list[Series]:
    """Turn calculated points into one series for each colour."""
    return [
        Series(
            group=group.kind,
            name=group.name,
            x=values_of(part, X),
            y=values_of(part, Y),
        )
        for group, part in by_group(rows)
    ]


def largest(frame: pl.DataFrame, measure: Measure) -> pl.DataFrame:
    """Choose the categories to show, in display order."""
    totals = frame.group_by(X).agg(measured(measure, frame))
    kept = totals.sort(Y, X, descending=[True, False]).head(MAX_CATEGORIES)
    dtype = frame.schema[X]
    if dtype.is_numeric() or dtype.is_temporal():
        kept = kept.sort(X)
    return kept


def draw_bars(chart: MeasuredChart, rows: Rows) -> Drawing:
    """Calculate one bar for each category and colour."""
    kept = largest(rows.frame, chart.measure)
    found = rows.frame.get_column(X).n_unique()
    notes: list[str] = []
    if found > len(kept):
        notes.append(f"Showing the largest {len(kept)} of {found:,} categories.")
    shown = rows.frame.join(kept.select(X), on=X, how="semi")
    bars = shown.group_by(X, SLOT).agg(measured(chart.measure, shown)).sort(X)
    points = Rows(bars, rows.groups)
    return Drawing(
        to_series(points), shown, marks_of(points), notes, values_of(kept, X)
    )


def round_step(smallest: float) -> float:
    """Round up to 1, 2 or 5 times a power of ten."""
    power = 10.0 ** math.floor(math.log10(smallest))
    steps = [power * factor for factor in (1, 2, 5)]
    return next((step for step in steps if step >= smallest), power * 10)


def time_intervals(frame: pl.DataFrame) -> tuple[pl.Expr, str]:
    """Choose a calendar interval that leaves few enough points."""
    column = pl.col(X)
    span = (column.max() - column.min()).dt.total_milliseconds()
    needed = frame.select(span).item() / 1000 / MAX_LINE_POINTS
    fitting = (item for item in INTERVALS if item[0] >= needed)
    _seconds, every, label = next(fitting, INTERVALS[-1])
    return column.dt.truncate(every), label


def number_intervals(frame: pl.DataFrame) -> tuple[pl.Expr, str]:
    """Choose a round step that leaves few enough points."""
    low, high = extent(frame.get_column(X).cast(pl.Float64))
    step = round_step(high / MAX_LINE_POINTS - low / MAX_LINE_POINTS)
    position = (pl.col(X).cast(pl.Float64) / step).floor() * step
    return position, f"{step:,.10g}"


def shorten(frame: pl.DataFrame) -> tuple[pl.DataFrame, list[str]]:
    """Group neighbouring positions of a line that has too many."""
    if frame.get_column(X).n_unique() <= MAX_LINE_POINTS:
        return frame, []
    choose = number_intervals
    if is_moment(frame.schema[X]):
        choose = time_intervals
    position, label = choose(frame)
    return frame.with_columns(position.alias(X)), [
        f"Points are grouped into intervals of {label}."
    ]


def draw_line(chart: MeasuredChart, rows: Rows) -> Drawing:
    """Calculate one point for each position and colour."""
    frame, notes = shorten(rows.frame)
    points = frame.group_by(X, SLOT).agg(measured(chart.measure, frame)).sort(X)
    drawn = Rows(points, rows.groups)
    return Drawing(to_series(drawn), frame, marks_of(drawn), notes)


def draw_scatter(rows: Rows) -> Drawing:
    """Return the points themselves, or a repeatable sample of many."""
    frame, found = rows.frame, len(rows.frame)
    notes: list[str] = []
    if found > MAX_POINTS:
        numbered = frame.with_row_index("position")
        frame = numbered.sample(MAX_POINTS, seed=SAMPLE_SEED).sort("position")
        notes.append(f"Showing a random sample of {MAX_POINTS:,} of {found:,} rows.")
    named = frame.with_columns(pl.col(ROW_ID).alias(X))
    marks = marks_of(Rows(named, rows.groups))
    return Drawing(to_series(Rows(frame, rows.groups)), named, marks, notes)


def draw_histogram(rows: Rows) -> Drawing:
    """Count each colour over the same intervals."""
    numbers = rows.frame.with_columns(pl.col(X).cast(pl.Float64))
    limits = extent(numbers.get_column(X))
    if not math.isfinite(limits[1] - limits[0]):
        message = "The values are too far apart for a histogram."
        raise refuse(message)
    placed = numbers.with_columns(bin_position(pl.col(X), limits).alias(X))
    series: list[Series] = []
    marks: list[pl.DataFrame] = []
    for group, part in by_group(Rows(numbers, rows.groups)):
        bins = histogram(part.get_column(X), limits)
        series.append(
            Series(
                group=group.kind,
                name=group.name,
                x=[item.start for item in bins],
                y=[item.count for item in bins],
                x_end=[item.end for item in bins],
            )
        )
        slot = part.get_column(SLOT).head(1)
        marks.append(
            pl.DataFrame({X: range(len(bins))}, schema={X: pl.Int64}).with_columns(
                pl.lit(slot.item(), dtype=slot.dtype).alias(SLOT)
            )
        )
    return Drawing(series, placed, marks)


def draw(chart: Chart, rows: Rows) -> Drawing:
    """Calculate a chart of rows that can all be placed on its axes."""
    if isinstance(chart, ScatterChart):
        return draw_scatter(rows)
    if isinstance(chart, HistogramChart):
        return draw_histogram(rows)
    if chart.kind == "line":
        return draw_line(chart, rows)
    return draw_bars(chart, rows)


def with_colors(frame: pl.DataFrame, color: str | None) -> tuple[Rows, list[str]]:
    """Give every row a colour, grouping the rare ones."""
    if color is None:
        return Rows(frame.with_columns(pl.lit(0).alias(SLOT)), [Group("all")]), []
    counted = frame.group_by(COLOR).len("rows")
    ranked = counted.sort("rows", COLOR, descending=[True, False])
    slots = ranked.head(MAX_COLORS).sort(COLOR).with_row_index(SLOT).drop("rows")
    groups = [Group("value", name) for name in values_of(slots, COLOR)]
    joined = frame.join(
        slots, on=COLOR, how="left", nulls_equal=True, maintain_order="left"
    )
    rows = Rows(
        joined.with_columns(pl.col(SLOT).fill_null(MAX_COLORS)),
        [*groups, Group("other")],
    )
    if len(counted) <= MAX_COLORS:
        return Rows(rows.frame, groups), []
    note = (
        f"Colours show the {MAX_COLORS} most common of {len(counted):,} values"
        f" of {color}. The rest are grouped as other."
    )
    return rows, [note]


def usable(column: str, dtype: pl.DataType) -> pl.Expr:
    """Keep cells that have a place on an axis."""
    filled = pl.col(column).is_not_null()
    if dtype.is_float():
        return filled & pl.col(column).is_finite()
    return filled


def check_position(chart: Chart, column: ColumnInfo, dtype: pl.DataType) -> None:
    """Refuse a horizontal column that the kind of chart cannot place."""
    if chart.kind == "bar" and not dtype.is_nested():
        return
    if chart.kind == "line" and is_moment(dtype):
        return
    if dtype.is_numeric() and chart.kind != "bar":
        return
    message = f"A {chart.kind} chart cannot use {column.name} ({dtype}) across."
    raise refuse(message)


def chosen_columns(chart: Chart) -> dict[str, str]:
    """Name the column behind each part of the chart."""
    chosen = {X: chart.x}
    if chart.color is not None:
        chosen[COLOR] = chart.color
    if isinstance(chart, ScatterChart):
        chosen[Y] = chart.y
    if isinstance(chart, MeasuredChart) and chart.measure != "count":
        if chart.y is None:
            message = f"Choose the column to take the {chart.measure} of."
            raise refuse(message)
        chosen[Y] = chart.y
    return chosen


def axis_of(chart: Chart, dtype: pl.DataType) -> Literal["category", "number", "time"]:
    """Tell what the horizontal axis shows."""
    if chart.kind == "bar":
        return "category"
    if is_moment(dtype):
        return "time"
    return "number"


@dataclass(frozen=True)
class Source:
    """Rows and columns that a chart is about to be calculated from."""

    frame: pl.LazyFrame
    chosen: dict[str, str]
    dtypes: dict[str, pl.DataType]


@dataclass(frozen=True)
class Calculated:
    """A finished chart with everything needed to find its rows again."""

    data: ChartData
    drawing: Drawing
    warnings: list[str]


def open_source(context: ExecutionContext, parameters: ChartParameters) -> Source:
    """Check that the chart and its filters fit the dataset."""
    version = context.require_target()
    _ = version.select([rule.column for rule in parameters.filters])
    chart = parameters.chart
    chosen = chosen_columns(chart)
    columns = {part: version.select([name])[0] for part, name in chosen.items()}
    path = context.storage.version_path(version.dataset_id, version.number)
    source = pl.scan_parquet(path)
    schema = source.collect_schema()
    dtypes = {part: schema[name] for part, name in chosen.items()}
    check_position(chart, columns[X], dtypes[X])
    if Y in dtypes and not dtypes[Y].is_numeric():
        message = f"{chosen[Y]} ({dtypes[Y]}) is not a number column."
        raise refuse(message)
    if COLOR in dtypes and dtypes[COLOR].is_nested():
        message = f"{chosen[COLOR]} ({dtypes[COLOR]}) cannot be used as a colour."
        raise refuse(message)
    return Source(matching(source, parameters.filters), chosen, dtypes)


def calculate(context: ExecutionContext, parameters: ChartParameters) -> Calculated:
    """Load the matching cells of the chosen columns and calculate the chart."""
    source, chart = open_source(context, parameters), parameters.chart
    chosen, dtypes = source.chosen, source.dtypes
    parts = [cells(name, dtypes[part]).alias(part) for part, name in chosen.items()]
    found = source.frame.select(ROW_ID, *parts).collect()
    placed = [part for part in (X, Y) if part in chosen]
    kept = found.filter(*(usable(part, dtypes[part]) for part in placed))
    notes: list[str] = []
    missing = len(found) - len(kept)
    if missing:
        names = " or ".join(dict.fromkeys(chosen[part] for part in placed))
        notes.append(
            f"Left out {missing:,} of {len(found):,} rows"
            f" because {names} is blank or not finite."
        )
    rows, color_notes = with_colors(kept, chart.color)
    drawing = Drawing([], rows.frame, [])
    if not kept.is_empty():
        drawing = draw(chart, rows)
    data = ChartData(
        axis=axis_of(chart, dtypes[X]),
        matching_rows=len(found),
        plotted_rows=len(drawing.rows),
        categories=drawing.categories,
        series=drawing.series,
    )
    return Calculated(data, drawing, [*drawing.notes, *color_notes, *notes])


def draw_chart(context: ExecutionContext, parameters: ChartParameters) -> Outcome:
    """Return the points of a chart."""
    chart = calculate(context, parameters)
    return Outcome(
        chart.data.model_dump(mode="json"),
        context.require_target().dataset_id,
        warnings=chart.warnings,
    )


CHART = OperationDefinition(
    operation_id="dataset.chart",
    version=1,
    effect=EffectType.READ,
    parameters=ChartParameters,
    handler=draw_chart,
)
