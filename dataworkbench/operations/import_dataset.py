"""Import a file as the first version of a new dataset."""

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
from dataworkbench.jobs import Report
from dataworkbench.metadata import Content, SourceRecord, VersionRecord
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import ROW_ID, flush_to_disk

FIRST_VERSION = 1
PART_BYTES = 4 * 1024 * 1024
SEPARATORS = {".csv": ",", ".tsv": "\t"}
FORMATS = {*SEPARATORS, ".parquet"}


class ImportParameters(Contract):
    """Which local file to import."""

    path: Path


class ImportData(Contract):
    """Shape of the imported dataset."""

    row_count: int
    columns: list[ColumnInfo]


@dataclass(frozen=True)
class Prepared:
    """What a worker learned about the staged files."""

    sha256: str
    content: Content


def scan(path: Path) -> pl.LazyFrame:
    """Open a supported file lazily."""
    if path.suffix == ".parquet":
        return pl.scan_parquet(path)
    return scan_delimited(path, SEPARATORS[path.suffix])


def convert(source: Path, target: Path) -> list[ColumnInfo]:
    """Stream a source file to Parquet with stable row identifiers."""
    frame = scan(source)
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
        raise OperationFailedError(
            ErrorCode.UNSUPPORTED_FORMAT, "Only CSV, TSV and Parquet can be imported."
        )
    if not path.is_file():
        raise OperationFailedError(ErrorCode.FILE_NOT_FOUND, f"No file at {path}.")
    return suffix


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


def prepare(path: Path, copy: Path, target: Path, report: Report) -> Prepared:
    """Copy and convert a file. Runs in a worker and only writes staged files."""
    digest = copy_source(path, copy, report)
    report("Converting", None)
    try:
        columns = convert(copy, target)
        row_count = pl.scan_parquet(target).select(pl.len()).collect().item()
    except PolarsError as error:
        raise OperationFailedError(
            ErrorCode.FILE_MALFORMED, f"Cannot read the file: {error}"
        ) from error
    report("Saving", None)
    flush_to_disk(copy)
    flush_to_disk(target)
    return Prepared(digest, Content(row_count, columns))


def import_dataset(context: ExecutionContext, parameters: ImportParameters) -> Outcome:
    """Store the source and its Parquet form, then record them together."""
    dataset_id = str(uuid4())
    path = parameters.path
    suffix = checked_suffix(path)
    with context.storage.staged(dataset_id) as folder:
        copy = folder / f"source{suffix}"
        target = folder / f"{FIRST_VERSION}.parquet"
        work = partial(prepare, path, copy, target)
        prepared = context.jobs.run(context.request, f"Import {path.name}", work)
        row_count, columns = prepared.content.row_count, list(prepared.content.columns)
        source = SourceRecord(path.name, prepared.sha256)
        version = VersionRecord(dataset_id, FIRST_VERSION, row_count, columns)
        with context.storage.published(dataset_id):
            context.metadata.add_dataset(context.request, source, version)
    data = ImportData(row_count=row_count, columns=columns)
    return Outcome(data.model_dump(mode="json"), dataset_id, FIRST_VERSION)


IMPORT_DATASET = OperationDefinition(
    operation_id="dataset.import",
    version=1,
    effect=EffectType.CREATE,
    parameters=ImportParameters,
    handler=import_dataset,
)
