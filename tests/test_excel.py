"""An Excel sheet keeps every value, or says which cells it could not keep."""

from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import JsonValue

from dataworkbench import excel
from dataworkbench.contracts import ErrorCode, OperationResult
from tests.engine import Engine, error_code, imported
from tests.workbook import (
    CLOCK,
    DATE,
    LENGTH,
    MOMENT,
    formula,
    number,
    truth,
    words,
    write_workbook,
)

SMALL = [[words("a")], [number(1)]]


def bring_in(engine: Engine, path: Path, **choice: JsonValue) -> OperationResult:
    """Import a workbook."""
    request = engine.request("dataset.import", {"path": str(path), **choice})
    return engine.interconnect.submit(request)


def column(
    engine: Engine, folder: Path, cells: Sequence[str]
) -> tuple[str, list[JsonValue], list[str]]:
    """Import cells under a header; return their type, values and warnings."""
    rows = [[words("a"), words("row")]]
    rows += [[cell, number(row)] for row, cell in enumerate(cells)]
    result = bring_in(engine, write_workbook(folder / "one.xlsx", {"S": rows}))
    kind = imported(result).columns[0].dtype
    assert result.dataset_id is not None
    values = [row[0] for row in engine.page(result.dataset_id).rows]
    return kind, values, result.warnings


@pytest.mark.parametrize(
    ("cells", "kind", "values"),
    [
        ([number(1), number(-2), ""], "Int64", [1, -2, None]),
        ([number(1), number(0.1)], "Float64", [1.0, 0.1]),
        ([words("007"), words("8")], "String", ["007", "8"]),
        ([number(1)] * 1500 + [words("x")], "String", ["1"] * 1500 + ["x"]),
        ([truth(1), truth(0)], "Boolean", [True, False]),
        ([truth(1), number(1)], "String", ["true", "1"]),
        ([number(45000, DATE), number(45001, DATE)], "Date", None),
        (
            [number(45000.5, MOMENT), ""],
            "Datetime(time_unit='us', time_zone=None)",
            None,
        ),
        ([number(0.5, CLOCK), number(0.75, CLOCK)], "Time", None),
        ([number(1.25, LENGTH)], "Duration(time_unit='ms')", None),
        (["", ""], "String", [None, None]),
        ([formula("<v>3</v>"), formula("<v>4</v>")], "Int64", [3, 4]),
    ],
)
def test_types_are_those_of_excel(
    engine: Engine,
    tmp_path: Path,
    cells: list[str],
    kind: str,
    values: list[JsonValue] | None,
) -> None:
    """Whole numbers, dates and times are told apart, and nothing is changed."""
    found, read, warnings = column(engine, tmp_path, cells)
    assert (found, warnings) == (kind, [])
    if values is not None:
        assert read == values[: len(read)]
        assert engine.metadata.datasets()[0].row_count == len(values)


def test_dates_and_times_have_the_right_value(engine: Engine, tmp_path: Path) -> None:
    """Excel counts days from 1900."""
    dates = [number(45000, DATE)]
    assert column(engine, tmp_path, dates)[1] == ["2023-03-15"]
    moments = [number(45000.5, MOMENT)]
    assert str(column(engine, tmp_path, moments)[1][0]).startswith("2023-03-15T12:00")
    clock = [number(0.75, CLOCK)]
    assert str(column(engine, tmp_path, clock)[1][0]).startswith("18:00")


def test_lost_values_are_reported(engine: Engine, tmp_path: Path) -> None:
    """Errors and formulas without a result are blank, and the cells are named."""
    error = '<c r="@" t="e"><v>#N/A</v></c>'
    empty_text = formula("<v></v>", "str")
    missing = formula("<v/>")
    _, values, warnings = column(engine, tmp_path, [number(1), error, missing])
    assert values == [1, None, None]
    assert ["1 cell (A3)" in warnings[0], "1 cell (A4)" in warnings[1]] == [True, True]
    _, values, warnings = column(engine, tmp_path, [error] * 7)
    assert "7 cells (A2, A3, A4, A5, A6, …)" in warnings[0]
    assert column(engine, tmp_path, [words("x"), empty_text])[2] == []


