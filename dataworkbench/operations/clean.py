"""Fill blanks, remove duplicate rows and change column types."""

from collections.abc import Callable, Mapping
from decimal import InvalidOperation
from typing import Annotated, Literal

import polars as pl
import polars.selectors as cs
from pydantic import AfterValidator, Field

from dataworkbench.changes import Change, modification
from dataworkbench.contracts import Contract, ErrorCode, OperationFailedError, distinct
from dataworkbench.storage import ROW_ID
from dataworkbench.view import TEXT_TYPES, Scalar, literal

BEFORE = "before"
AFTER = "after"


class FillBlanksParameters(Contract):
    """How to fill the blank cells of a column. `value` needs a `value`."""

    column: str
    method: Literal["value", "mean", "median", "most_common", "previous", "next"]
    value: Scalar | None = None


class RemoveDuplicatesParameters(Contract):
    """Which columns must match for rows to count as duplicates."""

    columns: (
        Annotated[list[str], Field(min_length=1), AfterValidator(distinct)] | None
    ) = None
    keep: Literal["first", "last"] = "first"


type TargetType = Literal["integer", "number", "text", "boolean", "date", "datetime"]


class ChangeTypeParameters(Contract):
    """The new type of a column, and what to do with cells that do not fit."""

    column: str
    target: TargetType
    date_format: str | None = None
    on_error: Literal["stop", "blank"] = "stop"


def column_type(frame: pl.LazyFrame, name: str) -> pl.DataType:
    """Return a column's type, or fail if the column does not exist."""
    dtype = frame.collect_schema().get(name)
    if dtype is None or name == ROW_ID:
        raise OperationFailedError(
            ErrorCode.COLUMN_NOT_FOUND, f"No column named {name}."
        )
    return dtype


def replace_column(
    frame: pl.LazyFrame, name: str, cells: pl.Expr
) -> tuple[pl.LazyFrame, pl.LazyFrame]:
    """Return the changed frame, and the column before and after by row."""
    before = cs.by_name(name).as_expr()
    pairs = frame.select(ROW_ID, before.alias(BEFORE), cells.alias(AFTER))
    return frame.with_columns(cells.alias(name)), pairs


def constant(dtype: pl.DataType, value: Scalar | None) -> pl.Series:
    """Read a fill value as the column's type."""
    if value is None:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, "The value method needs a value."
        )
    try:
        found = pl.select(literal(dtype, value)).to_series()
    except (TypeError, ValueError, InvalidOperation) as error:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, f"The value does not fit a {dtype} column."
        ) from error
    rounds = dtype.is_decimal() and (found.cast(dtype) != found).any()
    if rounds or (found.dtype.is_float() and not found.is_finite().all()):
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            f"The value cannot be stored exactly in a {dtype} column.",
        )
    return found


def average(filled: pl.Series, method: str) -> pl.Series:
    """Compute a mean or median, ignoring NaN."""
    if not filled.dtype.is_numeric():
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, f"A {method} needs a number column."
        )
    numbers = filled.cast(pl.Float64).drop_nans().to_frame(BEFORE)
    aggregate = pl.col(BEFORE).mean()
    if method == "median":
        aggregate = pl.col(BEFORE).median()
    found = numbers.select(aggregate).to_series()
    if not found.is_finite().fill_null(value=False).all():
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            f"The {method} of this column is not a finite number.",
        )
    return found


def statistic(cells: pl.Series, method: str) -> pl.Series:
    """Compute a fill value from the filled cells of a column."""
    filled = cells.drop_nulls()
    if filled.is_empty():
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            "The column has no values to compute a fill from.",
        )
    if method == "most_common":
        return filled.mode().sort().head(1)
    return average(filled, method)


def fill_with(cells: pl.Series, fill: pl.Series) -> tuple[pl.Expr, list[str]]:
    """Return what replaces blanks, widening integers only when that is exact."""
    whole = fill.dtype.is_integer() or (fill.cast(pl.Float64).floor() == fill).all()
    if whole:
        return pl.lit(fill.cast(cells.dtype).item(), dtype=cells.dtype), []
    widened = cells.cast(pl.Float64).cast(pl.Int128)
    if (widened != cells.cast(pl.Int128)).any():
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            "The fill value has a fraction, and this column holds integers too large"
            " to store beside one. Fill with a whole number instead.",
        )
    warning = "The fill value has a fraction, so the column becomes Float64."
    return pl.lit(fill.item(), dtype=pl.Float64), [warning]


