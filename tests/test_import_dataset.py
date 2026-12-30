"""Importing stores an untouched source and a complete first version."""

import os
from collections.abc import Callable
from pathlib import Path

import polars as pl
import pytest

from dataworkbench.contracts import ColumnInfo, ErrorCode, OperationFailedError
from dataworkbench.operations.import_dataset import copy_source
from tests.engine import Engine, error_code, imported

ORDERS = pl.DataFrame({"id": [1, 2, 3], "région": ["Nord", None, "東"]})


def write_tsv(frame: pl.DataFrame, path: Path) -> None:
    """Write tab-separated text."""
    frame.write_csv(path, separator="\t")


@pytest.mark.parametrize(
    ("name", "write"),
    [
        ("orders.csv", pl.DataFrame.write_csv),
        ("orders.CSV", pl.DataFrame.write_csv),
        ("orders.tsv", write_tsv),
        ("orders.parquet", pl.DataFrame.write_parquet),
    ],
)
def test_every_format_imports_the_same_table(
    engine: Engine,
    tmp_path: Path,
    name: str,
    write: Callable[[pl.DataFrame, Path], None],
) -> None:
    """Types, nulls and non-ASCII text survive, and the source is copied exactly."""
    source = tmp_path / name
    write(ORDERS, source)
    original = source.read_bytes()
    result = engine.load(source)
    data = imported(result)
    assert result.output_version == 1
    assert data.row_count == 3
    assert data.columns == [
        ColumnInfo(name="id", dtype="Int64"),
        ColumnInfo(name="région", dtype="String"),
    ]
    assert result.dataset_id is not None
    copies = list((engine.root / "datasets" / result.dataset_id).glob("source.*"))
    assert [copy.read_bytes() for copy in copies] == [original]
    assert source.read_bytes() == original
    assert engine.page(result.dataset_id).rows == [[1, "Nord"], [2, None], [3, "東"]]


def test_a_late_text_value_makes_the_whole_column_text(
    engine: Engine, tmp_path: Path
) -> None:
    """Types come from the whole file, not its first rows."""
    source = tmp_path / "late.csv"
    _ = source.write_text("code\n" + "1\n" * 20_000 + "A7\n")
    data = imported(engine.load(source))
    assert data.columns == [ColumnInfo(name="code", dtype="String")]
    assert data.row_count == 20_001


@pytest.mark.parametrize(
    ("common", "last", "expected"),
    [
        ("2024-01-02", "2024-01-03", ("Date", "2024-01-03")),
        ("2024-01-02", "", ("Date", None)),
        ("03:04:05", "03:04:06", ("Time", "03:04:06")),
        ("2024-01-02", "n/a", ("String", "n/a")),
        ("2024-01-02", "2024-13-45", ("String", "2024-13-45")),
        ("2024-01-02", "03/04/2024", ("String", "03/04/2024")),
        ("", "2024-01-02", ("String", "2024-01-02")),
    ],
)
def test_dates_are_only_used_when_every_row_fits(
    engine: Engine,
    tmp_path: Path,
    common: str,
    last: str,
    expected: tuple[str, str | None],
) -> None:
    """A late value that is not a date keeps the column as text, losing nothing."""
    source = tmp_path / "dates.tsv"
    rows = f"{common}\t1\n" * 3000 + f"{last}\t1\n"
    _ = source.write_text("when\tn\n" + rows)
    page = engine.page(engine.load_id(source), offset=3000)
    assert (page.columns[0].dtype, page.rows[0][0]) == expected
    assert page.row_ids == [3000]


@pytest.mark.parametrize(
    ("common", "last", "expected"),
    [
        ("12345", "01234", ("String", "01234")),
        ("12345", "-007", ("String", "-007")),
        ("1.5", "01.5", ("String", "01.5")),
        ("", "00", ("String", "00")),
        ("10", "0", ("Int64", 0)),
        ("1.5", "0.5", ("Float64", 0.5)),
        ("1.5", "-0.5", ("Float64", -0.5)),
    ],
)
def test_leading_zeros_are_kept_as_text(
    engine: Engine,
    tmp_path: Path,
    common: str,
    last: str,
    expected: tuple[str, str | float],
) -> None:
    """One code such as 01234 in any row makes the column text."""
    source = tmp_path / "codes.csv"
    _ = source.write_text("n,code\n" + f"1,{common}\n" * 3000 + f"1,{last}\n")
    page = engine.page(engine.load_id(source), offset=3000)
    assert (page.columns[1].dtype, page.rows[0][1]) == expected
    assert page.columns[0].dtype == "Int64"


def test_a_header_without_rows_is_an_empty_dataset(
    engine: Engine, tmp_path: Path
) -> None:
    """No rows is valid; the columns are still known."""
    source = tmp_path / "header.csv"
    _ = source.write_text("a,b\n")
    page = engine.page(engine.load_id(source))
    assert page.total_rows == 0
    assert page.rows == []
    assert [column.name for column in page.columns] == ["a", "b"]


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("empty.csv", b"", ErrorCode.FILE_MALFORMED),
        ("ragged.csv", b"a,b\n1,2,3\n", ErrorCode.FILE_MALFORMED),
        ("binary.csv", b"a,b\n\xff\xfe,1\n", ErrorCode.FILE_MALFORMED),
        ("broken.parquet", b"nope", ErrorCode.FILE_MALFORMED),
        ("reserved.csv", b"__row_id,a\n1,2\n", ErrorCode.RESERVED_COLUMN),
        ("sheet.xlsx", b"", ErrorCode.UNSUPPORTED_FORMAT),
    ],
)
def test_rejected_files_leave_nothing_behind(
    engine: Engine, tmp_path: Path, name: str, content: bytes, code: ErrorCode
) -> None:
    """Each problem has its own code and no files are kept."""
    source = tmp_path / name
    _ = source.write_bytes(content)
    assert error_code(engine.load(source)) is code
    assert engine.published() == []


def test_a_missing_file_is_reported(engine: Engine, tmp_path: Path) -> None:
    """The path does not exist."""
    result = engine.load(tmp_path / "missing.csv")
    assert error_code(result) is ErrorCode.FILE_NOT_FOUND


def test_an_unreadable_file_is_reported(tmp_path: Path) -> None:
    """Every system refuses to open a folder as a file."""

    def report(_step: str, _fraction: float | None) -> None:
        pytest.fail("Nothing was copied.")

    with pytest.raises(OperationFailedError, match="Cannot copy") as failure:
        _ = copy_source(tmp_path, tmp_path / "copy.csv", report)
    assert failure.value.error.code is ErrorCode.FILE_UNREADABLE


@pytest.mark.skipif(os.name == "nt", reason="chmod does not block reading there")
def test_a_locked_file_publishes_nothing(engine: Engine, tmp_path: Path) -> None:
    """The refusal reaches the caller, and no dataset is made."""
    source = tmp_path / "locked.csv"
    _ = source.write_text("a\n1\n")
    source.chmod(0)
    assert error_code(engine.load(source)) is ErrorCode.FILE_UNREADABLE
    assert engine.published() == []


def test_a_failed_metadata_write_removes_the_files(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dataset is never half-registered."""
    source = tmp_path / "orders.csv"
    ORDERS.write_csv(source)
    seen: list[Path] = []

    def fail(*_arguments: object) -> None:
        seen.extend(engine.published())
        message = "disk full"
        raise OSError(message)

    monkeypatch.setattr(engine.metadata, "add_dataset", fail)
    assert error_code(engine.load(source)) is ErrorCode.INTERNAL
    assert len(seen) == 1
    assert engine.published() == []