def test_long_numbers_are_reported(engine: Engine, tmp_path: Path) -> None:
    """A number that Excel cannot hold exactly stays as Excel reads it."""
    kind, _, warnings = column(engine, tmp_path, [number("12345678901234567891")])
    assert kind == "Float64"
    assert warnings == [
        "Excel keeps only 15 digits, so long numbers may be rounded in: a."
    ]


def test_headers_and_empty_space(engine: Engine, tmp_path: Path) -> None:
    """Rows above the header are skipped, and unnamed columns get their letter."""
    rows = [[], ["", words("a"), "", words("a")], ["", truth(1), number(2), number(3)]]
    rows.append(["", number(1), number(2), number(3)])
    result = bring_in(engine, write_workbook(tmp_path / "Book.XLSX", {"S": rows}))
    names = [found.name for found in imported(result).columns]
    assert names == ["a", "Column C", "a_1"]
    assert result.dataset_id is not None
    assert engine.page(result.dataset_id).rows == [["true", 2, 3], ["1", 2, 3]]
    assert engine.names() == ["Book.XLSX"]


def test_choosing_a_sheet(engine: Engine, tmp_path: Path) -> None:
    """Charts are left out, and a workbook with several sheets needs a choice."""
    sheets = {"Q1": SMALL, "Chart": [], "Notes": SMALL, "Empty": []}
    path = write_workbook(
        tmp_path / "sales.xlsm", sheets, hidden=["Notes"], charts=["Chart"]
    )
    request = engine.request("file.list_sheets", {"path": str(path)})
    assert engine.interconnect.submit(request).data == {
        "sheets": [
            {"name": "Q1", "hidden": False},
            {"name": "Notes", "hidden": True},
            {"name": "Empty", "hidden": False},
        ]
    }
    assert imported(bring_in(engine, path, sheet="Notes")).row_count == 1
    assert engine.names() == ["sales - Notes"]
    assert error_code(bring_in(engine, path)) is ErrorCode.SHEET_NOT_FOUND
    unknown = bring_in(engine, path, sheet="Chart")
    assert error_code(unknown) is ErrorCode.SHEET_NOT_FOUND
    empty = bring_in(engine, path, sheet="Empty")
    assert error_code(empty) is ErrorCode.FILE_MALFORMED
    assert len(engine.published()) == 1


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"nope", "damaged"),
        (b"\xd0\xcf\x11\xe0rest", "password"),
    ],
)
def test_files_that_do_not_open(
    engine: Engine, tmp_path: Path, content: bytes, message: str
) -> None:
    """The reason says what to do, both when listing and when importing."""
    path = tmp_path / "bad.xlsx"
    _ = path.write_bytes(content)
    for operation in ("file.list_sheets", "dataset.import"):
        request = engine.request(operation, {"path": str(path)})
        result = engine.interconnect.submit(request)
        assert error_code(result) is ErrorCode.FILE_MALFORMED
        assert result.error is not None
        assert message in result.error.message
    assert engine.published() == []


def test_a_sheet_is_only_for_workbooks(engine: Engine, tmp_path: Path) -> None:
    """A CSV file has no sheets."""
    path = tmp_path / "a.csv"
    _ = path.write_text("a\n1\n")
    chosen = bring_in(engine, path, sheet="S")
    assert error_code(chosen) is ErrorCode.SHEET_NOT_FOUND
    listing = engine.request("file.list_sheets", {"path": str(path)})
    assert error_code(engine.interconnect.submit(listing)) is ErrorCode.SHEET_NOT_FOUND


def test_reading_in_parts_never_splits_a_cell(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every row arrives whole, however small the parts are."""
    rows = b"".join(b'<row r="%d"><c r="A%d"/></row>' % (n, n) for n in range(50))
    for size in (1, 7, 64):
        monkeypatch.setattr(excel, "PART_BYTES", size)
        parts = list(excel.whole_rows(BytesIO(rows)))
        assert b"".join(parts) == rows
        assert all(part.endswith(b"row>") for part in parts if part)


@pytest.mark.parametrize(
    ("index", "letters"), [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ"), (702, "AAA")]
)
def test_column_letters(index: int, letters: str) -> None:
    """Positions and letters turn into each other."""
    assert excel.column_letters(index) == letters
    assert excel.column_index(letters.encode()) == index
