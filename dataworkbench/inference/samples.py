"""Numbers on an exact common scale, so no test overflows or loses detail."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

import numpy as np
import polars as pl
from numpy.typing import NDArray
from pydantic import JsonValue

from dataworkbench.inference.results import refuse

type Array = NDArray[np.float64]
type Named = tuple[JsonValue, pl.Series]

NUMBER = "number"
WIDEST = (pl.Int128, pl.UInt128)


@dataclass(frozen=True)
class Unit:
    """Where a scale starts and how long one step is, always a power of two."""

    offset: float
    scale: float

    def length(self, steps: float) -> float:
        """Convert a distance back to the numbers of the column."""
        return steps * self.scale

    def place(self, steps: float) -> float:
        """Convert a position back to the numbers of the column."""
        return float(self.offset) + self.length(steps)

    def position(self, value: float) -> float:
        """Find a number on this scale."""
        try:
            return float(Fraction(value) - Fraction(self.offset)) / self.scale
        except OverflowError:
            return math.inf


@dataclass(frozen=True)
class Sample:
    """The filled numbers of one group or column.

    `order` numbers the different values of the whole scale from low to high.
    """

    name: JsonValue
    values: Array
    unit: Unit
    order: Array
    source: pl.Series

    @property
    def rows(self) -> int:
        """Count the numbers."""
        return len(self.values)


def is_whole(values: pl.Series) -> bool:
    """Tell whether every number can be subtracted exactly."""
    return values.dtype.is_integer() and not isinstance(values.dtype, WIDEST)


def check_numbers(column: str, values: pl.Series) -> None:
    """Refuse a column that no test can use."""
    if values.is_empty():
        message = f"No row has a value in {column}."
        raise refuse(message)
    if not values.cast(pl.Float64).is_finite().all():
        message = f"Column {column} holds infinite values, which tests cannot use."
        raise refuse(message)


def on_one_scale(parts: Sequence[pl.Series]) -> tuple[Array, Array, Unit]:
    """Move numbers to the range from 0 to 2, and number them in order."""
    shared: type[pl.DataType] = pl.Float64
    if all(is_whole(part) for part in parts):
        shared = pl.Int128
    numbers = pl.concat([part.cast(shared).alias(NUMBER) for part in parts]).to_frame()
    start: float = numbers.select(pl.col(NUMBER).min()).item()
    moved = numbers.select((pl.col(NUMBER) - start).cast(pl.Float64)).to_series()
    top: float = moved.to_frame().select(pl.col(NUMBER).max()).item()
    if math.isinf(top):
        message = "The values are too far apart to calculate with."
        raise refuse(message)
    _fraction, exponent = math.frexp(top)
    unit = Unit(start, 2.0 ** (exponent - 1))
    order = numbers.to_series().rank("dense").cast(pl.Float64).to_numpy()
    return moved.to_numpy() / unit.scale, order, unit


def to_samples(parts: Sequence[Named]) -> list[Sample]:
    """Name the numbers on their common scale."""
    values, order, unit = on_one_scale([part for _name, part in parts])
    ends = np.cumsum([0, *(len(part) for _name, part in parts)]).tolist()
    return [
        Sample(name, values[start:end], unit, order[start:end], source)
        for (name, source), (start, end) in zip(parts, pairwise(ends), strict=True)
    ]


def apart(column: str, parts: Sequence[Named]) -> list[Sample]:
    """Take the groups of one column."""
    check_numbers(column, pl.concat([values for _name, values in parts]))
    return to_samples(parts)


def side_by_side(columns: Sequence[tuple[str, pl.Series]]) -> list[Sample]:
    """Take columns that are compared with each other."""
    for name, values in columns:
        check_numbers(name, values)
    return to_samples(columns)
