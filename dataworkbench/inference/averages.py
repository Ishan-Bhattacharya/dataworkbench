"""Tests that compare averages, or ranks where averages mislead."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations

import numpy as np
from scipy import special, stats

from dataworkbench.inference.questions import ManyTest, SingleTest, TwoTest
from dataworkbench.inference.ranks import between, from_value, mann_whitney
from dataworkbench.inference.results import (
    Check,
    Effect,
    Estimate,
    EstimateKind,
    Finding,
    Group,
    Pair,
    effect,
    finite,
    refuse,
)
from dataworkbench.inference.samples import Array, Sample, Unit

MIN_ROWS = 2
COUPLE = 2
CONFIDENCE = 0.95
LEAST_ROWS, FEW_ROWS, SOME_ROWS = 4, 30, 200
LOPSIDED, VERY_LOPSIDED = 1, 2
UNEVEN = 2


@dataclass(frozen=True)
class Moments:
    """The shape of some numbers, in the steps of their scale."""

    rows: int
    mean: float
    variance: float
    skewness: float


@dataclass(frozen=True)
class Comparison:
    """A difference judged by the t distribution."""

    statistic: float
    df: float
    p_value: float
    low: float
    high: float


def moments(values: Array) -> Moments:
    """Describe numbers. Equal ones have no variance at all."""
    rows = len(values)
    if values.min() == values.max():
        return Moments(rows, float(values[0]), 0.0, 0.0)
    mean = float(values.mean())
    away = values - mean
    spread = float(np.mean(away**2))
    skewness = 0.0
    if spread**1.5 > 0:
        skewness = float(np.mean(away**3)) / spread**1.5
    return Moments(rows, mean, spread * rows / (rows - 1), skewness)


def compare(
    difference: float, error: float, df: float, comparisons: int = 1
) -> Comparison:
    """Judge a difference, allowing for the number of comparisons."""
    tail = (1 - CONFIDENCE) / 2 / comparisons
    margin = -float(special.stdtrit(df, tail)) * error
    statistic = difference / error
    chance = 2 * float(special.stdtr(df, -abs(statistic))) * comparisons
    return Comparison(
        statistic, df, min(1.0, chance), difference - margin, difference + margin
    )


def welch(first: Moments, second: Moments, comparisons: int = 1) -> Comparison:
    """Compare two averages without assuming equal spread."""
    left, right = first.variance / first.rows, second.variance / second.rows
    share = left / (left + right)
    df = 1 / (share**2 / (first.rows - 1) + (1 - share) ** 2 / (second.rows - 1))
    error = math.sqrt(left + right)
    return compare(first.mean - second.mean, error, df, comparisons)


def student(first: Moments, second: Moments) -> Comparison:
    """Compare two averages, assuming equal spread."""
    df = first.rows + second.rows - 2
    within = (first.rows - 1) * first.variance + (second.rows - 1) * second.variance
    error = math.sqrt(within / df * (1 / first.rows + 1 / second.rows))
    return compare(first.mean - second.mean, error, df)


def described(sample: Sample) -> Group:
    """Report a group in the numbers of its column."""
    found, unit = moments(sample.values), sample.unit
    return Group(
        name=sample.name,
        rows=sample.rows,
        mean=finite(unit.place(found.mean)),
        median=finite(unit.place(float(np.median(sample.values)))),
        std=finite(unit.length(math.sqrt(found.variance))),
    )


def independence(what: str = "row") -> Check:
    """Remind the reader of what data cannot show."""
    detail = f"The data cannot show this: each {what} must be a separate observation."
    return Check(kind="independence", passed=None, detail=detail)


def is_lopsided(found: Moments) -> bool:
    """Tell whether an average of these numbers may mislead a t-test."""
    skewness = abs(found.skewness)
    if found.rows < FEW_ROWS:
        return skewness > LOPSIDED
    return found.rows < SOME_ROWS and skewness > VERY_LOPSIDED


def shape_check(parts: Sequence[tuple[object, Moments]]) -> Check:
    """Look for small, lopsided samples."""
    problems = [
        f"{name} is lopsided (skewness {found.skewness:.1f})"
        f" and has only {found.rows} rows"
        for name, found in parts
        if is_lopsided(found)
    ]
    if problems:
        return Check(kind="shape", passed=False, detail="; ".join(problems) + ".")
    if min(found.rows for _name, found in parts) < LEAST_ROWS:
        detail = "There are too few rows to tell."
        return Check(kind="shape", passed=None, detail=detail)
    detail = "The values are even enough for the number of rows."
    return Check(kind="shape", passed=True, detail=detail)


def spread_check(first: Moments, second: Moments) -> Check:
    """Look for groups whose spread differs too much for Student's test."""
    low, high = sorted((math.sqrt(first.variance), math.sqrt(second.variance)))
    if high > UNEVEN * low:
        detail = "One group is spread over twice as widely as the other."
        return Check(kind="spread", passed=False, detail=detail)
    detail = "The groups are spread about equally."
    return Check(kind="spread", passed=True, detail=detail)


