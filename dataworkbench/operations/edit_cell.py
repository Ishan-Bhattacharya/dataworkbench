"""Store a typed value in one cell, without rounding or guessing."""

import re
from collections.abc import Callable, Mapping
from datetime import time
from decimal import Decimal, InvalidOperation

import polars as pl
import polars.selectors as cs
from polars.exceptions import PolarsError
from pydantic import Field

from dataworkbench.changes import Change, modification
from dataworkbench.contracts import Contract, ErrorCode, OperationFailedError
from dataworkbench.operations.clean import column_type
from dataworkbench.storage import ROW_ID
from dataworkbench.view import (
    DECIMAL_DIGITS,
    TEXT_TYPES,
    date_literal,
    datetime_literal,
    decimal_literal,
    exact_number,
)

FINER_THAN_MICROSECONDS = re.compile(r"[.,]\d{6}\d*[1-9]")
WORDS: Mapping[str, bool] = {
    "true": True,
    "yes": True,
    "1": True,
    "false": False,
    "no": False,
    "0": False,
}


class EditCellParameters(Contract):
    """Which cell to change, and its new text. No text makes it blank."""

    column: str
    row_id: int = Field(ge=0)
    value: str | None


def kept(found: pl.Series, dtype: pl.DataType) -> pl.Series:
    """Cast a parsed value to the column's type, refusing any loss."""
    stored = found.cast(dtype)
    if (stored.cast(found.dtype) != found).any():
        raise ValueError
    return stored


def read_text(dtype: pl.DataType, text: str) -> pl.Series:
    """Keep text exactly; an enumeration accepts only its own categories."""
    return pl.Series([text], dtype=pl.String).cast(dtype)


def read_boolean(dtype: pl.DataType, text: str) -> pl.Series:
    """Read common words for true and false."""
    word = text.lower()
    if word not in WORDS:
        raise ValueError
    return pl.Series([WORDS[word]], dtype=dtype)


def read_integer(dtype: pl.DataType, text: str) -> pl.Series:
    """Read a whole number that the column can hold."""
    number = exact_number(text)
    if not number.is_finite() or number.adjusted() >= DECIMAL_DIGITS:
        raise ValueError
    if number != number.to_integral_value():
        raise ValueError
    return pl.Series([int(number)], dtype=pl.Int128).cast(dtype)


def read_float(dtype: pl.DataType, text: str) -> pl.Series:
    """Read a number that the column gives back as it was typed."""
    number = exact_number(text)
    stored = pl.Series([float(number)], dtype=pl.Float64).cast(dtype)
    shown = {Decimal(repr(stored.item())), Decimal(stored.cast(pl.String).item())}
    if not number.is_finite() or number not in shown:
        raise ValueError
    return stored


def read_decimal(dtype: pl.DataType, text: str) -> pl.Series:
    """Read a fixed-point number."""
    return kept(pl.select(decimal_literal(dtype, text)).to_series(), dtype)


def read_date(dtype: pl.DataType, text: str) -> pl.Series:
    """Read an ISO date."""
    return pl.select(date_literal(dtype, text)).to_series()


def refuse_finer_than_microseconds(text: str) -> None:
    """Python would silently drop these digits."""
    if FINER_THAN_MICROSECONDS.search(text):
        raise ValueError


def read_datetime(dtype: pl.DataType, text: str) -> pl.Series:
    """Read an ISO moment no finer than the column stores."""
    refuse_finer_than_microseconds(text)
    return kept(pl.select(datetime_literal(dtype, text)).to_series(), dtype)


def read_time(dtype: pl.DataType, text: str) -> pl.Series:
    """Read an ISO time without an offset."""
    refuse_finer_than_microseconds(text)
    moment = time.fromisoformat(text)
    if moment.tzinfo is not None:
        raise ValueError
    return pl.Series([moment], dtype=dtype)


READERS: Mapping[object, Callable[[pl.DataType, str], pl.Series]] = {
    **dict.fromkeys(TEXT_TYPES, read_text),
    pl.Boolean: read_boolean,
    pl.Decimal: read_decimal,
    pl.Date: read_date,
    pl.Datetime: read_datetime,
    pl.Time: read_time,
}


def reader_of(dtype: pl.DataType) -> Callable[[pl.DataType, str], pl.Series]:
    """Pick how to read text for a column type, or fail if it cannot be edited."""
    if dtype.is_integer():
        return read_integer
    if dtype.is_float():
        return read_float
    reader = READERS.get(dtype.base_type())
    if reader is None:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, f"A {dtype} column cannot be edited."
        )
    return reader


def read_value(dtype: pl.DataType, text: str) -> pl.Series:
    """Read typed text as one cell of a column's type."""
    reader = reader_of(dtype)
    typed = text
    if not isinstance(dtype, TEXT_TYPES):
        typed = text.strip()
    try:
        return reader(dtype, typed)
    except (TypeError, ValueError, InvalidOperation, PolarsError) as error:
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            f'"{text}" cannot be stored in this {dtype} column.',
        ) from error


def refuse_lost_nanoseconds(dtype: pl.DataType, stored: pl.Series) -> None:
    """Refuse to replace a value holding digits that typed text cannot."""
    nanoseconds = dtype == pl.Time
    if isinstance(dtype, pl.Datetime):
        nanoseconds = dtype.time_unit == "ns"
    if nanoseconds and (stored.to_physical() % 1000).sum():
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS,
            "This value has nanoseconds, which editing would drop.",
        )


def edit_cell(frame: pl.LazyFrame, parameters: EditCellParameters) -> Change:
    """Change one cell of the row with the given identifier."""
    dtype = column_type(frame, parameters.column)
    _ = reader_of(dtype)
    value = pl.lit(None, dtype=dtype)
    if parameters.value is not None:
        value = pl.lit(read_value(dtype, parameters.value)).first()
    column = cs.by_name(parameters.column).as_expr()
    row = pl.col(ROW_ID) == parameters.row_id
    held = frame.filter(row).select(column, column.eq_missing(value).alias(ROW_ID))
    found = held.collect()
    same = found.get_column(ROW_ID)
    if same.is_empty():
        raise OperationFailedError(
            ErrorCode.ROW_NOT_FOUND, "That row is no longer in the dataset."
        )
    if same.item():
        raise OperationFailedError(
            ErrorCode.INVALID_PARAMETERS, "The cell already holds that value."
        )
    if parameters.value is not None:
        refuse_lost_nanoseconds(dtype, found.to_series())
    cells = pl.when(row).then(value).otherwise(column)
    changed = frame.with_columns(cells.alias(parameters.column))
    affected = pl.Series([parameters.row_id], dtype=pl.Int64)
    return Change(changed, affected, [parameters.column])


EDIT_CELL = modification("clean.edit_cell", EditCellParameters, edit_cell)
