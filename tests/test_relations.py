"""Tests on categories and pairs of numbers agree with their definitions."""

import math

import numpy as np
import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import stats

from dataworkbench.contracts import OperationFailedError
from dataworkbench.inference.relations import two_categories, two_numbers
from dataworkbench.inference.results import Finding
from dataworkbench.inference.samples import Sample, apart

type Table = list[list[int]]
CELL = st.integers(1, 40)
TABLES = st.lists(st.tuples(CELL, CELL, CELL), min_size=2, max_size=5)


def related(table: Table, test: str = "chi_square") -> Finding:
    """Test a table of counts."""
    counts = np.array(table, dtype=np.float64)
    rows, columns = [list(map(str, range(size))) for size in counts.shape]
    if test == "fisher":
        return two_categories(counts, rows, columns, "fisher")
    return two_categories(counts, rows, columns, "chi_square")


def column(name: str, values: list[int] | list[float]) -> Sample:
    """Put one column on its own scale."""
    return apart(name, [(name, pl.Series(values))])[0]


def numbers_of(found: Finding) -> list[object]:
    """Return the estimate and the ends of its interval."""
    assert found.estimate is not None
    return [found.estimate.value, found.estimate.low, found.estimate.high]


def fisher_by_counting(table: Table) -> float:
    """Add up the chances of every table at most as likely as this one."""
    (a, b), (c, d) = table
    first, left, total = a + b, a + c, a + b + c + d
    chances = {
        cell: math.comb(first, cell) * math.comb(total - first, left - cell)
        for cell in range(max(0, left - (c + d)), min(first, left) + 1)
    }
    rare = sum(chance for chance in chances.values() if chance <= chances[a])
    return rare / math.comb(total, left)


@settings(max_examples=60, deadline=None)
@given(TABLES)
def test_chi_square_matches_its_formula(table: list[tuple[int, int, int]]) -> None:
    """Observed counts are compared with those of unrelated columns."""
    found = related([list(row) for row in table])
    total = sum(map(sum, table))
    down = [sum(row[index] for row in table) for index in range(3)]
    wanted = sum(
        (cell - sum(row) * down[index] / total) ** 2 / (sum(row) * down[index] / total)
        for row in table
        for index, cell in enumerate(row)
    )
    least = min(len(table), 3) - 1
    assert found.statistic == pytest.approx(wanted, abs=1e-9)
    assert found.df == [(len(table) - 1) * 2]
    assert found.p_value == pytest.approx(float(stats.chi2.sf(wanted, found.df[0])))
    assert found.effect.value == pytest.approx(math.sqrt(wanted / total / least))


def test_a_perfect_match_is_the_largest_effect() -> None:
    """Cramér's V is 1 when one column decides the other."""
    found = related([[10, 0], [0, 30]])
    assert found.effect.value == pytest.approx(1)
    assert [group.rows for group in found.groups] == [10, 30]


@settings(max_examples=60, deadline=None)
@given(st.tuples(CELL, CELL, CELL, CELL))
def test_fisher_matches_counting_tables(cells: tuple[int, int, int, int]) -> None:
    """The exact p-value adds up every table at most as likely."""
    table = [list(cells[:2]), list(cells[2:])]
    assert related(table, "fisher").p_value == pytest.approx(fisher_by_counting(table))


def test_odds_ratios_name_their_interval() -> None:
    """Small tables get the exact interval, large ones the usual approximation."""
    small = related([[8, 2], [1, 5]], "fisher")
    assert small.estimate is not None
    assert (small.estimate.kind, small.estimate.method) == ("odds_ratio", "exact")
    assert numbers_of(small)[1:] == pytest.approx([1.00885, 1059.64], rel=1e-4)
    large = related([[4000, 2001], [2000, 2000]], "fisher")
    assert large.estimate is not None
    assert large.estimate.method == "Woolf"
    ratio = 4000 / 2001
    margin = 1.959964 * math.sqrt(1 / 4000 + 1 / 2001 + 1 / 1000)
    wanted = [ratio, ratio * math.exp(-margin), ratio * math.exp(margin)]
    assert numbers_of(large) == pytest.approx(wanted, rel=1e-6)