def fill_expression(
    frame: pl.LazyFrame, parameters: FillBlanksParameters, dtype: pl.DataType
) -> tuple[pl.Expr, list[str]]:
    """Return the filled column and any warnings about it."""
    column = cs.by_name(parameters.column).as_expr()
    if parameters.method == "previous":
        return column.forward_fill(), []
    if parameters.method == "next":
        return column.backward_fill(), []
    cells = frame.select(column.alias(BEFORE)).collect().to_series()
    if parameters.method == "value":
        fill = constant(dtype, parameters.value)
    else:
        fill = statistic(cells, parameters.method)
    if not dtype.is_integer():
        return column.fill_null(pl.lit(fill.cast(dtype).item(), dtype=dtype)), []
    replacement, warnings = fill_with(cells, fill)
    if warnings:
        column = column.cast(pl.Float64)
    return column.fill_null(replacement), warnings


def fill_blanks(frame: pl.LazyFrame, parameters: FillBlanksParameters) -> Change:
    """Fill the blank cells of one column."""
    dtype = column_type(frame, parameters.column)
    if parameters.method != "value" and parameters.value is not None:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, "Only the value method takes a value."
        )
    cells, warnings = fill_expression(frame, parameters, dtype)
    changed, pairs = replace_column(frame, parameters.column, cells)
    filled = pl.col(BEFORE).is_null() & pl.col(AFTER).is_not_null()
    counts = pairs.select(ROW_ID, filled=filled, blank=pl.col(AFTER).is_null())
    found = counts.collect()
    left = found.get_column("blank").sum()
    if left:
        warnings.append(f"{left} cells stay blank.")
    affected = found.filter(pl.col("filled")).get_column(ROW_ID)
    return Change(changed, affected, [parameters.column], warnings)


def remove_duplicates(
    frame: pl.LazyFrame, parameters: RemoveDuplicatesParameters
) -> Change:
    """Keep one row of each group of equal rows, in file order."""
    names = [name for name in frame.collect_schema() if name != ROW_ID]
    compared = parameters.columns or names
    for name in compared:
        _ = column_type(frame, name)
    keys = pl.struct(cs.by_name(*compared))
    kept = keys.is_first_distinct()
    if parameters.keep == "last":
        kept = keys.is_last_distinct()
    removed = frame.filter(kept.not_()).select(ROW_ID).collect().get_column(ROW_ID)
    return Change(frame.filter(kept), removed, names)


def trimmed(cells: pl.Expr) -> pl.Expr:
    """Read a column as text without surrounding spaces."""
    return cells.cast(pl.String).str.strip_chars()


def only_if(cells: pl.Expr, fits: pl.Expr) -> pl.Expr:
    """Blank the cells that do not fit."""
    return pl.when(fits).then(cells)


def text_to_boolean(cells: pl.Expr) -> pl.Expr:
    """Read common words for true and false."""
    words = trimmed(cells).str.to_lowercase()
    is_true = words.is_in(["true", "yes", "1"])
    return only_if(is_true, is_true | words.is_in(["false", "no", "0"]))


def integer_to_number(cells: pl.Expr) -> pl.Expr:
    """Accept only integers a floating-point number can hold exactly."""
    numbers = cells.cast(pl.Float64)
    return only_if(numbers, numbers.cast(pl.Int128) == cells.cast(pl.Int128))


def number_to_integer(cells: pl.Expr) -> pl.Expr:
    """Accept only numbers without a fraction."""
    return only_if(cells.cast(pl.Int64, strict=False), cells.floor() == cells)


def integer_to_boolean(cells: pl.Expr) -> pl.Expr:
    """Accept only 0 and 1."""
    return only_if(cells == 1, cells.is_in([0, 1]))


def cast_to(dtype: type[pl.DataType] | pl.DataType) -> Callable[[pl.Expr], pl.Expr]:
    """Return a conversion that cannot fail for any cell."""

    def convert(cells: pl.Expr) -> pl.Expr:
        return cells.cast(dtype)

    return convert


