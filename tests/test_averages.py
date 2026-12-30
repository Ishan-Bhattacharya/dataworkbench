"""Tests on averages and ranks agree with SciPy and refuse doubtful data."""

import math
import statistics
from itertools import combinations
from typing import Literal

import numpy as np
import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import stats

from dataworkbench.contracts import OperationFailedError
from dataworkbench.inference.averages import (
    many_groups,
    one_average,
    paired,
    two_groups,
)
from dataworkbench.inference.results import EffectKind, Finding, effect
from dataworkbench.inference.samples import Sample, apart, side_by_side

LARGE = 2**60
TWO_TESTS: tuple[Literal["welch", "student", "mann_whitney"], ...] = (
    "welch",
    "student",
    "mann_whitney",
)
type Numbers = list[int] | list[float]
VALUES = st.lists(st.integers(-50, 50), min_size=3, max_size=30, unique=True)
TIED = st.lists(st.integers(0, 5), min_size=2, max_size=12)


def groups(**columns: Numbers) -> list[Sample]:
    """Put named groups on one scale."""
    return apart("price", [(name, pl.Series(found)) for name, found in columns.items()])


def pair(first: Numbers, second: Numbers) -> tuple[Sample, Sample]:
    """Put two columns on one scale."""
    found = side_by_side([("before", pl.Series(first)), ("after", pl.Series(second))])
    return found[0], found[1]


def two(first: Numbers, second: Numbers) -> tuple[Sample, Sample]:
    """Put groups a and b on one scale."""
    found = groups(a=first, b=second)
    return found[0], found[1]


def one(values: Numbers) -> Sample:
    """Put one column on its own scale."""
    return groups(price=values)[0]


def close(wanted: float) -> object:
    """Allow only rounding errors."""
    return pytest.approx(wanted, rel=1e-9, abs=1e-12)


def interval(found: Finding) -> tuple[object, object]:
    """Return the ends of the interval."""
    assert found.estimate is not None
    return found.estimate.low, found.estimate.high


@settings(max_examples=60, deadline=None)
@given(VALUES, VALUES)
def test_two_groups_match_scipy(first: list[int], second: list[int]) -> None:
    """Welch's and Student's tests agree with another implementation."""
    for equal in (False, True):
        found = two_groups(*two(first, second), TWO_TESTS[equal])
        wanted = stats.ttest_ind(first, second, equal_var=equal)
        limits = wanted.confidence_interval()
        assert found.statistic == close(float(wanted.statistic))
        assert found.df == [close(float(wanted.df))]
        assert found.p_value == close(float(wanted.pvalue))
        assert interval(found) == (close(limits.low), close(limits.high))
    spread = (statistics.variance(first) + statistics.variance(second)) / 2
    distance = statistics.fmean(first) - statistics.fmean(second)
    strength = two_groups(*two(first, second), "welch").effect
    assert strength.value == close(distance / math.sqrt(spread))


@settings(max_examples=60, deadline=None)
@given(VALUES, st.integers(-60, 60))
def test_one_average_matches_scipy(values: list[int], target: int) -> None:
    """The one-sample test reports the average and its distance."""
    found = one_average(one(values), target, "t")
    wanted = stats.ttest_1samp(values, target)
    limits = wanted.confidence_interval()
    assert found.statistic == close(float(wanted.statistic))
    assert found.p_value == close(float(wanted.pvalue))
    assert interval(found) == (close(limits.low), close(limits.high))
    assert found.estimate is not None
    assert found.estimate.value == close(statistics.fmean(values))
    assert found.estimate.distance == close(statistics.fmean(values) - target)


def test_paired_equals_one_sample_of_differences() -> None:
    """Pairs are compared row by row."""
    first, second = [5, 7, 9, 12, 20], [4, 7, 5, 11, 14]
    found = paired(*pair(first, second), "t")
    wanted = one_average(one([1, 0, 4, 1, 6]), 0, "t")
    assert found.statistic == close(wanted.statistic or 0)
    assert found.p_value == close(wanted.p_value)
    assert found.estimate is not None
    assert wanted.estimate is not None
    assert found.estimate.value == wanted.estimate.value


def test_two_groups_anova_equals_welch_squared() -> None:
    """With two groups, F is the square of t."""
    couple = two([1, 2, 3, 9], [4, 6, 11, 30])
    many, plain = many_groups(couple, "welch_anova"), two_groups(*couple, "welch")
    assert plain.statistic is not None
    assert many.statistic == close(plain.statistic**2)
    assert many.p_value == close(plain.p_value)


