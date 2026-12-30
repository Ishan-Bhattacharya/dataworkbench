"""Import a file as the first version of a new dataset."""

import shutil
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
from dataworkbench.metadata import SourceRecord, VersionRecord
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome
from dataworkbench.storage import sha256

ROW_ID = "__row_id"
FIRST_VERSION = 1
SEPARATORS = {".csv": ",", ".tsv": "\t"}
FORMATS = {*SEPARATORS, ".parquet"}


class ImportParameters(Contract):
    """Which local file to import."""

    path: Path


class ImportData(Contract):
    """Shape of the imported dataset."""

    row_count: int
    columns: list[ColumnInfo]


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


def copy_source(path: Path, copy: Path) -> None:
    """Copy the original so later changes to it cannot affect the dataset."""
    try:
        _ = shutil.copyfile(path, copy)
    except OSError as error:
        raise OperationFailedError(
            ErrorCode.FILE_UNREADABLE, f"Cannot copy {path}: {error.strerror}."
        ) from error


def import_dataset(context: ExecutionContext, parameters: ImportParameters) -> Outcome:
    """Store the source and its Parquet form, then record them together."""
    dataset_id = str(uuid4())
    suffix = checked_suffix(parameters.path)
    with context.storage.staged(dataset_id) as folder:
        copy = folder / f"source{suffix}"
        target = folder / f"{FIRST_VERSION}.parquet"
        copy_source(parameters.path, copy)
        try:
            columns = convert(copy, target)
            row_count = pl.scan_parquet(target).select(pl.len()).collect().item()
        except PolarsError as error:
            raise OperationFailedError(
                ErrorCode.FILE_MALFORMED, f"Cannot read the file: {error}"
            ) from error
        source = SourceRecord(parameters.path.name, sha256(copy))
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
