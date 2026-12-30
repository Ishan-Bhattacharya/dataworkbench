"""Filters and sorting: which rows a page shows, and in what order."""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

import polars as pl
import polars.selectors as cs
from pydantic import Field, StrictBool, StrictFloat, StrictInt, StrictStr

from dataworkbench.contracts import Contract, ErrorCode, OperationFailedError
from dataworkbench.storage import ROW_ID

MAX_MEMBERS = 100
DECIMAL_DIGITS = 38
type Scalar = StrictBool | StrictInt | StrictFloat | StrictStr


class ComparisonFilter(Contract):
    """Compare a column with one value. Blank cells only match `ne`."""

    operator: Literal["eq", "ne", "lt", "le", "gt", "ge"]
    column: str
    value: Scalar


class MembershipFilter(Contract):
    """Keep rows equal to any of the values."""

    operator: Literal["in"]
    column: str
    values: list[Scalar] = Field(min_length=1, max_length=MAX_MEMBERS)


class TextFilter(Contract):
    """Match part of a text column literally."""

    operator: Literal["contains", "starts_with", "ends_with"]
    column: str
    value: str = Field(min_length=1)
    case_sensitive: bool = False


class NullFilter(Contract):
    """Keep only blank or only filled cells."""

    operator: Literal["is_null", "is_not_null"]
    column: str


type Filter = Annotated[
    ComparisonFilter | MembershipFilter | TextFilter | NullFilter,
    Field(discriminator="operator"),
]


class SortKey(Contract):
    """One column to sort by. Blank and NaN cells always come last."""

    column: str
    descending: bool = False


def text_of(value: Scalar) -> str:
    """Accept only text."""
    if not isinstance(value, str):
        raise TypeError
    return value


def exact_number(value: Scalar) -> Decimal:
    """Read a number without rounding, whether sent as a number or as text."""
    if isinstance(value, bool):
        raise TypeError
    return Decimal(str(value))


def fits_decimal(number: Decimal) -> bool:
    """Tell whether the engine's fixed-point type can hold a number."""
    if not number.is_finite() or number.adjusted() >= DECIMAL_DIGITS:
        return False
    whole_digits = max(number.adjusted() + 1, 0)
    _sign, _digits, exponent = number.as_tuple()
    return isinstance(exponent, int) and whole_digits - exponent <= DECIMAL_DIGITS


