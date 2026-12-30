"""Tests that ask whether two columns are related."""

import math
from collections.abc import Sequence

import numpy as np
from pydantic import JsonValue
from scipy import special, stats

from dataworkbench.inference.averages import (
    CONFIDENCE,
    independence,
    moments,
    shape_check,
)
from dataworkbench.inference.questions import CategoryTest, NumberTest
from dataworkbench.inference.results import (
    Check,
    Estimate,
    Finding,
    Group,
    effect,
    refuse,
)
from dataworkbench.inference.samples import Array, Sample
from dataworkbench.json_values import to_json

MIN_PEARSON, MIN_SPEARMAN = 4, 10
EXACT_ROWS = 10_000
FEW_EXPECTED = 5
RARE_SHARE = 0.2
BINARY = 2
TWO_BY_TWO = (BINARY, BINARY)
NORMAL_MARGIN = float(special.ndtri((1 + CONFIDENCE) / 2))


def expected_check(expected: Array) -> Check:
    """Look for combinations too rare for the chi-square approximation."""
    if (expected < FEW_EXPECTED).mean() > RARE_SHARE or expected.min() < 1:
        detail = "Some combinations are too rare for this test to be reliable."
        return Check(kind="expected_counts", passed=False, detail=detail)
    detail = "Every combination is common enough."
    return Check(kind="expected_counts", passed=True, detail=detail)


def odds_ratio(counts: Array) -> Estimate:
    """Estimate how much the odds differ, with an interval that stays fast."""
    whole = counts.astype(np.int64)
    if whole.sum() <= EXACT_ROWS:
        exact = stats.contingency.odds_ratio(whole)
        limits = exact.confidence_interval(CONFIDENCE)
        return Estimate(
            kind="odds_ratio",
            value=to_json(float(exact.statistic)),
            low=to_json(float(limits.low)),
            high=to_json(float(limits.high)),
            method="exact",
        )
    method, cells = "Woolf", counts
    if not counts.all():
        method, cells = "Woolf, with 0.5 added to each count", counts + 0.5
    (a, b), (c, d) = cells.tolist()
    middle = math.log(a) + math.log(d) - math.log(b) - math.log(c)
    margin = NORMAL_MARGIN * math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    return Estimate(
        kind="odds_ratio",
        value=to_json(plain_ratio(counts)),
        low=math.exp(middle - margin),
        high=math.exp(middle + margin),
        method=method,
    )


def plain_ratio(counts: Array) -> float:
    """Divide the odds of the first row by those of the second."""
    (a, b), (c, d) = counts.tolist()
    if b * c == 0:
        return math.inf
    return float(a * d / (b * c))


def two_categories(
    counts: Array,
    rows: Sequence[JsonValue],
    columns: Sequence[JsonValue],
    test: CategoryTest,
) -> Finding:
    """Test a table that counts every combination of two categories."""
    if min(len(rows), len(columns)) < BINARY:
        message = "Both columns need at least two different values."
        raise refuse(message)
    found = stats.chi2_contingency(counts, correction=False)
    statistic = float(found.statistic)
    share = statistic / float(counts.sum()) / (min(counts.shape) - 1)
    strength = effect("cramer_v", min(1.0, math.sqrt(share)))
    sizes = counts.sum(axis=1).astype(np.int64).tolist()
    groups = [Group(name=n, rows=size) for n, size in zip(rows, sizes, strict=True)]
    if test == "chi_square":
        return Finding(
            statistic_name="chi-square",
            statistic=statistic,
            df=[float(found.dof)],
            p_value=float(found.pvalue),
            effect=strength,
            groups=groups,
            pairs=[],
            checks=[expected_check(found.expected_freq), independence()],
        )
    if counts.shape != TWO_BY_TWO:
        message = "Fisher's exact test needs exactly two values in both columns."
        raise refuse(message)
    exact = stats.fisher_exact(counts.astype(np.int64))
    return Finding(
        df=[],
        p_value=float(exact.pvalue),
        estimate=odds_ratio(counts),
        effect=strength,
        groups=groups,
        pairs=[],
        checks=[independence()],
    )


def correlation(x: Array, y: Array) -> float:
    """Measure how closely two varied columns follow a straight line."""
    left, right = x - x.mean(), y - y.mean()
    left, right = left / np.linalg.norm(left), right / np.linalg.norm(right)
    return max(-1.0, min(1.0, float(left @ right)))


def chance_of(value: float, rows: int) -> float:
    """Return how surprising a correlation is among unrelated columns."""
    if abs(value) == 1:
        return 0.0
    statistic = value * math.sqrt((rows - 2) / ((1 - value) * (1 + value)))
    return 2 * float(special.stdtr(rows - 2, -abs(statistic)))


def limits_of(value: float, rows: int) -> tuple[float, float]:
    """Return the 95% interval of a Pearson correlation."""
    if abs(value) == 1:
        return value, value
    margin = NORMAL_MARGIN / math.sqrt(rows - 3)
    middle = math.atanh(value)
    return math.tanh(middle - margin), math.tanh(middle + margin)


def check_varied(x: Sample, y: Sample, least: int) -> None:
    """Refuse columns that cannot show a relationship."""
    if x.rows < least:
        message = f"Only {x.rows} rows are filled; the test needs at least {least}."
        raise refuse(message)
    for sample in (x, y):
        if sample.order.min() == sample.order.max():
            message = f"Every value of {sample.name} is the same."
            raise refuse(message)


def related(
    value: float, rows: int, estimate: Estimate, checks: list[Check]
) -> Finding:
    """Report a correlation."""
    return Finding(
        statistic_name="r",
        statistic=value,
        df=[float(rows - 2)],
        p_value=chance_of(value, rows),
        estimate=estimate,
        effect=effect("r", value),
        groups=[],
        pairs=[],
        checks=[*checks, independence()],
    )


def two_numbers(x: Sample, y: Sample, test: NumberTest) -> Finding:
    """Test whether two columns rise and fall together."""
    if test == "spearman":
        check_varied(x, y, MIN_SPEARMAN)
        value = correlation(stats.rankdata(x.order), stats.rankdata(y.order))
        return related(value, x.rows, Estimate(kind="correlation", value=value), [])
    check_varied(x, y, MIN_PEARSON)
    value = correlation(x.values, y.values)
    low, high = limits_of(value, x.rows)
    estimate = Estimate(kind="correlation", value=value, low=low, high=high)
    parts = [(sample.name, moments(sample.values)) for sample in (x, y)]
    return related(value, x.rows, estimate, [shape_check(parts)])
