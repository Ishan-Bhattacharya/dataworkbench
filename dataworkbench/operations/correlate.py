"""Measure how strongly number columns move together."""

from collections.abc import Sequence
from dataclasses import replace
from functools import partial
from itertools import combinations
from typing import Literal

import polars as pl
from pydantic import Field

from dataworkbench.contracts import Contract, EffectType
from dataworkbench.jobs import Report
from dataworkbench.operations.profile_column import scaled
from dataworkbench.operations.summarise import Scope, scope_of
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.view import Filter, cells

MAX_COLUMNS = 30
MIN_ROWS = 2
LEFT, RIGHT = "left", "right"

type Method = Literal["pearson", "spearman"]
type Reason = Literal["too_few", "constant", "infinite"]


class CorrelationParameters(Contract):
    """Pearson measures a straight line, Spearman any steady rise or fall."""

    method: Method = "pearson"
    filters: list[Filter] = Field(default_factory=list[Filter])


class Pair(Contract):
    """Two columns, over the rows filled in both. `reason` explains no value."""

    x: str
    y: str
    rows: int
    value: float | None = None
    reason: Reason | None = None


class CorrelationData(Contract):
    """Every pair of the compared columns, once."""

    method: Method
    matching_rows: int
    columns: list[str]
    pairs: list[Pair]


def prepared(filled: pl.DataFrame, method: str) -> pl.DataFrame:
    """Turn values to ranks for Spearman, or scale them so none overflows."""
    if method == "spearman":
        return filled.select(pl.all().rank())
    return filled.select([
        scaled(pl.col(name), dtype) for name, dtype in filled.schema.items()
    ])


def measure(paired: pl.DataFrame) -> tuple[float | None, Reason | None]:
    """Correlate two prepared columns, or say why that is impossible."""
    if paired.height < MIN_ROWS:
        return None, "too_few"
    left, right = pl.col(LEFT), pl.col(RIGHT)
    found = paired.select(
        finite=(left.is_finite() & right.is_finite()).all(),
        constant=(left.min() == left.max()) | (right.min() == right.max()),
        value=pl.corr(LEFT, RIGHT),
    )
    is_finite, is_constant, value = found.row(0)
    if not is_finite:
        return None, "infinite"
    if is_constant:
        return None, "constant"
    return max(-1.0, min(1.0, value)), None


def pair_up(
    numbers: pl.DataFrame, complete: pl.DataFrame, names: list[str], method: str
) -> pl.DataFrame:
    """Return two prepared columns over the rows filled in both.

    Columns without blanks are prepared once, as every pair uses all their rows.
    """
    if set(names) <= set(complete.columns):
        return complete.select(names)
    return prepared(numbers.select(names).drop_nulls(), method)


def correlate(
    numbers: pl.DataFrame, names: Sequence[str], method: str, report: Report
) -> list[Pair]:
    """Compare every pair of columns. Blank cells must be null."""
    numbers = pl.DataFrame([
        column.alias(str(index)) for index, column in enumerate(numbers)
    ])
    report("Preparing columns", None)
    filled = [column for column in numbers if column.null_count() == 0]
    complete = prepared(pl.DataFrame(filled), method)
    wanted = list(combinations(range(len(names)), 2))
    pairs: list[Pair] = []
    for index, (x, y) in enumerate(wanted):
        report("Comparing columns", index / len(wanted))
        paired = pair_up(numbers, complete, [str(x), str(y)], method)
        value, reason = measure(paired.rename({str(x): LEFT, str(y): RIGHT}))
        pairs.append(
            Pair(x=names[x], y=names[y], rows=paired.height, value=value, reason=reason)
        )
    return pairs


def number_cells(name: str, dtype: pl.DataType) -> pl.Expr:
    """Read a number column, treating NaN as blank."""
    if dtype.is_float():
        return cells(name, dtype).fill_nan(None)
    return cells(name, dtype)


def correlate_rows(scope: Scope, method: Method, report: Report) -> CorrelationData:
    """Read the chosen columns and compare them. Runs in a worker."""
    report("Reading columns", None)
    rows, names = scope.rows(), scope.names()
    schema = rows.collect_schema()
    chosen = [number_cells(name, schema[name]) for name in names]
    numbers = rows.select(chosen).collect()
    return CorrelationData(
        method=method,
        matching_rows=rows.select(pl.len()).collect().item(),
        columns=names,
        pairs=correlate(numbers, names, method, report),
    )


def correlate_columns(
    context: ExecutionContext, parameters: CorrelationParameters
) -> Outcome:
    """Compare the first number columns in a worker."""
    scope = scope_of(context, parameters.filters)
    schema = scope.rows().collect_schema()
    columns = [item for item in scope.columns if schema[item.name].is_numeric()]
    warnings: list[str] = []
    if len(columns) > MAX_COLUMNS:
        warnings.append(
            f"Compared the first {MAX_COLUMNS} of {len(columns)} number columns."
        )
    limited = replace(scope, columns=columns[:MAX_COLUMNS])
    work = partial(correlate_rows, limited, parameters.method)
    data = context.jobs.run(context.request, "Correlate columns", work)
    return Outcome(
        data.model_dump(mode="json"),
        context.require_target().dataset_id,
        warnings=warnings,
    )


CORRELATE = OperationDefinition(
    "dataset.correlate", 1, EffectType.READ, CorrelationParameters, correlate_columns
)
