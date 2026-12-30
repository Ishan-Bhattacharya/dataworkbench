"""The preview, commit and discard steps shared by every modification."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from uuid import uuid4

import polars as pl
from polars.exceptions import PolarsError
from pydantic import JsonValue

from dataworkbench.contracts import (
    ColumnInfo,
    Contract,
    EffectType,
    ErrorCode,
    ExecutionMode,
    OperationFailedError,
)
from dataworkbench.jobs import Report
from dataworkbench.json_values import to_json
from dataworkbench.metadata import Content
from dataworkbench.previews import Preview
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import rows_by_id

SAMPLE_ROWS = 10


@dataclass(frozen=True)
class Change:
    """The new content of a dataset and which rows it touches."""

    frame: pl.LazyFrame
    affected: pl.Series
    shown: Sequence[str]
    warnings: Sequence[str] = ()


class SampleRow(Contract):
    """One affected row. `after` is missing when the row is removed."""

    row_id: int
    before: list[JsonValue]
    after: list[JsonValue] | None


class ChangeData(Contract):
    """What a change does, for the user to approve."""

    rows_before: int
    rows_after: int
    affected_rows: int
    columns: list[ColumnInfo]
    sample_columns: list[str]
    sample: list[SampleRow]


class CommitData(Contract):
    """Shape of a newly committed version."""

    row_count: int
    columns: list[ColumnInfo]


@dataclass(frozen=True)
class Files:
    """Where a change reads from and writes to."""

    source: Path
    output: Path


@dataclass(frozen=True)
class Computed:
    """What a worker found out about a change."""

    data: ChangeData
    content: Content
    warnings: list[str]


type Transform[P] = Callable[[pl.LazyFrame, P], Change]


def sample_cells(
    frame: pl.LazyFrame, row_ids: pl.Series, names: Sequence[str]
) -> dict[int, list[JsonValue]]:
    """Load the shown cells of the rows that exist in a frame."""
    present = frame.filter(pl.col(ROW_ID).is_in(row_ids.implode()))
    found = present.select(ROW_ID).collect().get_column(ROW_ID)
    cells = rows_by_id(frame, found, list(names))
    return {row[0]: list(map(to_json, row[1:])) for row in cells.iter_rows()}


def sample(
    before: pl.LazyFrame, after: pl.LazyFrame, change: Change
) -> list[SampleRow]:
    """Show the first affected rows before and after the change."""
    row_ids = change.affected.head(SAMPLE_ROWS)
    old = sample_cells(before, row_ids, change.shown)
    new = sample_cells(after, row_ids, change.shown)
    return [
        SampleRow(row_id=key, before=old[key], after=new.get(key)) for key in row_ids
    ]


def content_of(frame: pl.LazyFrame) -> Content:
    """Describe a stored dataset without its row identifiers."""
    row_count = frame.select(pl.len()).collect().item()
    columns = [
        ColumnInfo(name=name, dtype=str(dtype))
        for name, dtype in frame.collect_schema().items()
        if name != ROW_ID
    ]
    return Content(row_count, columns)


def compute[P: Contract](
    transform: Transform[P], files: Files, parameters: P, report: Report
) -> Computed:
    """Apply a change. Runs in a worker and only writes the staged output."""
    report("Calculating", None)
    before = pl.scan_parquet(files.source)
    try:
        change = transform(before, parameters)
        change.frame.sink_parquet(files.output)
    except PolarsError as error:
        raise OperationFailedError(
            ErrorCode.CHANGE_FAILED, f"The change could not be applied: {error}"
        ) from error
    report("Preparing the preview", None)
    after = pl.scan_parquet(files.output)
    content = content_of(after)
    data = ChangeData(
        rows_before=before.select(pl.len()).collect().item(),
        rows_after=content.row_count,
        affected_rows=len(change.affected),
        columns=list(content.columns),
        sample_columns=list(change.shown),
        sample=sample(before, after, change),
    )
    return Computed(data, content, list(change.warnings))


def preview[P: Contract](
    transform: Transform[P], context: ExecutionContext, parameters: P
) -> Outcome:
    """Compute a change in full without touching the dataset."""
    version = context.require_target()
    context.metadata.require_current(version.dataset_id, version.number)
    preview_id = str(uuid4())
    files = Files(
        context.storage.version_path(version.dataset_id, version.number),
        context.storage.preview_path(preview_id),
    )
    name = context.request.operation_id.rpartition(".")[2].replace("_", " ")
    work = partial(compute, transform, files, parameters)
    try:
        computed = context.jobs.run(context.request, f"Preview: {name}", work)
    except OperationFailedError:
        files.output.unlink(missing_ok=True)
        raise
    context.previews.add(Preview(preview_id, context.request, computed.content))
    return Outcome(
        computed.data.model_dump(mode="json"),
        version.dataset_id,
        preview_id=preview_id,
        warnings=computed.warnings,
    )


def commit(context: ExecutionContext) -> Outcome:
    """Publish the previewed output as the next version."""
    approved = context.previews.take(context.request)
    dataset_id = context.require_target().dataset_id
    place = partial(context.storage.publish_version, approved.preview_id, dataset_id)
    try:
        number = context.metadata.add_version(approved.request, approved.content, place)
    finally:
        context.previews.delete_file(approved)
    data = CommitData(
        row_count=approved.content.row_count, columns=list(approved.content.columns)
    )
    return Outcome(data.model_dump(mode="json"), dataset_id, number)


def discard(context: ExecutionContext) -> Outcome:
    """Forget a preview that was not approved."""
    context.previews.delete_file(context.previews.take(context.request))
    return Outcome({}, context.require_target().dataset_id)


def modification[P: Contract](
    operation_id: str, parameters: type[P], transform: Transform[P]
) -> OperationDefinition[P]:
    """Define an operation that changes a dataset after approval."""

    def handle(context: ExecutionContext, parsed: P) -> Outcome:
        if context.request.execution_mode is ExecutionMode.COMMIT:
            return commit(context)
        if context.request.execution_mode is ExecutionMode.DISCARD:
            return discard(context)
        return preview(transform, context, parsed)

    return OperationDefinition(operation_id, 1, EffectType.MODIFY, parameters, handle)