def test_an_empty_cell_gives_a_readable_ratio() -> None:
    """Infinity is sent as text, and every interval stays usable."""
    small = related([[8, 0], [1, 5]], "fisher").estimate
    large = related([[8000, 0], [1000, 5000]], "fisher").estimate
    assert small is not None
    assert large is not None
    assert (small.value, small.high, large.value) == ("inf", "inf", "inf")
    assert isinstance(large.low, float)
    assert isinstance(large.high, float)
    assert large.method == "Woolf, with 0.5 added to each count"


def test_unsuitable_tables_are_refused() -> None:
    """A relationship needs two categories on both sides."""
    with pytest.raises(OperationFailedError, match="at least two"):
        _ = related([[3, 4]])
    with pytest.raises(OperationFailedError, match="exactly two"):
        _ = related([[3, 4, 1], [1, 2, 3]], "fisher")


def test_low_expected_counts_warn() -> None:
    """Chi-square is a poor approximation for rare combinations."""
    rare, common = related([[1, 9], [2, 3]]), related([[20, 30], [30, 20]])
    assert [(item.kind, item.passed) for item in rare.checks] == [
        ("expected_counts", False),
        ("independence", None),
    ]
    assert common.checks[0].passed
    exact = related([[1, 9], [2, 3]], "fisher").checks
    assert [item.kind for item in exact] == ["independence"]


def test_correlations_match_scipy() -> None:
    """Both correlations agree with another implementation."""
    x, y = [1, 2, 3, 4, 5, 6, 7, 8, 9, 9], [2, 1, 4, 3, 7, 8, 6, 9, 12, 40]
    straight = two_numbers(column("x", x), column("y", y), "pearson")
    wanted = stats.pearsonr(x, y)
    limits = wanted.confidence_interval()
    assert straight.p_value == pytest.approx(float(wanted.pvalue))
    values = [float(wanted.statistic), limits.low, limits.high]
    assert numbers_of(straight) == pytest.approx(values)
    ranked = two_numbers(column("x", x), column("y", y), "spearman")
    order = stats.spearmanr(x, y)
    assert ranked.statistic == pytest.approx(float(order.statistic))
    assert ranked.p_value == pytest.approx(float(order.pvalue))
    assert numbers_of(ranked)[1:] == [None, None]


def test_correlations_need_enough_varied_rows() -> None:
    """Too few rows, or a constant column, show nothing."""
    x, y = list(range(10)), [value**2 for value in range(10)]
    first, second = column("x", x), column("y", y)
    assert two_numbers(first, second, "spearman").p_value == 0
    assert two_numbers(column("x", x[:4]), column("y", y[:4]), "pearson").p_value < 0.05
    with pytest.raises(OperationFailedError, match="at least 10"):
        _ = two_numbers(column("x", x[:9]), column("y", y[:9]), "spearman")
    with pytest.raises(OperationFailedError, match="at least 4"):
        _ = two_numbers(column("x", x[:3]), column("y", y[:3]), "pearson")
    with pytest.raises(OperationFailedError, match="Every value of y"):
        _ = two_numbers(column("x", x), column("y", [3] * 10), "pearson")


@pytest.mark.filterwarnings("error")
def test_a_perfect_line_has_a_closed_interval() -> None:
    """A correlation of exactly 1 causes no error."""
    line = two_numbers(column("x", [1, 2, 3, 4]), column("y", [2, 4, 6, 8]), "pearson")
    assert numbers_of(line) == [1, 1, 1]
    assert line.p_value == 0


def test_ranks_of_wide_integers() -> None:
    """One distant value does not hide the order of the others."""
    x = [0, *(2**62 + step for step in range(11))]
    y = [0, *(step % 5 for step in range(11))]
    found = two_numbers(column("x", x), column("y", y), "spearman")
    wanted = stats.spearmanr(range(12), y)
    assert found.p_value == pytest.approx(float(wanted.pvalue))
