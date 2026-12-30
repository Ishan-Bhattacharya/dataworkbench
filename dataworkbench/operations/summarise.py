"""Summarise the rows that match the filters, and every column of them."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Literal

import polars as pl
import polars.selectors as cs
from pydantic import Field

from dataworkbench.contracts import ColumnInfo, Contract, EffectType
from dataworkbench.jobs import Report
from dataworkbench.operations.profile_column import filled
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.view import Filter, cells, matching

type Flag = Literal["blank", "constant", "unique"]


class SummaryParameters(Contract):
    """Which rows to summarise."""

    filters: list[Filter] = Field(default_factory=list[Filter])


class ColumnSummary(Contract):
    """One column. `distinct` leaves out blank and NaN cells and nested types."""

    column: ColumnInfo
    null_count: int
    distinct: int | None
    flag: Flag | None


class SummaryData(Contract):
    """The whole dataset. `duplicate_rows` counts only the extra copies."""

    matching_rows: int
    duplicate_rows: int
    blank_cells: int
    columns: list[ColumnSummary]


@dataclass(frozen=True)
class Scope:
    """The columns and rows of one stored version to work on."""

    path: Path
    columns: Sequence[ColumnInfo]
    filters: Sequence[Filter]

    def rows(self) -> pl.LazyFrame:
        """Read the matching rows."""
        return matching(pl.scan_parquet(self.path), self.filters)

    def names(self) -> list[str]:
        """Return the names of the columns."""
        return [column.name for column in self.columns]


def scope_of(context: ExecutionContext, filters: Sequence[Filter]) -> Scope:
    """Choose the matching rows of the target, checking the filters first."""
    version = context.require_target()
    _ = version.select([rule.column for rule in filters])
    path = context.storage.version_path(version.dataset_id, version.number)
    scope = Scope(path, version.columns, filters)
    _ = scope.rows()
    return scope


def flag_of(row_count: int, null_count: int, distinct: int | None) -> Flag | None:
    """Point out a column that says little or identifies every row."""
    if row_count and null_count == row_count:
        return "blank"
    if row_count > 1 and distinct == 1:
        return "constant"
    if row_count > 1 and distinct == row_count:
        return "unique"
    return None


def summarise_column(rows: pl.LazyFrame, column: ColumnInfo) -> ColumnSummary:
    """Count the blank and distinct cells of one column."""
    dtype = rows.collect_schema()[column.name]
    values = rows.select(cells(column.name, dtype)).collect().to_series()
    distinct = None
    if not dtype.is_nested():
        distinct = filled(values).n_unique()
    null_count = values.null_count()
    flag = flag_of(len(values), null_count, distinct)
    return ColumnSummary(
        column=column, null_count=null_count, distinct=distinct, flag=flag
    )


def summarise_rows(scope: Scope, report: Report) -> SummaryData:
    """Describe the rows, one column at a time. Runs in a worker."""
    report("Looking for duplicate rows", None)
    rows = scope.rows()
    first = pl.struct(cs.by_name(*scope.names())).is_first_distinct()
    counts = rows.select(rows=pl.len(), distinct=first.sum()).collect()
    row_count, distinct_rows = counts.row(0)
    columns: list[ColumnSummary] = []
    for index, column in enumerate(scope.columns):
        report("Reading columns", index / len(scope.columns))
        columns.append(summarise_column(rows, column))
    return SummaryData(
        matching_rows=row_count,
        duplicate_rows=row_count - distinct_rows,
        blank_cells=sum(column.null_count for column in columns),
        columns=columns,
    )


def summarise(context: ExecutionContext, parameters: SummaryParameters) -> Outcome:
    """Summarise the matching rows in a worker."""
    work = partial(summarise_rows, scope_of(context, parameters.filters))
    data = context.jobs.run(context.request, "Summarise the dataset", work)
    return Outcome(data.model_dump(mode="json"), context.require_target().dataset_id)


SUMMARISE = OperationDefinition(
    "dataset.summarise", 1, EffectType.READ, SummaryParameters, summarise
)
