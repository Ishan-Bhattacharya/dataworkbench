"""Write the rows of a dataset, or the picture of a chart, to a file."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Base64Bytes, Field

from dataworkbench.contracts import (
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.files import Destination, unwritable, written
from dataworkbench.jobs import Report
from dataworkbench.operations.import_dataset import SEPARATORS
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID
from dataworkbench.view import Filter, SortKey, in_display_order, matching

PARQUET = ".parquet"
IMAGE_STARTS = {".png": b"\x89PNG\r\n\x1a\n", ".svg": b"<svg"}


class ExportParameters(Destination):
    """Which rows to write, in which order. The extension chooses the format."""

    filters: list[Filter] = Field(default_factory=list[Filter])
    sort: list[SortKey] = Field(default_factory=list[SortKey])


class ExportData(Contract):
    """What was written."""

    row_count: int


class ImageParameters(Destination):
    """A picture that the interface has drawn."""

    image: Base64Bytes


@dataclass(frozen=True)
class Selection:
    """Rows of one stored version."""

    path: Path
    filters: Sequence[Filter]
    sort: Sequence[SortKey]


def refuse(message: str) -> OperationFailedError:
    """Explain why nothing was exported."""
    return OperationFailedError(ErrorCode.EXPORT_REFUSED, message)


def fits_text(dtype: pl.DataType) -> bool:
    """Tell whether CSV and TSV can hold a type."""
    return not dtype.is_nested() and dtype.base_type() not in {pl.Duration, pl.Binary}


def check_format(suffix: str, schema: pl.Schema) -> None:
    """Refuse a format that is unknown or would lose a column."""
    if suffix == PARQUET:
        return
    if suffix not in SEPARATORS:
        message = "Data can be exported as CSV, TSV or Parquet."
        raise refuse(message)
    unfit = [name for name, dtype in schema.items() if not fits_text(dtype)]
    if unfit:
        message = (
            f"{', '.join(unfit)} cannot be written as text. Export as Parquet instead."
        )
        raise refuse(message)


def chosen_rows(
    context: ExecutionContext, filters: Sequence[Filter], sort: Sequence[SortKey]
) -> Selection:
    """Check that filters and sorting fit the dataset, and select its rows."""
    version = context.require_target()
    _ = version.select([item.column for item in (*filters, *sort)])
    path = context.storage.version_path(version.dataset_id, version.number)
    _ = in_display_order(pl.scan_parquet(path), filters, sort)
    return Selection(path, filters, sort)


def write_rows(selection: Selection, suffix: str, target: Path, report: Report) -> int:
    """Write the rows and count them. Runs in a worker."""
    report("Writing the file", None)
    source = pl.scan_parquet(selection.path)
    rows = in_display_order(source, selection.filters, selection.sort).drop(ROW_ID)
    try:
        if suffix == PARQUET:
            rows.sink_parquet(target)
        else:
            rows.sink_csv(target, separator=SEPARATORS[suffix])
    except (PolarsError, OSError) as error:
        raise unwritable(target.parent, error) from error
    count = matching(source, selection.filters).select(pl.len())
    row_count: int = count.collect(engine="streaming").item()
    return row_count


def export_rows(context: ExecutionContext, parameters: ExportParameters) -> Outcome:
    """Write the chosen rows in a worker, then put the file in place."""
    selection = chosen_rows(context, parameters.filters, parameters.sort)
    suffix = parameters.path.suffix.lower()
    check_format(suffix, pl.scan_parquet(selection.path).collect_schema())
    with written(context.storage, parameters) as part:
        work = partial(write_rows, selection, suffix, part)
        title = f"Export {parameters.path.name}"
        count = context.jobs.run(context.request, title, work)
    data = ExportData(row_count=count)
    return Outcome(data.model_dump(mode="json"), context.require_target().dataset_id)


def export_image(context: ExecutionContext, parameters: ImageParameters) -> Outcome:
    """Write a picture, checking that it is what its name says."""
    start = IMAGE_STARTS.get(parameters.path.suffix.lower())
    if start is None or not parameters.image.startswith(start):
        message = "A chart can be exported as PNG or SVG."
        raise refuse(message)
    with written(context.storage, parameters) as part:
        _ = part.write_bytes(parameters.image)
    return Outcome({}, context.require_target().dataset_id)


EXPORT_ROWS = OperationDefinition(
    "dataset.export", 1, EffectType.WRITE, ExportParameters, export_rows
)
EXPORT_IMAGE = OperationDefinition(
    "chart.export_image", 1, EffectType.WRITE, ImageParameters, export_image
)
