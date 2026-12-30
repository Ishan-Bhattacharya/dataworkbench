"""Exact differences and rank comparisons, whatever the range of the numbers."""

import math

import numpy as np
import polars as pl
from scipy import stats

from dataworkbench.inference.results import refuse
from dataworkbench.inference.samples import Array, Sample, Unit, is_whole

EXACT_WORK = 3_000
RELIABLE_DIGITS = 14
SMALLEST_POWER = 300
WIDEST_WHOLE = 2.0**64


def without_noise(moved: Array, left: Array, right: Array) -> Array:
    """Round away the noise of subtraction, judged by the size of each row."""
    size = np.maximum(np.abs(left), np.abs(right))
    size[size == 0] = 1
    digits = RELIABLE_DIGITS - np.floor(np.log10(size))
    whole = (left == np.floor(left)) & (right == np.floor(right))
    settled = moved.copy()
    fine = ~whole & (digits >= 0) & (digits <= SMALLEST_POWER)
    power = np.power(10.0, digits[fine])
    settled[fine] = np.round(moved[fine] * power) / power
    coarse = ~whole & (digits < 0)
    power = np.power(10.0, -digits[coarse])
    settled[coarse] = np.round(moved[coarse] / power) * power
    return settled


def on_own_scale(moved: Array) -> tuple[Array, Unit]:
    """Shrink differences to at most 2 without moving zero."""
    top = float(np.abs(moved).max())
    if math.isinf(top):
        message = "The values are too far apart to calculate with."
        raise refuse(message)
    _fraction, exponent = math.frexp(top)
    unit = Unit(0.0, 2.0 ** (exponent - 1))
    return moved / unit.scale, unit


def subtract(left: Array, right: Array) -> tuple[Array, Unit]:
    """Subtract numbers that may carry rounding noise."""
    with np.errstate(over="ignore"):
        moved = left - right
    return on_own_scale(without_noise(moved, left, right))


def between(first: Sample, second: Sample) -> tuple[Array, Unit]:
    """Subtract one column from another, row by row."""
    left, right = first.source, second.source
    if is_whole(left) and is_whole(right):
        moved = left.cast(pl.Int128) - right.cast(pl.Int128)
        return on_own_scale(moved.cast(pl.Float64).to_numpy())
    return subtract(left.cast(pl.Float64).to_numpy(), right.cast(pl.Float64).to_numpy())


def from_value(sample: Sample, value: float) -> tuple[Array, Unit]:
    """Subtract a value from every number of a column."""
    if is_whole(sample.source) and abs(value) < WIDEST_WHOLE:
        whole = math.floor(value)
        start = pl.Series([whole], dtype=pl.Int128)
        moved = (sample.source.cast(pl.Int128) - start).cast(pl.Float64)
        return on_own_scale(moved.to_numpy() - (value - whole))
    numbers = sample.source.cast(pl.Float64).to_numpy()
    return subtract(numbers, np.full(len(numbers), value))


def exact_chance(ranks: Array, rows: int, seen: float) -> float:
    """Count every way to pick rows whose ranks add up at least as unevenly."""
    doubled = np.rint(2 * ranks).astype(np.int64)
    top = int(np.sort(doubled)[-rows:].sum())
    ways = np.zeros((rows + 1, top + 1))
    ways[0, 0] = 1
    for rank in doubled.tolist():
        ways[1:, rank:] += ways[:-1, : top + 1 - rank]
    centre = rows * (len(ranks) + 1)
    uneven = np.abs(np.arange(top + 1) - centre) >= abs(round(2 * seen) - centre)
    return min(1.0, float(ways[rows][uneven].sum() / ways[rows].sum()))


def mann_whitney(first: Sample, second: Sample) -> tuple[float, float]:
    """Count how often the first group wins, and how surprising that is."""
    together = np.concatenate([first.order, second.order])
    if together.min() == together.max():
        return first.rows * second.rows / 2, 1.0
    ranks = stats.rankdata(together)
    total = float(ranks[: first.rows].sum())
    wins = total - first.rows * (first.rows + 1) / 2
    if min(first.rows, second.rows) * len(ranks) > EXACT_WORK:
        found = stats.mannwhitneyu(first.order, second.order, method="asymptotic")
        return wins, float(found.pvalue)
    if second.rows < first.rows:
        total = float(ranks[first.rows :].sum())
    return wins, exact_chance(ranks, min(first.rows, second.rows), total)