def test_anova_and_kruskal_match_scipy() -> None:
    """Three groups agree with another implementation."""
    values = [[1, 2, 3, 9], [4, 6, 11, 30, 31], [7, 7, 8]]
    three = groups(a=values[0], b=values[1], c=values[2])
    anova = many_groups(three, "welch_anova")
    wanted = stats.f_oneway(*values, equal_var=False)
    assert anova.statistic == close(float(wanted.statistic))
    assert anova.p_value == close(float(wanted.pvalue))
    ranks = many_groups(three, "kruskal")
    ranked = stats.kruskal(*values)
    assert ranks.statistic == close(float(ranked.statistic))
    assert ranks.p_value == close(float(ranked.pvalue))
    assert ranks.effect.value == close(float(ranked.statistic) / 11)


@settings(max_examples=60, deadline=None)
@given(TIED, TIED)
def test_rank_tests_match_counting(first: list[int], second: list[int]) -> None:
    """The rank effect counts which group wins each comparison."""
    if len(set(first + second)) == 1:
        return
    found = two_groups(*two(first, second), "mann_whitney")
    wins = sum((a > b) - (a < b) for a in first for b in second)
    pairs = len(first) * len(second)
    assert found.effect.value == close(wins / pairs)
    assert found.statistic == close((wins + pairs) / 2)
    assert found.estimate is None


def test_signed_ranks_ignore_rounding_noise() -> None:
    """Differences that are equal on paper are ties."""
    first, second = [0.3, 0.4, 1.1, 0.5], [0.2, 0.3, 1.0, 0.7]
    found = paired(*pair(first, second), "wilcoxon")
    assert found.statistic == 4
    assert found.effect.value == close(0.2)
    with pytest.raises(OperationFailedError, match="difference"):
        _ = paired(*pair([0.3, 0.4, 1.1], [0.2, 0.3, 1.0]), "t")


def test_pairs_are_corrected() -> None:
    """Every p-value and interval allows for the number of comparisons."""
    values = {"a": [1, 2, 3, 4], "b": [2, 3, 5, 6], "c": [20, 21, 25, 26]}
    found = many_groups(groups(**values), "welch_anova")
    assert [(item.first, item.second) for item in found.pairs] == [
        ("a", "b"),
        ("a", "c"),
        ("b", "c"),
    ]
    for item, (left, right) in zip(
        found.pairs, combinations(values.values(), 2), strict=True
    ):
        plain = stats.ttest_ind(left, right, equal_var=False).pvalue
        assert item.p_value == close(min(1, 3 * float(plain)))
        assert item.low is not None
        assert item.high is not None
        assert (item.low > 0 or item.high < 0) == (item.p_value < 0.05)
    ranked = many_groups(groups(**values), "kruskal").pairs
    assert [item.difference for item in ranked] == [None] * 3


@pytest.mark.parametrize(
    ("kind", "value", "size"),
    [
        ("cohen_d", 0.19, "negligible"),
        ("cohen_d", 0.2, "small"),
        ("cohen_d", -0.5, "medium"),
        ("cohen_d", 0.8, "large"),
        ("rank_biserial", -0.1, "small"),
        ("cramer_v", 0.3, "medium"),
        ("r", 0.5, "large"),
        ("omega_squared", 0.009, "negligible"),
        ("epsilon_squared", 0.06, "medium"),
        ("omega_squared", 0.14, "large"),
    ],
)
def test_effect_words(kind: EffectKind, value: float, size: str) -> None:
    """Each kind of effect has its own limits."""
    assert effect(kind, value).size == size


def test_small_and_constant_data_is_refused() -> None:
    """No test pretends to know what the data cannot show."""
    with pytest.raises(OperationFailedError, match="Group b has 1 row"):
        _ = two_groups(*two([1, 2], [3]), "welch")
    with pytest.raises(OperationFailedError, match="Every value"):
        _ = two_groups(*two([1, 1], [3, 3]), "welch")
    with pytest.raises(OperationFailedError, match="Every value"):
        _ = two_groups(*two([1, 1], [1, 1]), "mann_whitney")
    with pytest.raises(OperationFailedError, match="Every value"):
        _ = one_average(one([0.1] * 5), 0, "t")
    with pytest.raises(OperationFailedError, match="equals 4"):
        _ = one_average(one([4, 4, 4]), 4, "wilcoxon")
    with pytest.raises(OperationFailedError, match="group b is the same"):
        _ = many_groups(groups(a=[1, 2], b=[3, 3], c=[4, 5]), "welch_anova")
    with pytest.raises(OperationFailedError, match="Every value"):
        _ = many_groups(groups(a=[1, 1], b=[1, 1]), "kruskal")