def check_rows(sample: Sample, what: str) -> None:
    """Refuse a sample without enough rows to vary."""
    if sample.rows < MIN_ROWS:
        message = f"{what} has {sample.rows} row; the test needs at least {MIN_ROWS}."
        raise refuse(message)


def estimated(
    kind: EstimateKind, found: Comparison, unit: Unit, start: float = 0
) -> Estimate:
    """Report a difference in the numbers of the column, from a starting value."""
    middle = unit.length((found.low + found.high) / 2)
    distance = None
    if kind == "mean":
        distance = finite(middle)
    return Estimate(
        kind=kind,
        value=finite(start + middle),
        low=finite(start + unit.length(found.low)),
        high=finite(start + unit.length(found.high)),
        distance=distance,
    )


def signed_ranks(differences: Array, groups: list[Group], what: str) -> Finding:
    """Compare the ranks of rises and falls."""
    moved = differences[differences != 0]
    found = stats.wilcoxon(moved)
    ranks = stats.rankdata(np.abs(moved))
    rises, total = float(ranks[moved > 0].sum()), float(ranks.sum())
    return Finding(
        statistic_name="W",
        statistic=min(rises, total - rises),
        df=[],
        p_value=float(found.pvalue),
        effect=effect("rank_biserial", (2 * rises - total) / total),
        groups=groups,
        pairs=[],
        checks=[independence(what)],
    )


def by_averages(
    result: Comparison,
    estimate: Estimate,
    size: Effect,
    groups: list[Group],
    checks: list[Check],
) -> Finding:
    """Report a comparison of averages."""
    return Finding(
        statistic_name="t",
        statistic=result.statistic,
        df=[result.df],
        p_value=result.p_value,
        estimate=estimate,
        effect=size,
        groups=groups,
        pairs=[],
        checks=checks,
    )


def one_average(sample: Sample, value: float, test: SingleTest) -> Finding:
    """Compare the average of a column with a value."""
    check_rows(sample, f"Column {sample.name}")
    target = sample.unit.position(value)
    if math.isinf(target):
        message = f"{value} is too far from the values of {sample.name}."
        raise refuse(message)
    if all_equal([sample]) and sample.values[0] != target:
        message = f"Every value of {sample.name} is the same."
        raise refuse(message)
    if test == "wilcoxon":
        differences, _unit = from_value(sample, value)
        if not differences.any():
            message = f"Every value of {sample.name} equals {value}."
            raise refuse(message)
        return signed_ranks(differences, [described(sample)], "row")
    found = moments(sample.values)
    if found.variance == 0:
        message = f"Every value of {sample.name} is the same."
        raise refuse(message)
    distance = found.mean - target
    result = compare(distance, math.sqrt(found.variance / found.rows), found.rows - 1)
    estimate = estimated("mean", result, sample.unit, value)
    size = effect("cohen_d", distance / math.sqrt(found.variance))
    checks = [shape_check([(sample.name, found)]), independence()]
    return by_averages(result, estimate, size, [described(sample)], checks)


def paired(first: Sample, second: Sample, test: SingleTest) -> Finding:
    """Compare two columns row by row."""
    check_rows(first, "The pair of columns")
    groups = [described(first), described(second)]
    differences, unit = between(first, second)
    if not differences.any():
        message = f"{first.name} equals {second.name} in every row."
        raise refuse(message)
    if test == "wilcoxon":
        return signed_ranks(differences, groups, "pair")
    found = moments(differences)
    if found.variance == 0:
        message = f"The difference between {first.name} and {second.name} never varies."
        raise refuse(message)
    result = compare(found.mean, math.sqrt(found.variance / found.rows), found.rows - 1)
    estimate = estimated("difference", result, unit)
    size = effect("cohen_d", found.mean / math.sqrt(found.variance))
    checks = [shape_check([("The difference", found)]), independence("pair")]
    return by_averages(result, estimate, size, groups, checks)


def all_equal(samples: Sequence[Sample]) -> bool:
    """Tell whether every number of every group is the same."""
    lowest = min(float(sample.order.min()) for sample in samples)
    return lowest == max(float(sample.order.max()) for sample in samples)


def check_groups(samples: Sequence[Sample]) -> None:
    """Refuse groups that are too small to compare."""
    for sample in samples:
        check_rows(sample, f"Group {sample.name}")


