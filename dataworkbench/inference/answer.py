"""Pick the rows and the test for a question. Only workers load this module."""

from collections.abc import Sequence

import numpy as np
import polars as pl
from pydantic import JsonValue

from dataworkbench.inference.averages import (
    MIN_ROWS,
    many_groups,
    one_average,
    paired,
    two_groups,
)
from dataworkbench.inference.questions import (
    Answer,
    ManyGroups,
    OneAverage,
    Paired,
    Question,
    TwoCategories,
    TwoGroups,
    TwoNumbers,
    columns_of,
)
from dataworkbench.inference.relations import two_categories, two_numbers
from dataworkbench.inference.results import refuse
from dataworkbench.inference.samples import Array, Named, apart, side_by_side
from dataworkbench.json_values import to_json
from dataworkbench.view import Scalar, literal

MAX_GROUPS = 20
FIRST, SECOND = "0", "1"
FIRST_CELL, SECOND_CELL = pl.col(FIRST), pl.col(SECOND)


def filled(rows: pl.DataFrame, names: Sequence[str]) -> tuple[pl.DataFrame, list[str]]:
    """Drop rows with a blank, and say how many."""
    found = rows.drop_nulls()
    lost = rows.height - found.height
    if lost == 0:
        return found, []
    blank = " or ".join(names)
    return found, [
        f"Left out {lost:,} of {rows.height:,} rows because {blank} is blank."
    ]


def check_count(column: str, values: pl.Series) -> None:
    """Refuse a column with too many different values to compare."""
    count = values.n_unique()
    if count > MAX_GROUPS:
        message = (
            f"{column} has {count:,} different values; a test compares at most"
            f" {MAX_GROUPS}. Filter the rows to keep fewer."
        )
        raise refuse(message)


def member(rows: pl.DataFrame, question: TwoGroups, label: Scalar) -> Named:
    """Take the values of one chosen group."""
    wanted = literal(rows.schema[SECOND], label)
    values = rows.filter(SECOND_CELL.eq(wanted)).get_column(FIRST)
    if values.is_empty():
        message = (
            f"No row with a value in {question.column} has {label} in {question.group}."
        )
        raise refuse(message)
    return to_json(label), values


def answer_two_groups(rows: pl.DataFrame, question: TwoGroups) -> Answer:
    """Compare the two chosen groups."""
    if str(question.first) == str(question.second):
        message = "Choose two different groups."
        raise refuse(message)
    labels = [question.first, question.second]
    wanted = [SECOND_CELL.eq(literal(rows.schema[SECOND], label)) for label in labels]
    chosen, notes = filled(rows.filter(pl.any_horizontal(wanted)), [question.column])
    parts = [member(chosen, question, label) for label in labels]
    first, second = apart(question.column, parts)
    finding = two_groups(first, second, question.test)
    return Answer(used_rows=chosen.height, finding=finding, notes=notes)


def answer_many_groups(
    rows: pl.DataFrame, question: ManyGroups, notes: list[str]
) -> Answer:
    """Compare every group that has enough rows."""
    check_count(question.group, rows.get_column(SECOND))
    grouped = rows.group_by(SECOND_CELL).agg(FIRST_CELL).sort(SECOND_CELL)
    labels = [to_json(label) for label in grouped.get_column(SECOND)]
    parts = list(zip(labels, grouped.get_column(FIRST), strict=True))
    large: list[Named] = [part for part in parts if len(part[1]) >= MIN_ROWS]
    small = [str(label) for label, values in parts if len(values) < MIN_ROWS]
    if small:
        listed = ", ".join(small)
        notes = [*notes, f"Left out groups with fewer than {MIN_ROWS} rows: {listed}."]
    if len(large) < MIN_ROWS:
        message = f"{question.group} needs at least two groups with 2 or more rows."
        raise refuse(message)
    samples = apart(question.column, large)
    return Answer(
        used_rows=sum(sample.rows for sample in samples),
        finding=many_groups(samples, question.test),
        notes=notes,
    )


def count_table(rows: pl.DataFrame) -> tuple[Array, list[JsonValue], list[JsonValue]]:
    """Count every combination of two categories."""
    down = rows.get_column(FIRST).unique().sort().to_list()
    across = rows.get_column(SECOND).unique().sort().to_list()
    counts = np.zeros((len(down), len(across)))
    for first, second, size in rows.group_by(FIRST_CELL, SECOND_CELL).len().iter_rows():
        counts[down.index(first), across.index(second)] = size
    return counts, [to_json(name) for name in down], [to_json(name) for name in across]


def answer(rows: pl.DataFrame, question: Question) -> Answer:
    """Answer a question. Columns are named by position, numbers first."""
    if isinstance(question, TwoGroups):
        return answer_two_groups(rows, question)
    names = columns_of(question).names
    found, notes = filled(rows, names)
    if isinstance(question, ManyGroups):
        return answer_many_groups(found, question, notes)
    columns = list(zip(names, found, strict=True))
    match question:
        case OneAverage():
            finding = one_average(
                side_by_side(columns)[0], question.value, question.test
            )
        case Paired():
            first, second = side_by_side(columns)
            finding = paired(first, second, question.test)
        case TwoNumbers():
            x, y = (apart(name, [(name, values)])[0] for name, values in columns)
            finding = two_numbers(x, y, question.test)
        case TwoCategories():
            for name, values in columns:
                check_count(name, values)
            finding = two_categories(*count_table(found), question.test)
    return Answer(used_rows=found.height, finding=finding, notes=notes)
