"""Compare one cell with the rest of its column in the rows that match the filters."""

from typing import Literal

import polars as pl
from pydantic import JsonValue

from dataworkbench.contracts import (
    ColumnInfo,
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.json_values import to_json
from dataworkbench.operations.profile_column import (
    VALUE,
    ProfileParameters,
    ValueCount,
    deviation,
    filled,
    finite,
    load_cells,
    most_common,
    normal_range,
)
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID

DAY_SECONDS = 86400
UNITS_PER_SECOND = {"ms": 10**3, "us": 10**6, "ns": 10**9}
WIDEST = (pl.Int128, pl.UInt128)
ORDERED = (pl.Date, pl.Datetime, pl.Time, pl.Duration)

type State = Literal["value", "blank", "nan"]


class CellParameters(ProfileParameters):
    """Which cell to describe, compared with which rows."""

    row_id: int


class NumberPlace(Contract):
    """Where a number lies. `low` and `high` are the limits for outliers."""

    from_mean: float | None
    from_median: float | None
    deviations: float | None
    low: float | None
    high: float | None
    outlier: Literal["low", "high", "no"] | None


class MomentPlace(Contract):
    """Where a date lies. Monday is weekday 1."""

    weekday: int
    from_median_seconds: float
    previous: JsonValue
    previous_seconds: float | None
    next: JsonValue
    next_seconds: float | None


class TextDetails(Contract):
    """What a text looks like, and the values that differ in case or spaces."""

    length: int
    stray_spaces: bool
    similar: list[ValueCount]
    similar_values: int


class CellData(Contract):
    """One cell. `equal` includes the cell itself, and `count` the filled cells.

    The percentile is the share of lower values, plus half of the equal ones.
    """

    column: ColumnInfo
    state: State
    value: JsonValue
    matching_rows: int
    count: int
    equal: int | None
    below: int | None = None
    above: int | None = None
    percentile: float | None = None
    number: NumberPlace | None = None
    moment: MomentPlace | None = None
    text: TextDetails | None = None
    blank_in_row: int | None = None
    columns_in_row: int | None = None


def shifted(values: pl.Series, cell: pl.Series) -> pl.Series:
    """Return exact distances from the cell, before they become floats."""
    if values.dtype.is_integer() and not isinstance(values.dtype, WIDEST):
        apart = values.cast(pl.Int128) - cell.cast(pl.Int128)
    elif values.dtype.is_decimal():
        apart = values - cell
    else:
        apart = values.cast(pl.Float64) - cell.cast(pl.Float64)
    return apart.cast(pl.Float64)


def opposite(distance: object) -> float | None:
    """Turn the distance to the cell into the distance from it."""
    if not isinstance(distance, float):
        return None
    return finite(0.0 - distance)


def verdict(
    number: float, limits: tuple[float, float] | None
) -> Literal["low", "high", "no"] | None:
    """Tell on which side of the normal range a number lies."""
    if limits is None:
        return None
    low, high = limits
    if number < low:
        return "low"
    if number > high:
        return "high"
    return "no"


def standard_distance(distance: float | None, spread: float | None) -> float | None:
    """Return a distance in standard deviations, if there is any spread."""
    if distance is None or spread is None or spread == 0:
        return None
    return finite(distance / spread)


def place_number(values: pl.Series, cell: pl.Series) -> NumberPlace:
    """Compare a number with the others."""
    apart = shifted(values, cell)
    limits = normal_range(values.cast(pl.Float64))
    low, high = limits or (None, None)
    from_mean = opposite(apart.mean())
    return NumberPlace(
        from_mean=from_mean,
        from_median=opposite(apart.median()),
        deviations=standard_distance(from_mean, deviation(apart)),
        low=low,
        high=high,
        outlier=verdict(cell.cast(pl.Float64).item(), limits),
    )


def number_notes(values: pl.Series, place: NumberPlace) -> list[str]:
    """Explain missing figures and an outlier in a column without spread."""
    notes: list[str] = []
    if len(values) == 1:
        notes.append("Standard deviations need more than this only filled value.")
    elif values.min() == values.max():
        notes.append("Standard deviations are not available: every value is the same.")
    elif place.deviations is None or place.outlier is None:
        notes.append(
            "Some statistics are not available:"
            " the column holds infinite or extremely large values."
        )
    if place.outlier in {"low", "high"} and place.low == place.high:
        notes.append(
            "The middle half of the values is the same,"
            " so any other value counts as an outlier."
        )
    return notes


def seconds_per_step(dtype: pl.DataType) -> float:
    """Return how long the smallest step of a date type lasts."""
    if isinstance(dtype, pl.Datetime):
        return 1 / UNITS_PER_SECOND[dtype.time_unit]
    return DAY_SECONDS


def nearest(
    others: pl.Series, cell: pl.Series, choose: pl.Expr
) -> tuple[JsonValue, float | None]:
    """Return the closest other date on one side, and the seconds to it."""
    if others.is_empty():
        return None, None
    closest = others.to_frame(VALUE).select(choose).to_series()
    steps = closest.to_physical().item() - cell.to_physical().item()
    return to_json(closest.item()), abs(steps) * seconds_per_step(cell.dtype)


def place_moment(values: pl.Series, cell: pl.Series) -> MomentPlace:
    """Compare a date with the others."""
    apart = shifted(values.to_physical(), cell.to_physical())
    date = pl.col(VALUE)
    previous, before = nearest(values.filter(values < cell), cell, date.max())
    following, after = nearest(values.filter(values > cell), cell, date.min())
    middle = opposite(apart.median()) or 0.0
    return MomentPlace(
        weekday=cell.dt.weekday().item(),
        from_median_seconds=middle * seconds_per_step(cell.dtype),
        previous=previous,
        previous_seconds=before,
        next=following,
        next_seconds=after,
    )


def tidy(text: pl.Expr) -> pl.Expr:
    """Remove outer and repeated spaces."""
    return text.str.strip_chars().str.replace_all(r"\s+", " ")


def describe_text(values: pl.Series, cell: pl.Series) -> TextDetails:
    """Measure a text and look for values that seem to mean the same."""
    text = pl.col(VALUE)
    length, neat, key = (
        cell
        .to_frame(VALUE)
        .select(
            length=text.str.len_chars(),
            neat=text.str.strip_chars().str.replace_all(" {2,}", " "),
            key=tidy(text).str.to_lowercase(),
        )
        .row(0)
    )
    alike = tidy(text).str.to_lowercase().eq(pl.lit(key))
    others = (
        values
        .to_frame(VALUE)
        .filter(alike & text.ne(pl.lit(cell.item())))
        .get_column(VALUE)
    )
    return TextDetails(
        length=length,
        stray_spaces=neat != cell.item(),
        similar=most_common(others),
        similar_values=others.n_unique(),
    )


def state_of(cell: pl.Series) -> State:
    """Tell a filled cell from a blank and from NaN."""
    if cell.null_count() > 0:
        return "blank"
    if filled(cell).is_empty():
        return "nan"
    return "value"


def blanks_in_row(context: ExecutionContext, row_id: int) -> dict[str, int]:
    """Count the blank cells of a whole row."""
    version = context.require_target()
    path = context.storage.version_path(version.dataset_id, version.number)
    row = pl.scan_parquet(path).filter(pl.col(ROW_ID) == row_id).drop(ROW_ID)
    cells = row.collect().row(0)
    return {"blank_in_row": cells.count(None), "columns_in_row": len(cells)}


def order(values: pl.Series, cell: pl.Series, equal: int) -> dict[str, object]:
    """Count the values on either side of the cell, if they have an order."""
    if not values.dtype.is_numeric() and not isinstance(values.dtype, ORDERED):
        return {}
    below = int((values < cell).sum())
    return {
        "below": below,
        "above": len(values) - below - equal,
        "percentile": 100 * (below + equal / 2) / len(values),
    }


def typed_part(values: pl.Series, cell: pl.Series) -> dict[str, object]:
    """Return the details that only apply to the type of the column."""
    if values.dtype.is_numeric():
        return {"number": place_number(values, cell)}
    if isinstance(values.dtype, (pl.Date, pl.Datetime)):
        return {"moment": place_moment(values, cell)}
    if isinstance(values.dtype, pl.String):
        return {"text": describe_text(values, cell)}
    return {}


def compare_filled(values: pl.Series, cell: pl.Series) -> dict[str, object]:
    """Compare a filled cell with the filled cells of its column."""
    if values.dtype.is_nested():
        return {}
    equal = int((values == cell).sum())
    return {"equal": equal, **order(values, cell, equal), **typed_part(values, cell)}


def describe_cell(context: ExecutionContext, parameters: CellParameters) -> Outcome:
    """Find the cell among the matching rows and describe it."""
    column, chosen = load_cells(context, parameters)
    own = chosen.filter(pl.col(ROW_ID) == parameters.row_id)
    if own.is_empty():
        raise OperationFailedError(
            ErrorCode.ROW_NOT_FOUND, "The rows that match the filters lack this row."
        )
    cell, everything = own.get_column(VALUE), chosen.get_column(VALUE)
    values, blank = filled(everything), everything.null_count()
    data = CellData(
        column=column,
        state=state_of(cell),
        value=to_json(cell.item()),
        matching_rows=len(everything),
        count=len(values),
        equal=None,
    )
    details: dict[str, object] = {}
    if data.state == "blank":
        details = {"equal": blank, **blanks_in_row(context, parameters.row_id)}
    elif data.state == "nan":
        details = {"equal": len(everything) - blank - len(values)}
    else:
        details = compare_filled(values, cell)
    data = data.model_copy(update=details)
    warnings: list[str] = []
    if data.number is not None:
        warnings = number_notes(values, data.number)
    return Outcome(
        data.model_dump(mode="json"),
        context.require_target().dataset_id,
        warnings=warnings,
    )


DESCRIBE_CELL = OperationDefinition(
    operation_id="dataset.describe_cell",
    version=1,
    effect=EffectType.READ,
    parameters=CellParameters,
    handler=describe_cell,
)
