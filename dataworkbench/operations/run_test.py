"""Answer a question about the rows that match the filters with a test."""

from functools import partial
from importlib import import_module
from typing import TYPE_CHECKING

import polars as pl
from pydantic import Field

from dataworkbench.contracts import Contract, EffectType
from dataworkbench.inference.questions import (
    Answer,
    Question,
    TwoGroups,
    columns_of,
)
from dataworkbench.inference.results import Finding, refuse
from dataworkbench.jobs import Report
from dataworkbench.operations.correlate import number_cells
from dataworkbench.operations.summarise import Scope, scope_of
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.view import (
    TEXT_TYPES,
    ComparisonFilter,
    Filter,
    checked_condition,
)

if TYPE_CHECKING:
    from collections.abc import Callable

ANSWERS = "dataworkbench.inference.answer"


class RunTestParameters(Contract):
    """A question, over the rows that match the filters."""

    question: Question
    filters: list[Filter] = Field(default_factory=list[Filter])


class RunTestData(Contract):
    """The answer, with the question it belongs to."""

    question: Question
    matching_rows: int
    used_rows: int
    finding: Finding


def forms_groups(dtype: pl.DataType) -> bool:
    """Tell whether the values of a column can name groups."""
    return isinstance(dtype, (*TEXT_TYPES, pl.Boolean)) or dtype.is_integer()


def check_question(question: Question, schema: pl.Schema) -> None:
    """Refuse a question that its columns cannot answer."""
    columns = columns_of(question)
    if len(set(columns.names)) < len(columns.names):
        message = "Choose two different columns."
        raise refuse(message)
    for name in columns.numbers:
        if not schema[name].is_numeric():
            message = f"Column {name} ({schema[name]}) does not hold numbers."
            raise refuse(message)
    for name in columns.categories:
        if not forms_groups(schema[name]):
            message = (
                f"Column {name} ({schema[name]}) cannot form groups."
                " Choose text, true/false or whole numbers."
            )
            raise refuse(message)
    if isinstance(question, TwoGroups):
        check_labels(question, schema[question.group])


def check_labels(question: TwoGroups, dtype: pl.DataType) -> None:
    """Refuse a group that the column could never hold."""
    for label in (question.first, question.second):
        rule = ComparisonFilter(operator="eq", column=question.group, value=label)
        _ = checked_condition(rule, dtype)


def answer_rows(
    scope: Scope, question: Question, report: Report
) -> tuple[RunTestData, list[str]]:
    """Read the columns and run the test. Runs in a worker."""
    report("Reading columns", None)
    rows = scope.rows()
    schema = rows.collect_schema()
    chosen = [
        number_cells(name, schema[name]).alias(str(index))
        for index, name in enumerate(columns_of(question).names)
    ]
    table = rows.select(chosen).collect()
    report("Calculating", None)
    answer: Callable[[pl.DataFrame, Question], Answer] = import_module(ANSWERS).answer
    found = answer(table, question)
    data = RunTestData(
        question=question,
        matching_rows=table.height,
        used_rows=found.used_rows,
        finding=found.finding,
    )
    return data, found.notes


def run_test(context: ExecutionContext, parameters: RunTestParameters) -> Outcome:
    """Answer the question in a worker."""
    version = context.require_target()
    question = parameters.question
    _ = version.select(columns_of(question).names)
    scope = scope_of(context, parameters.filters)
    check_question(question, scope.rows().collect_schema())
    work = partial(answer_rows, scope, question)
    data, notes = context.jobs.run(context.request, "Run a test", work)
    return Outcome(data.model_dump(mode="json"), version.dataset_id, warnings=notes)


RUN_TEST = OperationDefinition(
    "dataset.run_test", 1, EffectType.READ, RunTestParameters, run_test
)
