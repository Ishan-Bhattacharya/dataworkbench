"""Type detection for CSV and TSV files."""

from collections.abc import Iterable
from pathlib import Path

import polars as pl
import polars.selectors as cs

SAMPLE_ROWS = 1000
LEADING_ZERO = r"^[+-]?0[0-9]"
type Schema = dict[str, pl.DataType]


def count_nulls(frame: pl.LazyFrame, names: Iterable[str]) -> tuple[int, ...]:
    """Count missing values per column in one streaming pass."""
    counts = frame.select(cs.by_name(*names)).null_count()
    return counts.collect(engine="streaming").row(0)


def keep_leading_zeros(path: Path, separator: str, schema: Schema) -> Schema:
    """Turn number columns into text when a value such as 01234 would change."""
    numeric: Schema = {
        name: pl.String() for name, dtype in schema.items() if dtype.is_numeric()
    }
    if not numeric:
        return schema
    padded = cs.by_name(*numeric).str.contains(LEADING_ZERO).any()
    raw = pl.scan_csv(path, separator=separator, schema=schema | numeric)
    found = raw.select(padded).collect(engine="streaming").row(0)
    return schema | {
        name: dtype
        for (name, dtype), changes in zip(numeric.items(), found, strict=True)
        if changes
    }


def temporal_candidates(path: Path, separator: str, schema: Schema) -> Schema:
    """Find text columns whose first rows look like dates or times."""
    sample = pl.scan_csv(
        path,
        separator=separator,
        infer_schema_length=SAMPLE_ROWS,
        try_parse_dates=True,
        ignore_errors=True,
    ).collect_schema()
    return {
        name: sample[name]
        for name, dtype in schema.items()
        if dtype == pl.String and sample[name].is_temporal()
    }


def detect_schema(path: Path, separator: str) -> Schema:
    """Choose types that fit every row; padded codes and odd dates stay text."""
    whole = pl.scan_csv(path, separator=separator, infer_schema_length=None)
    schema = keep_leading_zeros(path, separator, dict(whole.collect_schema()))
    candidates = temporal_candidates(path, separator, schema)
    if not candidates:
        return schema
    text = pl.scan_csv(path, separator=separator, schema=schema)
    parsed = pl.scan_csv(
        path, separator=separator, schema=schema | candidates, ignore_errors=True
    )
    before = count_nulls(text, candidates)
    after = count_nulls(parsed, candidates)
    fitting = zip(candidates.items(), before, after, strict=True)
    return schema | {name: dtype for (name, dtype), b, a in fitting if a == b}


def scan_delimited(path: Path, separator: str) -> pl.LazyFrame:
    """Open a delimited file lazily with types that fit every row."""
    schema = detect_schema(path, separator)
    return pl.scan_csv(path, separator=separator, schema=schema)