def number_literal(_dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Keep whole numbers as integers so large ones compare exactly."""
    number = exact_number(value)
    if not number.is_finite() or number != number.to_integral_value():
        return pl.lit(float(number))
    if number.adjusted() >= DECIMAL_DIGITS:
        raise ValueError
    return pl.lit(int(number), dtype=pl.Int128)


def decimal_literal(_dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Read a fixed-point number; Polars crashes on ones it cannot hold."""
    number = exact_number(value)
    if not fits_decimal(number):
        raise ValueError
    return pl.lit(Decimal(format(number, "f")))


def datetime_literal(dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Read a moment, requiring an offset exactly when the column has a zone."""
    moment = datetime.fromisoformat(text_of(value))
    zone = getattr(dtype, "time_zone", None)
    if (zone is None) != (moment.tzinfo is None):
        raise ValueError
    if zone is None:
        return pl.lit(moment)
    utc = pl.lit(moment.astimezone(UTC).replace(tzinfo=None))
    return utc.dt.replace_time_zone("UTC").dt.convert_time_zone(str(zone))


def date_literal(_dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Read an ISO date."""
    return pl.lit(date.fromisoformat(text_of(value)))


def time_literal(_dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Read an ISO time."""
    return pl.lit(time.fromisoformat(text_of(value)))


def text_literal(_dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Read text."""
    return pl.lit(text_of(value))


def boolean_literal(_dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Read true or false."""
    if not isinstance(value, bool):
        raise TypeError
    return pl.lit(value)


TEXT_TYPES = (pl.String, pl.Categorical, pl.Enum)
READERS: Mapping[object, Callable[[pl.DataType, Scalar], pl.Expr]] = {
    **dict.fromkeys(TEXT_TYPES, text_literal),
    pl.Boolean: boolean_literal,
    pl.Date: date_literal,
    pl.Datetime: datetime_literal,
    pl.Decimal: decimal_literal,
    pl.Time: time_literal,
}
COMPARISONS: Mapping[str, Callable[[pl.Expr, pl.Expr], pl.Expr]] = {
    "eq": pl.Expr.eq,
    "ne": pl.Expr.ne_missing,
    "lt": pl.Expr.lt,
    "le": pl.Expr.le,
    "gt": pl.Expr.gt,
    "ge": pl.Expr.ge,
}


def literal(dtype: pl.DataType, value: Scalar) -> pl.Expr:
    """Convert a filter value to the type of the column it is compared with."""
    reader = READERS.get(dtype.base_type())
    if reader is not None:
        return reader(dtype, value)
    if dtype.is_numeric():
        return number_literal(dtype, value)
    raise TypeError


def cells(column: str, dtype: pl.DataType) -> pl.Expr:
    """Refer to a column by its literal name, reading categories as text."""
    found = cs.by_name(column).as_expr()
    if isinstance(dtype, TEXT_TYPES):
        return found.cast(pl.String)
    return found


def compare(rule: ComparisonFilter, dtype: pl.DataType) -> pl.Expr:
    """Compare a column with a value, never counting NaN as a large number."""
    column = cells(rule.column, dtype)
    matches = COMPARISONS[rule.operator](column, literal(dtype, rule.value))
    if dtype.is_float() and rule.operator in {"gt", "ge"}:
        return matches & column.is_not_nan()
    return matches


def match_text(rule: TextFilter, dtype: pl.DataType) -> pl.Expr:
    """Look for literal text in a text column."""
    if not isinstance(dtype, TEXT_TYPES):
        raise TypeError
    column, wanted = cells(rule.column, dtype), pl.lit(rule.value)
    if not rule.case_sensitive:
        column, wanted = column.str.to_lowercase(), wanted.str.to_lowercase()
    if rule.operator == "contains":
        return column.str.contains(wanted, literal=True)
    if rule.operator == "starts_with":
        return column.str.starts_with(wanted)
    return column.str.ends_with(wanted)


def condition(rule: Filter, dtype: pl.DataType) -> pl.Expr:
    """Translate one filter to an engine expression."""
    if isinstance(rule, ComparisonFilter):
        return compare(rule, dtype)
    if isinstance(rule, TextFilter):
        return match_text(rule, dtype)
    column = cells(rule.column, dtype)
    if isinstance(rule, MembershipFilter):
        wanted = [column.eq(literal(dtype, value)) for value in rule.values]
        return pl.any_horizontal(wanted)
    return column.is_null().eq(pl.lit(rule.operator == "is_null"))


def checked_condition(rule: Filter, dtype: pl.DataType) -> pl.Expr:
    """Translate a filter, explaining a value that does not fit the column."""
    try:
        return condition(rule, dtype)
    except (TypeError, ValueError, InvalidOperation) as error:
        message = (
            f"The {rule.operator} filter does not fit column {rule.column} ({dtype})."
            " Dates need ISO format, with a UTC offset only for time zone columns."
        )
        raise OperationFailedError(ErrorCode.INVALID_FILTER, message) from error


def sort_expression(key: SortKey, dtype: pl.DataType) -> pl.Expr:
    """Order by a column, treating NaN as blank."""
    if dtype.is_nested():
        raise OperationFailedError(
            ErrorCode.INVALID_SORT, f"Column {key.column} ({dtype}) has no order."
        )
    column = cells(key.column, dtype)
    if dtype.is_float():
        return column.fill_nan(None)
    return column


def matching(frame: pl.LazyFrame, filters: Sequence[Filter]) -> pl.LazyFrame:
    """Keep the rows that pass every filter."""
    schema = frame.collect_schema()
    conditions = [checked_condition(rule, schema[rule.column]) for rule in filters]
    return frame.filter(*conditions)


def in_display_order(
    frame: pl.LazyFrame, filters: Sequence[Filter], sort: Sequence[SortKey]
) -> pl.LazyFrame:
    """Keep the matching rows, ordered as the grid shows them."""
    schema = frame.collect_schema()
    found = matching(frame, filters)
    if not sort:
        return found
    return found.sort(
        *(sort_expression(key, schema[key.column]) for key in sort),
        ROW_ID,
        descending=[*(key.descending for key in sort), False],
        nulls_last=True,
    )


def visible_row_ids(
    frame: pl.LazyFrame, filters: Sequence[Filter], sort: Sequence[SortKey]
) -> pl.Series:
    """Return the identifiers of matching rows in display order."""
    ordered = in_display_order(frame, filters, sort)
    return ordered.select(ROW_ID).collect().get_column(ROW_ID)


def rows_by_id(
    frame: pl.LazyFrame, row_ids: pl.Series, names: list[str]
) -> pl.DataFrame:
    """Load only the given rows, in the given order."""
    wanted = pl.col(ROW_ID).is_in(row_ids.implode())
    found = frame.filter(wanted).select(cs.by_name(ROW_ID, *names)).collect()
    return row_ids.to_frame().join(found, on=ROW_ID, how="left", maintain_order="left")
