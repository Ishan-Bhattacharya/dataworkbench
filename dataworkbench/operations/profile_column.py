"""Summarise one column of the rows that match the filters."""

import math
from collections.abc import Callable, Mapping

import polars as pl
from pydantic import Field, JsonValue

from dataworkbench.contracts import ColumnInfo, Contract, EffectType
from dataworkbench.json_values import to_json
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import Filter, cells, matching

BINS = 20
TOP_VALUES = 10
VALUE = "value"
OUTLIER_RANGES = 1.5
MICROSECONDS = 1_000_000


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
    """Statistics of a number column, ignoring blank and NaN cells.

    Outliers lie more than 1.5 interquartile ranges outside the quartiles.
    Kurtosis is 0 for a normal distribution.
    """

    mean: JsonValue
    median: JsonValue
    std: JsonValue
    sum: JsonValue
    p5: JsonValue
    q1: JsonValue
    q3: JsonValue
    p95: JsonValue
    iqr: float | None
    skewness: float | None
    kurtosis: float | None
    zeros: int
    negatives: int
    outliers: int | None
    histogram: list[Bin]


class TextSummary(Contract):
    """Lengths in characters. `empty` counts text without anything but spaces."""

    shortest: int | None
    longest: int | None
    mean_length: float | None
    empty: int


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
    text: TextSummary | None = None
    span_seconds: float | None = None
    true_count: int | None = None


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


def finite(number: float | None) -> float | None:
    """Return a usable number, or nothing."""
    if number is None or not math.isfinite(number):
        return None
    return number


def scaled(column: pl.Expr, dtype: pl.DataType) -> pl.Expr:
    """Move finite numbers to the range from 0 to 1, keeping small differences.

    Halving first keeps the distance between the widest floats finite.
    """
    if dtype.is_integer() and not isinstance(dtype, (pl.Int128, pl.UInt128)):
        wide = column.cast(pl.Int128)
        shifted = (wide - wide.min()).cast(pl.Float64)
    else:
        half = column.cast(pl.Float64) / 2
        shifted = half - half.min()
    top = shifted.max()
    return pl.when(top.is_finite() & (top > 0)).then(shifted / top).otherwise(shifted)


def shape_problem(values: pl.Series) -> str | None:
    """Say why values have no skewness or kurtosis, if there are any values."""
    if values.is_empty():
        return None
    if values.min() == values.max():
        return "Skewness and kurtosis are not available: every value is the same."
    if not values.cast(pl.Float64).is_finite().all():
        return "Some statistics are not available: the column holds infinite values."
    return None


def shape(values: pl.Series) -> tuple[float | None, float | None]:
    """Return the skewness and excess kurtosis, where they are defined."""
    if values.is_empty() or shape_problem(values) is not None:
        return None, None
    numbers = (
        values.to_frame(VALUE).select(scaled(pl.col(VALUE), values.dtype)).to_series()
    )
    return finite(numbers.skew()), finite(numbers.kurtosis())


def deviation(numbers: pl.Series) -> float | None:
    """Return the sample standard deviation, exactly 0 for equal values."""
    if len(numbers) > 1 and numbers.min() == numbers.max():
        return 0.0
    found: float | None = numbers.to_frame(VALUE).select(pl.col(VALUE).std()).item()
    return found


def number_json(value: object) -> JsonValue:
    """Convert a statistic, treating an undefined one as missing."""
    if isinstance(value, float) and math.isnan(value):
        return None
    return to_json(value)


def percentile(numbers: pl.Series, fraction: float) -> float | None:
    """Return a percentile, interpolating between the nearest values."""
    found = numbers.quantile(fraction, interpolation="linear")
    if found is None or math.isnan(found):
        return None
    return found


def quartile_range(low: float | None, high: float | None) -> float | None:
    """Return the distance between the quartiles."""
    if low is None or high is None:
        return None
    return finite(high - low)


def normal_range(numbers: pl.Series) -> tuple[float, float] | None:
    """Return the limits beyond which a value is an outlier, if they are finite."""
    low, high = percentile(numbers, 0.25), percentile(numbers, 0.75)
    distance = quartile_range(low, high)
    if low is None or high is None or distance is None:
        return None
    margin = OUTLIER_RANGES * distance
    return low - margin, high + margin


def count_outliers(numbers: pl.Series) -> int | None:
    """Count values far outside the quartiles, if the quartiles are finite."""
    limits = normal_range(numbers)
    if limits is None:
        return None
    low, high = limits
    return int(((numbers < low) | (numbers > high)).sum())