def parse_as(dtype: type[pl.DataType]) -> Callable[[pl.Expr], pl.Expr]:
    """Return a conversion from text that blanks cells it cannot read."""

    def convert(cells: pl.Expr) -> pl.Expr:
        return trimmed(cells).cast(dtype, strict=False)

    return convert


MOMENT = pl.Datetime("us")
CONVERSIONS: Mapping[tuple[str, str], Callable[[pl.Expr], pl.Expr]] = {
    ("text", "integer"): parse_as(pl.Int64),
    ("text", "number"): parse_as(pl.Float64),
    ("text", "boolean"): text_to_boolean,
    ("integer", "number"): integer_to_number,
    ("integer", "boolean"): integer_to_boolean,
    ("integer", "text"): cast_to(pl.String),
    ("number", "integer"): number_to_integer,
    ("number", "text"): cast_to(pl.String),
    ("boolean", "integer"): cast_to(pl.Int64),
    ("boolean", "text"): cast_to(pl.String),
    ("date", "datetime"): cast_to(MOMENT),
    ("date", "text"): cast_to(pl.String),
    ("datetime", "date"): cast_to(pl.Date),
    ("datetime", "text"): cast_to(pl.String),
}


def kind_of(dtype: pl.DataType) -> str:
    """Group engine types by how they convert."""
    checks = {
        "text": isinstance(dtype, TEXT_TYPES),
        "integer": dtype.is_integer(),
        "number": dtype.is_float() or dtype.is_decimal(),
        "boolean": isinstance(dtype, pl.Boolean),
        "date": isinstance(dtype, pl.Date),
        "datetime": isinstance(dtype, pl.Datetime),
    }
    return next((name for name, matches in checks.items() if matches), "other")


def parse_moment(cells: pl.Expr, target: str, date_format: str | None) -> pl.Expr:
    """Read dates from text, in ISO form unless a format is given."""
    text = trimmed(cells)
    if target == "date":
        return text.str.to_date(date_format or "%Y-%m-%d", strict=False)
    if date_format is None:
        text = text.str.replace("T", " ", literal=True)
    return text.str.to_datetime(
        date_format or "%Y-%m-%d %H:%M:%S%.f", time_unit="us", strict=False
    )


def converted(parameters: ChangeTypeParameters, dtype: pl.DataType) -> pl.Expr:
    """Return the converted column, with blanks where a cell does not fit."""
    column = cs.by_name(parameters.column).as_expr()
    kind, target = kind_of(dtype), parameters.target
    reads_dates = kind == "text" and target in {"date", "datetime"}
    if parameters.date_format is not None and not reads_dates:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            "A date format only applies when reading dates from text.",
        )
    if reads_dates:
        return parse_moment(column, target, parameters.date_format)
    conversion = CONVERSIONS.get((kind, target))
    if conversion is None:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, f"A {dtype} column cannot become {target}."
        )
    return conversion(column)


def change_type(frame: pl.LazyFrame, parameters: ChangeTypeParameters) -> Change:
    """Convert a column, refusing by default to lose any cell."""
    dtype = column_type(frame, parameters.column)
    cells = converted(parameters, dtype)
    changed, pairs = replace_column(frame, parameters.column, cells)
    lost = pl.col(AFTER).is_null()
    found = (
        pairs
        .filter(pl.col(BEFORE).is_not_null())
        .select(ROW_ID, lost=lost)
        .collect()
        .sort("lost", descending=True, maintain_order=True)
    )
    count = found.get_column("lost").sum()
    if count and parameters.on_error == "stop":
        raise OperationFailedError(
            ErrorCode.CONVERSION_FAILED,
            f"{count} cells cannot become {parameters.target}."
            " Choose to blank them, or clean them first.",
        )
    warnings: list[str] = []
    if count:
        warnings.append(f"{count} cells do not fit and become blank.")
    if isinstance(dtype, pl.Datetime) and parameters.target == "date":
        warnings.append("The time of day is removed.")
    return Change(changed, found.get_column(ROW_ID), [parameters.column], warnings)


FILL_BLANKS = modification("clean.fill_blanks", FillBlanksParameters, fill_blanks)
REMOVE_DUPLICATES = modification(
    "clean.remove_duplicates", RemoveDuplicatesParameters, remove_duplicates
)
CHANGE_TYPE = modification("clean.change_type", ChangeTypeParameters, change_type)