def test_unusable_numbers_are_refused() -> None:
    """Infinite and empty data and impossible distances are named."""
    with pytest.raises(OperationFailedError, match="price holds infinite"):
        _ = groups(a=[1.0, math.inf])
    with pytest.raises(OperationFailedError, match="after holds infinite"):
        _ = pair([1.0, 2.0], [1.0, -math.inf])
    with pytest.raises(OperationFailedError, match="too far apart"):
        _ = groups(a=[-1.7e308, 1.7e308])
    with pytest.raises(OperationFailedError, match="No row"):
        _ = apart("price", [("a", pl.Series([], dtype=pl.Int64))])
    with pytest.raises(OperationFailedError, match="too far from"):
        _ = one_average(one([1e-300, 2e-300]), 1e200, "t")


def test_one_constant_group_can_be_compared() -> None:
    """Only one of two groups needs variation."""
    found = two_groups(*two([5, 5, 5], [1, 2, 3]), "welch")
    assert found.df == [close(2)]
    ranked = two_groups(*two([5, 5, 5], [1, 1, 1]), "mann_whitney")
    assert ranked.effect.value == 1


def test_checks_warn_about_shape_and_spread() -> None:
    """Each assumption is judged, and independence is only a reminder."""
    curve = [float(value) for value in stats.expon.ppf(np.linspace(0.02, 0.98, 20))]
    even = [float(value) for value in stats.norm.ppf(np.linspace(0.001, 0.999, 500))]
    skewed = two_groups(*two(curve, even), "welch").checks
    assert [(item.kind, item.passed) for item in skewed] == [
        ("shape", False),
        ("independence", None),
    ]
    assert "a is lopsided" in skewed[0].detail
    wide = [3 * value for value in even]
    equal = two_groups(*two(even, wide), "student").checks
    assert [(item.kind, item.passed) for item in equal] == [
        ("shape", True),
        ("spread", False),
        ("independence", None),
    ]
    ranked = two_groups(*two(curve, even), "mann_whitney").checks
    assert [item.kind for item in ranked] == ["independence"]


@pytest.mark.parametrize("start", [0, 8 * 10**15, LARGE])
def test_close_large_integers_keep_their_differences(start: int) -> None:
    """The size of the values changes nothing but the averages."""
    first, second = [1, 2, 3, 9], [4, 6, 11, 30]
    moved = two([start + v for v in first], [start + v for v in second])
    found, wanted = (
        two_groups(*moved, "welch"),
        two_groups(*two(first, second), "welch"),
    )
    assert (found.statistic, found.p_value) == (wanted.statistic, wanted.p_value)
    assert found.estimate == wanted.estimate
    single = one_average(moved[0], start + 3, "t")
    assert single.statistic == one_average(one(first), 3, "t").statistic


@pytest.mark.parametrize("scale", [1e155, 1e-200, 5e306])
def test_extreme_scales_do_not_matter(scale: float) -> None:
    """Squares of extreme values neither overflow nor vanish."""
    first, second = [1.0, 2.0, 3.0, 9.0], [4.0, 6.0, 11.0, 30.0]
    moved = two([scale * v for v in first], [scale * v for v in second])
    found = two_groups(*moved, "welch")
    wanted = two_groups(*two(first, second), "welch")
    assert found.p_value == close(wanted.p_value)
    assert found.effect.value == close(wanted.effect.value)


@pytest.mark.filterwarnings("error")
def test_no_warning_escapes() -> None:
    """Ties, constant groups and nearly equal values are handled quietly."""
    nearly = [0.1, 0.1, math.nextafter(0.1, 1)]
    for test in TWO_TESTS:
        found = two_groups(*two(nearly, [0.2, 0.2, 0.2]), test)
        assert 0 <= found.p_value <= 1
    tiny = [0.0, 1e-200, 2e-200]
    assert two_groups(*two(tiny, [1.0, 2.0, 3.0]), "welch").p_value < 0.2
    with pytest.raises(OperationFailedError, match="Every value"):
        _ = two_groups(*two(tiny, [1.0, 1.0]), "welch")
    assert many_groups(
        groups(a=nearly, b=[1.0, 1.0, 2.0], c=[1.0, 2.0, 2.0]), "kruskal"
    ).pairs
    assert paired(*pair([1, 2, 3, 4], [1, 2, 3, 5]), "wilcoxon").p_value == 1


