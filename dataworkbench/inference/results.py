"""What a hypothesis test reports, free of SciPy so the engine can load it."""

import math
from collections.abc import Mapping
from typing import Literal

from pydantic import JsonValue

from dataworkbench.contracts import Contract, ErrorCode, OperationFailedError

type EstimateKind = Literal["mean", "difference", "correlation", "odds_ratio"]
type EffectKind = Literal[
    "cohen_d", "rank_biserial", "omega_squared", "epsilon_squared", "cramer_v", "r"
]
type Size = Literal["negligible", "small", "medium", "large"]
type CheckKind = Literal["shape", "spread", "expected_counts", "independence"]

SIZES: tuple[Size, ...] = ("negligible", "small", "medium", "large")
STANDARDISED = (0.2, 0.5, 0.8)
CORRELATED = (0.1, 0.3, 0.5)
EXPLAINED = (0.01, 0.06, 0.14)
LIMITS: Mapping[EffectKind, tuple[float, float, float]] = {
    "cohen_d": STANDARDISED,
    "rank_biserial": CORRELATED,
    "cramer_v": CORRELATED,
    "r": CORRELATED,
    "omega_squared": EXPLAINED,
    "epsilon_squared": EXPLAINED,
}


class Estimate(Contract):
    """The size of the answer, with its 95% interval where one exists.

    `distance` is how far an average lies from the value it is compared with.
    """

    kind: EstimateKind
    value: JsonValue
    low: JsonValue = None
    high: JsonValue = None
    distance: JsonValue = None
    method: str | None = None


class Effect(Contract):
    """How large the effect is, whatever the number of rows."""

    kind: EffectKind
    value: float
    size: Size


class Group(Contract):
    """The rows of one group, column or category."""

    name: JsonValue
    rows: int
    mean: float | None = None
    median: float | None = None
    std: float | None = None


class Check(Contract):
    """One assumption. `passed` is missing when the data cannot show it."""

    kind: CheckKind
    passed: bool | None
    detail: str


class Pair(Contract):
    """Two of many groups, corrected for the number of comparisons."""

    first: JsonValue
    second: JsonValue
    difference: float | None = None
    low: float | None = None
    high: float | None = None
    p_value: float


class Finding(Contract):
    """The complete result of one test."""

    statistic_name: str | None = None
    statistic: float | None = None
    df: list[float]
    p_value: float
    estimate: Estimate | None = None
    effect: Effect
    groups: list[Group]
    pairs: list[Pair]
    checks: list[Check]


def refuse(message: str) -> OperationFailedError:
    """Build the failure of a test that would give a doubtful answer."""
    return OperationFailedError(ErrorCode.TEST_REFUSED, message)


def effect(kind: EffectKind, value: float) -> Effect:
    """Put an effect in words."""
    passed = sum(abs(value) >= limit for limit in LIMITS[kind])
    return Effect(kind=kind, value=value, size=SIZES[passed])


def finite(value: float) -> float | None:
    """Return a number that JSON can hold, or nothing."""
    if math.isfinite(value):
        return value
    return None