def summarise(values: pl.Series) -> NumericSummary:
    """Compute statistics of numbers that contain no blank or NaN."""
    exact = values
    if values.dtype.is_integer():
        exact = values.cast(pl.Int128)
    numbers = values.cast(pl.Float64)
    low, high = percentile(numbers, 0.25), percentile(numbers, 0.75)
    skewness, kurtosis = shape(values)
    return NumericSummary(
        mean=number_json(numbers.mean()),
        median=number_json(numbers.median()),
        std=number_json(deviation(numbers)),
        sum=number_json(exact.sum()),
        p5=to_json(percentile(numbers, 0.05)),
        q1=to_json(low),
        q3=to_json(high),
        p95=to_json(percentile(numbers, 0.95)),
        iqr=quartile_range(low, high),
        skewness=skewness,
        kurtosis=kurtosis,
        zeros=int((values == 0).sum()),
        negatives=int((values < 0).sum()),
        outliers=count_outliers(numbers),
        histogram=histogram(numbers),
    )


def most_common(values: pl.Series) -> list[ValueCount]:
    """Return the most frequent values, breaking ties by value."""
    counted = values.to_frame(VALUE).group_by(VALUE).len("count")
    ranked = counted.sort("count", VALUE, descending=[True, False]).head(TOP_VALUES)
    return [ValueCount(value=to_json(v), count=n) for v, n in ranked.iter_rows()]


def describe_text(values: pl.Series) -> TextSummary:
    """Measure the lengths of text."""
    lengths = pl.col(VALUE).str.len_chars()
    found = values.to_frame(VALUE).select(
        shortest=lengths.min(),
        longest=lengths.max(),
        mean_length=lengths.mean(),
        empty=pl.col(VALUE).str.strip_chars().eq("").sum(),
    )
    return TextSummary.model_validate(found.row(0, named=True))


def span(moments: pl.Series) -> float | None:
    """Return the seconds that pass between the earliest and latest moment."""
    elapsed = pl.col(VALUE).max() - pl.col(VALUE).min()
    seconds = elapsed.dt.total_microseconds() / MICROSECONDS
    found: float | None = moments.to_frame(VALUE).select(seconds).item()
    return found


def count_true(values: pl.Series) -> int:
    """Count the true cells."""
    return int(values.sum())


TYPED_PARTS: Mapping[object, tuple[str, Callable[[pl.Series], object]]] = {
    pl.String: ("text", describe_text),
    pl.Date: ("span_seconds", span),
    pl.Datetime: ("span_seconds", span),
    pl.Boolean: ("true_count", count_true),
}


def typed_part(values: pl.Series) -> dict[str, object]:
    """Return the statistics that only apply to the type of the column."""
    if values.dtype.is_numeric():
        return {"numeric": summarise(values)}
    part = TYPED_PARTS.get(values.dtype.base_type())
    if part is None:
        return {}
    name, describe = part
    return {name: describe(values)}


def filled(cell_values: pl.Series) -> pl.Series:
    """Leave out blank and NaN cells."""
    values = cell_values.drop_nulls()
    if values.dtype.is_float():
        return values.drop_nans()
    return values


def shape_warnings(cell_values: pl.Series) -> list[str]:
    """Explain a missing skewness and kurtosis."""
    if not cell_values.dtype.is_numeric():
        return []
    problem = shape_problem(filled(cell_values))
    if problem is None:
        return []
    return [problem]


def profile(column: ColumnInfo, cell_values: pl.Series) -> ProfileData:
    """Describe the cells of one column."""
    values = filled(cell_values)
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
    details = {
        "distinct": values.n_unique(),
        "minimum": to_json(values.min()),
        "maximum": to_json(values.max()),
        "top_values": most_common(values),
        **typed_part(values),
    }
    return counts.model_copy(update=details)


def load_cells(
    context: ExecutionContext, parameters: ProfileParameters
) -> tuple[ColumnInfo, pl.DataFrame]:
    """Load the matching cells of one column with their row identifiers."""
    version = context.require_target()
    column = version.select([parameters.column])[0]
    _ = version.select([rule.column for rule in parameters.filters])
    path = context.storage.version_path(version.dataset_id, version.number)
    source = pl.scan_parquet(path)
    dtype = source.collect_schema()[column.name]
    chosen = matching(source, parameters.filters).select(
        ROW_ID, cells(column.name, dtype).alias(VALUE)
    )
    return column, chosen.collect()


def profile_column(context: ExecutionContext, parameters: ProfileParameters) -> Outcome:
    """Load the matching cells of one column and describe them."""
    column, chosen = load_cells(context, parameters)
    cell_values = chosen.get_column(VALUE)
    data = profile(column, cell_values)
    return Outcome(
        data.model_dump(mode="json"),
        context.require_target().dataset_id,
        warnings=shape_warnings(cell_values),
    )


PROFILE_COLUMN = OperationDefinition(
    operation_id="dataset.profile_column",
    version=1,
    effect=EffectType.READ,
    parameters=ProfileParameters,
    handler=profile_column,
)