def by_shuffling(first: Numbers, second: Numbers) -> float:
    """Count the ways to split the numbers that are at least as uneven."""
    ranks = stats.rankdata([*first, *second])
    centre = len(first) * (len(ranks) + 1) / 2
    gaps = [
        abs(sum(chosen) - centre) for chosen in combinations(ranks.tolist(), len(first))
    ]
    seen = abs(float(ranks[: len(first)].sum()) - centre)
    return sum(gap >= seen - 1e-9 for gap in gaps) / len(gaps)


SMALL = st.lists(st.integers(0, 5), min_size=2, max_size=6)


@settings(max_examples=60, deadline=None)
@given(SMALL, SMALL)
def test_small_groups_are_ranked_exactly(first: list[int], second: list[int]) -> None:
    """Small groups with ties get their real p-value, alone or among many."""
    if len(set(first + second)) == 1:
        return
    wanted = close(by_shuffling(first, second))
    assert two_groups(*two(first, second), "mann_whitney").p_value == wanted
    many = many_groups(two(first, second), "kruskal")
    assert (many.p_value, many.pairs[0].p_value) == (wanted, wanted)


def test_a_rare_group_does_not_stall() -> None:
    """A few rows are compared with very many without counting every split."""
    many = np.random.default_rng(1).normal(size=200_000).tolist()
    found = two_groups(*two([0.1, 0.2, 0.3, 2.5, 3.5], many), "mann_whitney")
    wanted = stats.mannwhitneyu([0.1, 0.2, 0.3, 2.5, 3.5], many, method="asymptotic")
    assert found.p_value == close(float(wanted.pvalue))


def test_wide_integers_keep_their_differences() -> None:
    """Rows far from each other are still compared exactly."""
    first = [0, 10**16, 2 * 10**16, 3 * 10**16]
    gaps = [100, 250, 300, 520]
    second = [value + gap for value, gap in zip(first, gaps, strict=True)]
    found = paired(*pair(second, first), "t")
    assert found.estimate is not None
    assert found.estimate.value == 292.5
    assert found.p_value == close(float(stats.ttest_1samp(gaps, 0).pvalue))
    assert paired(*pair(second, first), "wilcoxon").p_value == 0.125


def test_ranks_come_from_the_original_values() -> None:
    """One distant value does not turn the others into ties."""
    first = [0, *(2**62 + step for step in range(4))]
    second = [2**62 + step for step in (4, 5, 6)]
    assert two_groups(*two(first, second), "mann_whitney").effect.value == -1
    assert many_groups(two(first, second), "kruskal").p_value == close(2 / 56)


def test_small_differences_survive_a_large_one() -> None:
    """Noise is judged by the size of each row, not of the whole column."""
    before = [float(step) for step in range(1, 11)]
    after = [value + value / 1000 for value in before]
    found = paired(*pair([*after, 1.5e13], [*before, 1e13]), "wilcoxon")
    assert found.p_value == close(2 / 2**11)
    tiny = [1e-20, 3e-19, 2e-18, 5e-17, 1e-16, 0.5, 0.9]
    assert one_average(one(tiny), 0, "wilcoxon").p_value == close(2 / 2**7)
    whole = one([LARGE, LARGE + 1, LARGE + 3])
    assert one_average(whole, 0.5, "wilcoxon").p_value == close(0.25)


def test_differences_beyond_any_number_are_refused() -> None:
    """A difference that does not fit in a number is not guessed."""
    with pytest.raises(OperationFailedError, match="too far apart"):
        _ = one_average(one([1.7e308, 1.6e308]), -1.7e307, "wilcoxon")


def test_too_few_rows_to_judge_shape() -> None:
    """Three rows cannot look lopsided, so the check does not pass."""
    checks = two_groups(*two([1, 2, 90], [4, 5, 6]), "welch").checks
    assert checks[0].passed is None
    assert "too few" in checks[0].detail


def test_a_constant_column_is_refused_by_every_test() -> None:
    """A column that never varies cannot be tested."""
    with pytest.raises(OperationFailedError, match="is the same"):
        _ = one_average(one([5] * 8), 1, "wilcoxon")
