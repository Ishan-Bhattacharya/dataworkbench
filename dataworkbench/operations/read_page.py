"""Read one page of rows from a stored version."""

from typing import Annotated

import polars as pl
import polars.selectors as cs
from pydantic import AfterValidator, Field, JsonValue

from dataworkbench.contracts import (
    ColumnInfo,
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.json_values import to_json
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import Filter, SortKey, visible_row_ids

MAX_PAGE_ROWS = 1000


def distinct(names: list[str]) -> list[str]:
    """Reject a selection that names a column twice."""
    if len(set(names)) < len(names):
        message = "Columns must be distinct"
        raise ValueError(message)
    return names


class ReadPageParameters(Contract):
    """Which rows and columns to read. Every filter must match."""

    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=MAX_PAGE_ROWS)
    columns: Annotated[list[str], AfterValidator(distinct)] | None = None
    filters: list[Filter] = Field(default_factory=list[Filter])
    sort: list[SortKey] = Field(default_factory=list[SortKey])


class PageData(Contract):
    """One page of rows, with cells in column order."""

    total_rows: int
    matching_rows: int
    columns: list[ColumnInfo]
    row_ids: list[int]
    rows: list[list[JsonValue]]


def select_columns(
    available: dict[str, ColumnInfo], names: list[str] | None
) -> list[ColumnInfo]:
    """Return the requested columns in the requested order."""
    if names is None:
        return list(available.values())
    missing = [name for name in names if name not in available]
    if missing:
        raise OperationFailedError(
            ErrorCode.COLUMN_NOT_FOUND, f"No column named {', '.join(missing)}."
        )
    return [available[name] for name in names]


def fetch(frame: pl.LazyFrame, row_ids: pl.Series, names: list[str]) -> pl.DataFrame:
    """Load only the given rows, in the given order."""
    wanted = pl.col(ROW_ID).is_in(row_ids.implode())
    found = frame.filter(wanted).select(cs.by_name(ROW_ID, *names)).collect()
    return row_ids.to_frame().join(found, on=ROW_ID, how="left", maintain_order="left")


def read_page(context: ExecutionContext, parameters: ReadPageParameters) -> Outcome:
    """Order the matching row identifiers, then load one page of cells."""
    version = context.require_target()
    available = {column.name: column for column in version.columns}
    columns = select_columns(available, parameters.columns)
    used = [item.column for item in (*parameters.filters, *parameters.sort)]
    _ = select_columns(available, used)
    names = [column.name for column in columns]
    path = context.storage.version_path(version.dataset_id, version.number)
    source = pl.scan_parquet(path)
    row_ids = visible_row_ids(source, parameters.filters, parameters.sort)
    page_ids = row_ids.slice(parameters.offset, parameters.limit)
    cells = fetch(source, page_ids, names)
    positions = [cells.get_column_index(name) for name in names]
    page = PageData(
        total_rows=version.row_count,
        matching_rows=len(row_ids),
        columns=columns,
        row_ids=page_ids.to_list(),
        rows=[[to_json(row[at]) for at in positions] for row in cells.iter_rows()],
    )
    return Outcome(page.model_dump(mode="json"), version.dataset_id)


READ_PAGE = OperationDefinition(
    operation_id="dataset.read_page",
    version=1,
    effect=EffectType.READ,
    parameters=ReadPageParameters,
    handler=read_page,
)
