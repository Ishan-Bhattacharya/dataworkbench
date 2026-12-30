"""Tests run through the engine use the right rows and explain refusals."""

import math
import multiprocessing
from collections.abc import Callable

import polars as pl
import pytest
from pydantic import JsonValue
from scipy import stats

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.run_test import RunTestData
from tests.engine import Engine, has_loaded_scipy

LARGE = 2**60
type Load = Callable[[pl.DataFrame], str]

ORDERS = pl.DataFrame({
    "price": [10.0, 12.0, 11.0, None, 20.0, 22.0, math.nan, 25.0, 31.0, 30.0, 35.0],
    "later": [11, 14, 12, 9, 20, 25, 7, 26, 35, 31, 35],
    "region": ["E", "E", "E", "E", "W", "W", "W", "W", "N", "N", "N"],
    "paid": [True, False, True, True, False, True, False, False, True, True, None],
    "store": [LARGE] * 6 + [LARGE + 1] * 5,
    "*": list(range(11)),
}).with_columns(kind=pl.col("region").cast(pl.Categorical))


def submit(
    engine: Engine, dataset: str, question: JsonValue, filters: JsonValue = None
) -> OperationResult:
    """Ask a question."""
    parameters: dict[str, JsonValue] = {"question": question, "filters": filters or []}
    return engine.interconnect.submit(
        engine.request("dataset.run_test", parameters, dataset, 1)
    )


def answered(result: OperationResult) -> RunTestData:
    """Read the answer to a question that must succeed."""
    assert result.error is None
    return RunTestData.model_validate(result.data)


def two_groups(group: str, first: JsonValue, second: JsonValue) -> JsonValue:
    """Compare the later price of two groups."""
    return {
        "kind": "two_groups",
        "column": "later",
        "group": group,
        "first": first,
        "second": second,
    }


QUESTIONS: list[tuple[JsonValue, int, str]] = [
    ({"kind": "one_average", "column": "price", "value": 15}, 9, "t"),
    (
        {"kind": "one_average", "column": "*", "value": 1.5, "test": "wilcoxon"},
        11,
        "W",
    ),
    (two_groups("region", "E", "W"), 8, "t"),
    (two_groups("kind", "N", "W"), 7, "t"),
    (two_groups("paid", first=True, second=False), 10, "t"),
    ({"kind": "many_groups", "column": "price", "group": "region"}, 9, "F"),
    ({"kind": "paired", "first": "price", "second": "later"}, 9, "t"),
    (
        {"kind": "two_categories", "first": "region", "second": "paid"},
        10,
        "chi-square",
    ),
    ({"kind": "two_numbers", "x": "price", "y": "later"}, 9, "r"),
]


@pytest.mark.parametrize(("question", "used", "name"), QUESTIONS)
def test_every_question_is_answered(
    engine: Engine, load: Load, question: JsonValue, used: int, name: str
) -> None:
    """Each question uses only rows filled in every column it needs."""
    result = submit(engine, load(ORDERS), question)
    found = answered(result)
    assert (found.matching_rows, found.used_rows) == (11, used)
    assert found.finding.statistic_name == name


def test_blank_rows_are_reported(engine: Engine, load: Load) -> None:
    """The note names the columns, and only counts rows of chosen groups."""
    dataset = load(ORDERS)
    numbers: JsonValue = {"kind": "two_numbers", "x": "price", "y": "later"}
    assert submit(engine, dataset, numbers).warnings == [
        "Left out 2 of 11 rows because price or later is blank."
    ]
    assert not submit(engine, dataset, two_groups("region", "E", "W")).warnings


def test_filters_choose_the_rows(engine: Engine, load: Load) -> None:
    """The answer follows the filters, and a removed group is named."""
    dataset = load(ORDERS)
    filters: JsonValue = [{"column": "later", "operator": "ge", "value": 12}]
    found = answered(submit(engine, dataset, two_groups("region", "E", "N"), filters))
    wanted = stats.ttest_ind([14, 12], [35, 31, 35], equal_var=False)
    assert (found.matching_rows, found.used_rows) == (8, 5)
    assert found.finding.p_value == pytest.approx(float(wanted.pvalue))
    gone: JsonValue = [{"column": "region", "operator": "ne", "value": "W"}]
    error = submit(engine, dataset, two_groups("region", "E", "W"), gone).error
    assert error is not None
    assert error.message == "No row with a value in later has W in region."


def test_large_labels_stay_apart(engine: Engine, load: Load) -> None:
    """Whole numbers beyond 2**53 are different groups, sent as text or not."""
    dataset = load(ORDERS)
    for labels in ((LARGE, LARGE + 1), (str(LARGE), str(LARGE + 1))):
        found = answered(submit(engine, dataset, two_groups("store", *labels)))
        assert [group.rows for group in found.finding.groups] == [6, 5]
        assert found.finding.groups[0].name == str(LARGE)


def test_small_groups_are_left_out(engine: Engine, load: Load) -> None:
    """One lonely row does not stop the other groups from being compared."""
    table = pl.DataFrame({"n": [1, 2, 3, 5, 9], "g": ["a", "a", "b", "b", "c"]})
    question: JsonValue = {"kind": "many_groups", "column": "n", "group": "g"}
    result = submit(engine, load(table), question)
    assert result.warnings == ["Left out groups with fewer than 2 rows: c."]
    assert answered(result).used_rows == 4


UNSUITABLE: list[tuple[JsonValue, str]] = [
    ({"kind": "paired", "first": "later", "second": "later"}, "two different col"),
    ({"kind": "many_groups", "column": "*", "group": "*"}, "two different col"),
    (two_groups("region", "E", "E"), "two different groups"),
    ({"kind": "one_average", "column": "region", "value": 1}, "hold numbers"),
    ({"kind": "many_groups", "column": "later", "group": "price"}, "form groups"),
    ({"kind": "many_groups", "column": "later", "group": "many"}, "at most 20"),
    ({"kind": "many_groups", "column": "later", "group": "*"}, "2 or more rows"),
    ({"kind": "two_categories", "first": "region", "second": "many"}, "at most 20"),
]


@pytest.mark.parametrize(("question", "message"), UNSUITABLE)
def test_unsuitable_questions_are_refused(
    engine: Engine, load: Load, question: JsonValue, message: str
) -> None:
    """Each refusal says what to change."""
    many = pl.concat([ORDERS, ORDERS]).with_columns(many=pl.int_range(pl.len()))
    error = submit(engine, load(many.head(21)), question).error
    if message == "2 or more rows":
        error = submit(engine, load(ORDERS), question).error
    assert error is not None
    assert error.code == ErrorCode.TEST_REFUSED
    assert message in error.message


def test_bad_requests_are_refused_first(engine: Engine, load: Load) -> None:
    """Unknown columns and impossible labels never start a job."""
    dataset = load(ORDERS)
    missing: JsonValue = {"kind": "one_average", "column": "gone", "value": 1}
    unknown = submit(engine, dataset, missing).error
    label = submit(engine, dataset, two_groups("store", "north", 1)).error
    assert unknown is not None
    assert label is not None
    assert (unknown.code, label.code) == (
        ErrorCode.COLUMN_NOT_FOUND,
        ErrorCode.INVALID_FILTER,
    )


def test_the_engine_starts_without_scipy() -> None:
    """Loading SciPy would delay the start of the app by seconds."""
    with multiprocessing.get_context("spawn").Pool(1) as pool:
        assert not pool.apply(has_loaded_scipy)
