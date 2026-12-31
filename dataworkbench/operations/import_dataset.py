"""Import a file, or a sheet of a workbook, as a new dataset."""

import hashlib
import os
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from uuid import uuid4

import polars as pl
from polars.exceptions import PolarsError

from dataworkbench.contracts import (
    ColumnInfo,
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
)
from dataworkbench.delimited import scan_delimited
from dataworkbench.excel import SUFFIXES, list_sheets, read_table
from dataworkbench.jobs import Report
from dataworkbench.metadata import Content, SourceRecord, VersionRecord
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID, flush_to_disk

FIRST_VERSION = 1
UNSUPPORTED = "Only CSV, TSV, Parquet and Excel (.xlsx, .xlsm) can be imported."
PART_BYTES = 4 * 1024 * 1024
SEPARATORS = {".csv": ",", ".tsv": "\t"}
FORMATS = {*SEPARATORS, *SUFFIXES, ".parquet"}


class ImportParameters(Contract):
    """Which local file to import, and which sheet if a workbook has several."""

    path: Path
    sheet: str | None = None


class WorkbookParameters(Contract):
    """Which Excel file to look into."""

    path: Path


class SheetInfo(Contract):
    """A sheet that can be imported."""

    name: str
    hidden: bool


class WorkbookData(Contract):
    """The sheets of a workbook, in its own order."""

    sheets: list[SheetInfo]


class ImportData(Contract):
    """Shape of the imported dataset."""

    row_count: int
    columns: list[ColumnInfo]


@dataclass(frozen=True)
class Prepared:
    """What a worker learned about the staged files."""

    source: SourceRecord
    content: Content
    warnings: list[str]


@dataclass(frozen=True)
class Opened:
    """The rows of a file, what to call them and what the user should know."""

    name: str
    frame: pl.LazyFrame
    warnings: list[str]


def open_sheet(source: Path, path: Path, sheet: str | None) -> Opened:
    """Read a sheet, named after the workbook and itself if there are more."""
    table = read_table(source, sheet)
    name = path.name
    if not table.is_only_sheet:
        name = f"{path.stem} - {table.sheet}"
    return Opened(name, table.frame.lazy(), table.warnings)


def open_file(source: Path, path: Path, sheet: str | None) -> Opened:
    """Open the copy of a supported file, lazily if its format allows it."""
    if source.suffix in SUFFIXES:
        return open_sheet(source, path, sheet)
    if source.suffix == ".parquet":
        return Opened(path.name, pl.scan_parquet(source), [])
    frame = scan_delimited(source, SEPARATORS[source.suffix])
    return Opened(path.name, frame, [])


def convert(frame: pl.LazyFrame, target: Path) -> list[ColumnInfo]:
    """Stream rows to Parquet with stable row identifiers."""
    schema = frame.collect_schema()
    if ROW_ID in schema:
        raise OperationFailedError(
            ErrorCode.RESERVED_COLUMN, f"The column name {ROW_ID} is reserved."
        )
    frame.with_row_index(ROW_ID).sink_parquet(target)
    return [ColumnInfo(name=name, dtype=str(dtype)) for name, dtype in schema.items()]


def checked_suffix(path: Path) -> str:
    """Return the normalised extension of an importable file."""
    suffix = path.suffix.lower()
    if suffix not in FORMATS:
        raise OperationFailedError(ErrorCode.UNSUPPORTED_FORMAT, UNSUPPORTED)
    if not path.is_file():
        raise OperationFailedError(ErrorCode.FILE_NOT_FOUND, f"No file at {path}.")
    return suffix


def require_workbook(suffix: str) -> None:
    """Refuse a sheet name for a file that has no sheets."""
    if suffix not in SUFFIXES:
        raise OperationFailedError(
            ErrorCode.SHEET_NOT_FOUND, "Only Excel files have sheets."
        )


def copy_and_hash(path: Path, copy: Path, report: Report) -> str:
    """Copy a file in parts and return the hex digest of what was copied."""
    digest = hashlib.sha256()
    copied = 0
    with path.open("rb") as source, copy.open("wb") as target:
        size = max(os.fstat(source.fileno()).st_size, 1)
        for part in iter(partial(source.read, PART_BYTES), b""):
            _ = target.write(part)
            digest.update(part)
            copied += len(part)
            report("Copying the file", min(copied / size, 1))
    return digest.hexdigest()


def copy_source(path: Path, copy: Path, report: Report) -> str:
    """Copy the original so later changes to it cannot affect the dataset."""
    try:
        return copy_and_hash(path, copy, report)
    except OSError as error:
        raise OperationFailedError(
            ErrorCode.FILE_UNREADABLE, f"Cannot copy {path}: {error.strerror}."
        ) from error


def prepare(
    parameters: ImportParameters, copy: Path, target: Path, report: Report
) -> Prepared:
    """Copy and convert a file. Runs in a worker and only writes staged files."""
    path = parameters.path
    digest = copy_source(path, copy, report)
    report("Converting", None)
    try:
        opened = open_file(copy, path, parameters.sheet)
        columns = convert(opened.frame, target)
        row_count = pl.scan_parquet(target).select(pl.len()).collect().item()
    except PolarsError as error:
        raise OperationFailedError(
            ErrorCode.FILE_MALFORMED, f"Cannot read the file: {error}"
        ) from error
    report("Saving", None)
    flush_to_disk(copy)
    flush_to_disk(target)
    source = SourceRecord(opened.name, digest)
    return Prepared(source, Content(row_count, columns), opened.warnings)


def import_dataset(context: ExecutionContext, parameters: ImportParameters) -> Outcome:
    """Store the source and its Parquet form, then record them together."""
    dataset_id = str(uuid4())
    path = parameters.path
    suffix = checked_suffix(path)
    if parameters.sheet is not None:
        require_workbook(suffix)
    with context.storage.staged(dataset_id) as folder:
        copy = folder / f"source{suffix}"
        target = folder / f"{FIRST_VERSION}.parquet"
        work = partial(prepare, parameters, copy, target)
        prepared = context.jobs.run(context.request, f"Import {path.name}", work)
        row_count, columns = prepared.content.row_count, list(prepared.content.columns)
        version = VersionRecord(dataset_id, FIRST_VERSION, row_count, columns)
        with context.storage.published(dataset_id):
            context.metadata.add_dataset(context.request, prepared.source, version)
    data = ImportData(row_count=row_count, columns=columns)
    return Outcome(
        data.model_dump(mode="json"),
        dataset_id,
        FIRST_VERSION,
        warnings=prepared.warnings,
    )


def describe_workbook(
    _context: ExecutionContext, parameters: WorkbookParameters
) -> Outcome:
    """List the sheets of an Excel file, so that the user can choose."""
    path = parameters.path
    require_workbook(checked_suffix(path))
    try:
        found = list_sheets(path)
    except OSError as error:
        raise OperationFailedError(
            ErrorCode.FILE_UNREADABLE, f"Cannot open {path}: {error.strerror}."
        ) from error
    sheets = [SheetInfo(name=sheet.name, hidden=sheet.hidden) for sheet in found]
    return Outcome(WorkbookData(sheets=sheets).model_dump(mode="json"), None)


IMPORT_DATASET = OperationDefinition(
    operation_id="dataset.import",
    version=1,
    effect=EffectType.CREATE,
    parameters=ImportParameters,
    handler=import_dataset,
)
DESCRIBE_WORKBOOK = OperationDefinition(
    "file.list_sheets", 1, EffectType.LIST, WorkbookParameters, describe_workbook
)
