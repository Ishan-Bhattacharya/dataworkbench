"""Summarise one column of the rows that match the filters."""

import math

import polars as pl
from pydantic import Field, JsonValue

from dataworkbench.contracts import ColumnInfo, Contract, EffectType
from dataworkbench.json_values import to_json
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.view import Filter, cells, matching

BINS = 20
TOP_VALUES = 10
VALUE = "value"


class ProfileParameters(Contract):
    """Which column to profile, over which rows."""

    column: str
    filters: list[Filter] = Field(default_factory=list[Filter])


class Bin(Contract):
    """One histogram bar. The last bar includes its end."""

    start: float
    end: float
    count: int


class ValueCount(Contract):
    """How often one value occurs."""

    value: JsonValue
    count: int


class NumericSummary(Contract):
    """Statistics of a number column, ignoring blank and NaN cells."""

    mean: JsonValue
    median: JsonValue
    std: JsonValue
    sum: JsonValue
    histogram: list[Bin]


class ProfileData(Contract):
    """Profile of one column. `count` leaves out blank and NaN cells."""

    column: ColumnInfo
    matching_rows: int
    count: int
    null_count: int
    nan_count: int
    distinct: int | None = None
    minimum: JsonValue = None
    maximum: JsonValue = None
    top_values: list[ValueCount] = Field(default_factory=list[ValueCount])
    numeric: NumericSummary | None = None


def extent(numbers: pl.Series) -> tuple[float, float]:
    """Return the lowest and highest of some numbers."""
    low, high = (
        numbers
        .to_frame(VALUE)
        .select(low=pl.col(VALUE).min(), high=pl.col(VALUE).max())
        .row(0)
    )
    return low, high


def bin_position(numbers: pl.Expr, limits: tuple[float, float]) -> pl.Expr:
    """Find the bar that each value falls in: the only one if all are equal."""
    low, high = limits
    width = (high - low) / BINS
    if width == 0:
        return numbers.is_null().cast(pl.Int64)
    return ((numbers - low) / width).floor().clip(0, BINS - 1).cast(pl.Int64)


def histogram(
    values: pl.Series, limits: tuple[float, float] | None = None
) -> list[Bin]:
    """Count finite values in equal-width bars, within their extent by default."""
    finite = values.filter(values.is_finite())
    if finite.is_empty():
        return []
    low, high = limits or extent(finite)
    width = (high - low) / BINS
    if width == 0:
        return [Bin(start=low, end=high, count=len(finite))]
    if not math.isfinite(width):
        return []
    position = bin_position(pl.col(VALUE), (low, high))
    found = finite.to_frame(VALUE).group_by(position).len()
    counts = dict(found.iter_rows())
    edges = [low + width * index for index in range(BINS)] + [high]
    return [
        Bin(start=edges[index], end=edges[index + 1], count=counts.get(index, 0))
        for index in range(BINS)
    ]


def summarise(values: pl.Series) -> NumericSummary:
    """Compute statistics of numbers that contain no blank or NaN."""
    exact = values
    if values.dtype.is_integer():
        exact = values.cast(pl.Int128)
    numbers = values.cast(pl.Float64)
    return NumericSummary(
        mean=to_json(numbers.mean()),
        median=to_json(numbers.median()),
        std=to_json(numbers.std()),
        sum=to_json(exact.sum()),
        histogram=histogram(numbers),
    )


def most_common(values: pl.Series) -> list[ValueCount]:
    """Return the most frequent values, breaking ties by value."""
    counted = values.to_frame(VALUE).group_by(VALUE).len("count")
    ranked = counted.sort("count", VALUE, descending=[True, False]).head(TOP_VALUES)
    return [ValueCount(value=to_json(v), count=n) for v, n in ranked.iter_rows()]


def profile(column: ColumnInfo, cell_values: pl.Series) -> ProfileData:
    """Describe the cells of one column."""
    values = cell_values.drop_nulls()
    if values.dtype.is_float():
        values = values.drop_nans()
    null_count = cell_values.null_count()
    counts = ProfileData(
        column=column,
        matching_rows=len(cell_values),
        count=len(values),
        null_count=null_count,
        nan_count=len(cell_values) - null_count - len(values),
    )
    if values.dtype.is_nested():
        return counts
    numeric = None
    if values.dtype.is_numeric():
        numeric = summarise(values)
    details = {
        "distinct": values.n_unique(),
        "minimum": to_json(values.min()),
        "maximum": to_json(values.max()),
        "top_values": most_common(values),
        "numeric": numeric,
    }
    return counts.model_copy(update=details)


def profile_column(context: ExecutionContext, parameters: ProfileParameters) -> Outcome:
    """Load the matching cells of one column and describe them."""
    version = context.require_target()
    column = version.select([parameters.column])[0]
    _ = version.select([rule.column for rule in parameters.filters])
    path = context.storage.version_path(version.dataset_id, version.number)
    source = pl.scan_parquet(path)
    dtype = source.collect_schema()[column.name]
    chosen = matching(source, parameters.filters).select(
        cells(column.name, dtype).alias(VALUE)
    )
    data = profile(column, chosen.collect().get_column(VALUE))
    return Outcome(data.model_dump(mode="json"), version.dataset_id)


PROFILE_COLUMN = OperationDefinition(
    operation_id="dataset.profile_column",
    version=1,
    effect=EffectType.READ,
    parameters=ProfileParameters,
    handler=profile_column,
)