def two_groups(first: Sample, second: Sample, test: TwoTest) -> Finding:
    """Compare two groups of one column."""
    check_groups([first, second])
    groups = [described(first), described(second)]
    if test == "mann_whitney":
        return two_ranked(first, second, groups)
    left, right = moments(first.values), moments(second.values)
    if left.variance + right.variance == 0:
        message = "Every value is the same within each group."
        raise refuse(message)
    checks = [shape_check([(first.name, left), (second.name, right)])]
    result = welch(left, right)
    if test == "student":
        result = student(left, right)
        checks.append(spread_check(left, right))
    spread = math.sqrt((left.variance + right.variance) / 2)
    estimate = estimated("difference", result, first.unit)
    size = effect("cohen_d", (left.mean - right.mean) / spread)
    checks.append(independence())
    return by_averages(result, estimate, size, groups, checks)


def two_ranked(first: Sample, second: Sample, groups: list[Group]) -> Finding:
    """Compare which group tends to have higher values."""
    if all_equal([first, second]):
        message = "Every value is the same in both groups."
        raise refuse(message)
    wins, chance = mann_whitney(first, second)
    share = 2 * wins / (first.rows * second.rows) - 1
    return Finding(
        statistic_name="U",
        statistic=wins,
        df=[],
        p_value=chance,
        effect=effect("rank_biserial", share),
        groups=groups,
        pairs=[],
        checks=[independence()],
    )


def welch_pairs(samples: Sequence[Sample]) -> list[Pair]:
    """Compare the averages of every two groups."""
    found = [(sample, moments(sample.values)) for sample in samples]
    couples = list(combinations(found, 2))
    pairs: list[Pair] = []
    for (first, left), (second, right) in couples:
        result, unit = welch(left, right, len(couples)), first.unit
        pairs.append(
            Pair(
                first=first.name,
                second=second.name,
                difference=finite(unit.length(left.mean - right.mean)),
                low=finite(unit.length(result.low)),
                high=finite(unit.length(result.high)),
                p_value=result.p_value,
            )
        )
    return pairs


def ranked_pairs(samples: Sequence[Sample]) -> list[Pair]:
    """Compare the ranks of every two groups."""
    couples = list(combinations(samples, 2))
    pairs: list[Pair] = []
    for first, second in couples:
        _wins, chance = mann_whitney(first, second)
        corrected = min(1.0, chance * len(couples))
        pairs.append(Pair(first=first.name, second=second.name, p_value=corrected))
    return pairs


def welch_anova(samples: Sequence[Sample]) -> Finding:
    """Compare many averages without assuming equal spread."""
    found = [moments(sample.values) for sample in samples]
    for sample, item in zip(samples, found, strict=True):
        if item.variance == 0:
            message = (
                f"Every value in group {sample.name} is the same."
                " Compare the ranks with Kruskal-Wallis instead."
            )
            raise refuse(message)
    count = len(found)
    least = min(item.variance / item.rows for item in found)
    weights = [least / (item.variance / item.rows) for item in found]
    total = sum(weights)
    centre = sum(w * item.mean for w, item in zip(weights, found, strict=True)) / total
    between = sum(
        w * (item.mean - centre) ** 2 for w, item in zip(weights, found, strict=True)
    ) / (least * (count - 1))
    doubt = sum(
        (1 - w / total) ** 2 / (item.rows - 1)
        for w, item in zip(weights, found, strict=True)
    )
    statistic = between / (1 + 2 * (count - 2) / (count**2 - 1) * doubt)
    df = [float(count - 1), (count**2 - 1) / (3 * doubt)]
    gain = (count - 1) * (statistic - 1)
    rows = sum(item.rows for item in found)
    named = [(sample.name, item) for sample, item in zip(samples, found, strict=True)]
    return Finding(
        statistic_name="F",
        statistic=statistic,
        df=df,
        p_value=float(special.fdtrc(df[0], df[1], statistic)),
        effect=effect("omega_squared", max(0.0, gain / (gain + rows))),
        groups=[described(sample) for sample in samples],
        pairs=welch_pairs(samples),
        checks=[shape_check(named), independence()],
    )


def kruskal(samples: Sequence[Sample]) -> Finding:
    """Compare the ranks of many groups."""
    if all_equal(samples):
        message = "Every value is the same in all groups."
        raise refuse(message)
    found = stats.kruskal(*(sample.order for sample in samples))
    pairs = ranked_pairs(samples)
    chance = float(found.pvalue)
    if len(samples) == COUPLE:
        chance = pairs[0].p_value
    statistic, rows = float(found.statistic), sum(sample.rows for sample in samples)
    return Finding(
        statistic_name="H",
        statistic=statistic,
        df=[float(len(samples) - 1)],
        p_value=chance,
        effect=effect("epsilon_squared", statistic / (rows - 1)),
        groups=[described(sample) for sample in samples],
        pairs=pairs,
        checks=[independence()],
    )


def many_groups(samples: Sequence[Sample], test: ManyTest) -> Finding:
    """Compare several groups of one column, then every two of them."""
    check_groups(samples)
    if test == "kruskal":
        return kruskal(samples)
    return welch_anova(samples)
