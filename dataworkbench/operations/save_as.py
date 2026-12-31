"""Save the rows that the grid shows as a dataset of their own."""

from functools import partial
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field, StringConstraints

from dataworkbench.contracts import (
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.files import unwritable
from dataworkbench.jobs import Report
from dataworkbench.metadata import VersionRecord
from dataworkbench.operations.export import Selection, chosen_rows
from dataworkbench.operations.import_dataset import FIRST_VERSION
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID, flush_to_disk
from dataworkbench.view import Filter, SortKey, in_display_order

type DatasetName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class SaveAsParameters(Contract):
    """Which rows to copy, in which order, and what to call them."""

    name: DatasetName
    filters: list[Filter] = Field(default_factory=list[Filter])
    sort: list[SortKey] = Field(default_factory=list[SortKey])


class SaveAsData(Contract):
    """What was copied."""

    row_count: int


def copy_rows(selection: Selection, target: Path, report: Report) -> int:
    """Copy the rows with new row identifiers. Runs in a worker."""
    report("Copying the rows", None)
    source = pl.scan_parquet(selection.path)
    rows = in_display_order(source, selection.filters, selection.sort).drop(ROW_ID)
    try:
        rows.with_row_index(ROW_ID).sink_parquet(target)
        flush_to_disk(target)
    except (PolarsError, OSError) as error:
        raise unwritable(target.parent, error) from error
    row_count: int = pl.scan_parquet(target).select(pl.len()).collect().item()
    if row_count == 0:
        raise OperationFailedError(
            ErrorCode.COPY_REFUSED,
            "No row matches the filters, so there is nothing to copy.",
        )
    return row_count


def save_as(context: ExecutionContext, parameters: SaveAsParameters) -> Outcome:
    """Copy the chosen rows in a worker, then record them as a new dataset."""
    version = context.require_target()
    selection = chosen_rows(context, parameters.filters, parameters.sort)
    context.metadata.require_free_name(parameters.name)
    dataset_id = str(uuid4())
    with context.storage.staged(dataset_id) as folder:
        work = partial(copy_rows, selection, folder / f"{FIRST_VERSION}.parquet")
        title = f"Save {parameters.name}"
        row_count = context.jobs.run(context.request, title, work)
        copy = VersionRecord(dataset_id, FIRST_VERSION, row_count, version.columns)
        with context.storage.published(dataset_id):
            context.metadata.add_copy(context.request, parameters.name, copy)
    data = SaveAsData(row_count=row_count)
    return Outcome(data.model_dump(mode="json"), dataset_id, FIRST_VERSION)


SAVE_AS = OperationDefinition(
    "dataset.save_as", 1, EffectType.WRITE, SaveAsParameters, save_as
)
