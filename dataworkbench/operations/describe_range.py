"""Count and add up a block of cells, in the order the grid shows them."""

from collections.abc import Sequence
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Annotated, cast

import polars as pl
import polars.selectors as cs
from pydantic import AfterValidator, Field, JsonValue

from dataworkbench.contracts import Contract, EffectType, distinct
from dataworkbench.json_values import to_json
from dataworkbench.operations.profile_column import filled, finite, number_json
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import Filter, SortKey, visible_row_ids

if TYPE_CHECKING:
    from datetime import date

EXACT_DIGITS = 100
DATES = (pl.Date, pl.Datetime)
ENDLESS = "The average is not available: the range holds infinite or huge values."
MIXED = "The dates are of different kinds, so they have no common earliest and latest."

type Number = int | float | Decimal


class RangeParameters(Contract):
    """Which columns, and which of the rows as the grid shows them."""

    columns: Annotated[list[str], AfterValidator(distinct)] = Field(min_length=1)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    filters: list[Filter] = Field(default_factory=list[Filter])
    sort: list[SortKey] = Field(default_factory=list[SortKey])


class NumberTotals(Contract):
    """The numbers of a range, leaving out blank and NaN cells."""

    count: int
    sum: JsonValue
    mean: float | None
    minimum: JsonValue
    maximum: JsonValue


class DateExtent(Contract):
    """The dates of a range."""

    count: int
    earliest: JsonValue
    latest: JsonValue


class RangeData(Contract):
    """A block of cells. `filled` leaves out blank and NaN cells."""

    rows: int
    cells: int
    filled: int
    blank: int
    nan: int
    numbers: NumberTotals | None = None
    dates: DateExtent | None = None


def total(values: pl.Series) -> Number:
    """Add up one column in a type wide enough for it."""
    if values.dtype.is_integer():
        return int(values.cast(pl.Int128).sum())
    if values.dtype.is_decimal():
        return cast("Decimal", values.sum())
    return float(values.cast(pl.Float64).sum())


def add(totals: Sequence[Number]) -> Number:
    """Add the totals of columns, exactly unless one is a float."""
    if any(isinstance(number, float) for number in totals):
        return sum(float(number) for number in totals)
    if all(isinstance(number, int) for number in totals):
        return sum(int(number) for number in totals)
    with localcontext(prec=EXACT_DIGITS):
        return sum((Decimal(number) for number in totals), Decimal(0))


def add_up(columns: Sequence[pl.Series]) -> NumberTotals | None:
    """Describe the numbers of a range, if it holds any."""
    if not columns:
        return None
    count = sum(len(values) for values in columns)
    found = add([total(values) for values in columns])
    return NumberTotals(
        count=count,
        sum=number_json(found),
        mean=finite(float(found / count)),
        minimum=to_json(min(cast("Number", values.min()) for values in columns)),
        maximum=to_json(max(cast("Number", values.max()) for values in columns)),
    )


def date_extent(columns: Sequence[pl.Series]) -> DateExtent | None:
    """Find the earliest and latest of dates that can be compared."""
    if len({str(values.dtype) for values in columns}) != 1:
        return None
    return DateExtent(
        count=sum(len(values) for values in columns),
        earliest=to_json(min(cast("date", values.min()) for values in columns)),
        latest=to_json(max(cast("date", values.max()) for values in columns)),
    )


def load_range(context: ExecutionContext, parameters: RangeParameters) -> pl.DataFrame:
    """Load the block of cells; the order of its rows does not matter."""
    version = context.require_target()
    used = [item.column for item in (*parameters.filters, *parameters.sort)]
    _ = version.select([*parameters.columns, *used])
    path = context.storage.version_path(version.dataset_id, version.number)
    source = pl.scan_parquet(path)
    visible = visible_row_ids(source, parameters.filters, parameters.sort)
    row_ids = visible.slice(parameters.offset, parameters.limit)
    return (
        source
        .filter(pl.col(ROW_ID).is_in(row_ids.implode()))
        .select(cs.by_name(*parameters.columns))
        .collect()
    )


def describe_range(context: ExecutionContext, parameters: RangeParameters) -> Outcome:
    """Count the cells of the block and describe its numbers and dates."""
    block = load_range(context, parameters)
    columns = [filled(values) for values in block.iter_columns()]
    used = [values for values in columns if not values.is_empty()]
    dates = [values for values in used if isinstance(values.dtype, DATES)]
    cells, count = block.height * block.width, sum(len(values) for values in columns)
    blank = sum(values.null_count() for values in block.iter_columns())
    data = RangeData(
        rows=block.height,
        cells=cells,
        filled=count,
        blank=blank,
        nan=cells - blank - count,
        numbers=add_up([values for values in used if values.dtype.is_numeric()]),
        dates=date_extent(dates),
    )
    warnings: list[str] = []
    if data.numbers is not None and data.numbers.mean is None:
        warnings.append(ENDLESS)
    if dates and data.dates is None:
        warnings.append(MIXED)
    return Outcome(
        data.model_dump(mode="json"),
        context.require_target().dataset_id,
        warnings=warnings,
    )


DESCRIBE_RANGE = OperationDefinition(
    operation_id="dataset.describe_range",
    version=1,
    effect=EffectType.READ,
    parameters=RangeParameters,
    handler=describe_range,
)
