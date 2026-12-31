"""Read a sheet of an Excel workbook without losing a value silently."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, time
from functools import partial
from io import BytesIO
from pathlib import Path, PurePosixPath
from posixpath import normpath
from typing import IO, Protocol
from xml.parsers import expat
from zipfile import BadZipFile, ZipFile

import fastexcel
import polars as pl
import polars.selectors as cs

from dataworkbench.contracts import ErrorCode, OperationFailedError

SUFFIXES = {".xlsx", ".xlsm"}
PACKAGE = PurePosixPath("/")
OLD_FORMAT = b"\xd0\xcf\x11\xe0"
PART_BYTES = 8 * 1024 * 1024
EXACT = 2**53
NAMED_CELLS = 5
EPOCHS = (date(1899, 12, 31), date(1904, 1, 1))
FLAGS = (b't="b"', b't="e"', b"t='b'", b"t='e'")
FORMULAS = (b"<f", b":f")
type Marks = tuple[bytes, ...]
type Match = re.Match[bytes]
END_OF_ROW = b"row>"
FLAGGED = re.compile(rb"""<(?:\w+:)?c\s([^>]*\bt=["']([be])["'][^>]*)>""")
UNCALCULATED = re.compile(
    rb"""<(?:\w+:)?c\b([^>]*)>\s*
    <(?:\w+:)?f\b(?:[^>]*/>|[^>]*>[^<]*</(?:\w+:)?f>)\s*
    (?:<(?:\w+:)?v\s*/>|<(?:\w+:)?v>\s*</(?:\w+:)?v>)?\s*
    </(?:\w+:)?c>""",
    re.VERBOSE,
)
TEXT_RESULT = re.compile(rb"""\bt=["']str["']""")
PLACE = re.compile(rb"""\br=["']([A-Z]+)([0-9]+)["']""")


@dataclass(frozen=True)
class Sheet:
    """A sheet of cells in a workbook."""

    name: str
    hidden: bool
    part: str


@dataclass
class Findings:
    """Cells whose value the reader would change or drop without saying so."""

    errors: list[str] = field(default_factory=list[str])
    uncalculated: list[str] = field(default_factory=list[str])
    boolean_columns: set[int] = field(default_factory=set[int])


@dataclass(frozen=True)
class Table:
    """The rows of a sheet and what the user should know about them."""

    sheet: str
    is_only_sheet: bool
    frame: pl.DataFrame
    warnings: list[str]


class Loaded(Protocol):
    """A sheet that fastexcel has read."""

    def available_columns(self) -> list[fastexcel.ColumnInfo]:
        """Describe every column."""
        ...

    def to_polars(self) -> pl.DataFrame:
        """Return the cells."""
        ...


class Reader(Protocol):
    """The part of fastexcel's reader used here, without its PyArrow types."""

    def load_sheet(
        self,
        idx_or_name: str,
        *,
        schema_sample_rows: None,
        dtypes: dict[str | int, fastexcel.DType],
    ) -> Loaded:
        """Read a sheet, choosing types from every row."""
        ...


def malformed(reason: str) -> OperationFailedError:
    """Build the failure of a workbook that cannot be read."""
    return OperationFailedError(
        ErrorCode.FILE_MALFORMED, f"Cannot read the Excel file: {reason}"
    )


def elements(document: bytes, wanted: str) -> list[dict[str, str]]:
    """List the attributes of every element with a name, in any namespace."""
    found: list[dict[str, str]] = []

    def start(tag: str, attributes: dict[str, str]) -> None:
        if tag.rpartition(" ")[2] == wanted:
            found.append(attributes)

    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartElementHandler = start
    _ = parser.ParseFile(BytesIO(document))
    return found


def relation(attributes: dict[str, str]) -> str:
    """Return the identifier that links a sheet to its part of the file."""
    linked = (value for key, value in attributes.items() if key.endswith(" id"))
    return next(linked, "")


def linked_parts(workbook: ZipFile, owner: PurePosixPath, kind: str) -> dict[str, str]:
    """Map identifiers to the parts of one kind that a part refers to."""
    listing = owner.parent / "_rels" / f"{owner.name}.rels"
    links = elements(workbook.read(str(listing).lstrip("/")), "Relationship")
    return {
        link["Id"]: normpath(owner.parent / link["Target"]).lstrip("/")
        for link in links
        if link["Type"].endswith(f"/{kind}")
    }


def sheets_in(workbook: ZipFile) -> list[Sheet]:
    """Follow the links from the file to its workbook and on to its cells."""
    main = next(iter(linked_parts(workbook, PACKAGE, "officeDocument").values()), "")
    parts = linked_parts(workbook, PurePosixPath("/") / main, "worksheet")
    return [
        Sheet(
            sheet["name"],
            sheet.get("state", "visible") != "visible",
            parts[relation(sheet)],
        )
        for sheet in elements(workbook.read(main), "sheet")
        if relation(sheet) in parts
    ]


def refuse_old_format(path: Path) -> None:
    """Explain why a protected or old workbook does not open."""
    with path.open("rb") as file:
        start = file.read(len(OLD_FORMAT))
    if start == OLD_FORMAT:
        reason = (
            "it has a password or uses the old .xls format. Save it in Excel as"
            " .xlsx without a password, then import that file."
        )
        raise malformed(reason)


def list_sheets(path: Path) -> list[Sheet]:
    """List the sheets that hold cells, in the order of the workbook."""
    refuse_old_format(path)
    try:
        with ZipFile(path) as workbook:
            return sheets_in(workbook)
    except (BadZipFile, KeyError, expat.ExpatError) as error:
        reason = "it is damaged or not an Excel file."
        raise malformed(reason) from error


def choose_sheet(sheets: list[Sheet], name: str | None) -> Sheet:
    """Return the named sheet, or the only one when no name is given."""
    if name is None and len(sheets) == 1:
        return sheets[0]
    if name is None:
        raise OperationFailedError(
            ErrorCode.SHEET_NOT_FOUND,
            f"This workbook has {len(sheets)} sheets. Name the one to import.",
        )
    for sheet in sheets:
        if sheet.name == name:
            return sheet
    raise OperationFailedError(
        ErrorCode.SHEET_NOT_FOUND, f"This workbook has no sheet called {name}."
    )


def whole_rows(source: IO[bytes]) -> Iterator[bytes]:
    """Read a sheet in parts that never split a cell."""
    rest = b""
    for part in iter(partial(source.read, PART_BYTES), b""):
        rest += part
        end = rest.rfind(END_OF_ROW) + len(END_OF_ROW)
        if end >= len(END_OF_ROW):
            yield rest[:end]
            rest = rest[end:]
    yield rest


def stored_rows(path: Path, sheet: Sheet) -> Iterator[bytes]:
    """Read the rows of a sheet as the file stores them."""
    with ZipFile(path) as workbook, workbook.open(sheet.part) as source:
        yield from whole_rows(source)


def matches(pattern: re.Pattern[bytes], marks: Marks, rows: bytes) -> list[Match]:
    """Search only rows that hold one of the marks, because most have none."""
    if not any(mark in rows for mark in marks):
        return []
    return list(pattern.finditer(rows))


def column_index(letters: bytes) -> int:
    """Turn a column such as AB into its position, counted from 0."""
    index = 0
    for letter in letters:
        index = index * 26 + letter - ord("A") + 1
    return index - 1


def column_letters(index: int) -> str:
    """Turn a position into the column's letters."""
    letters = ""
    left = index + 1
    while left > 0:
        left, letter = divmod(left - 1, 26)
        letters = chr(ord("A") + letter) + letters
    return letters


def place_of(attributes: bytes) -> tuple[int, str]:
    """Return the column and the address of a cell."""
    found = PLACE.search(attributes)
    if found is None:
        reason = "a cell does not say where it belongs."
        raise malformed(reason)
    letters, row = found.groups()
    return column_index(letters), (letters + row).decode()


def inspect_rows(rows: bytes, findings: Findings) -> None:
    """Note the errors, true or false values and missing results in some rows."""
    for found in matches(FLAGGED, FLAGS, rows):
        column, address = place_of(found[1])
        if found[2] == b"b":
            findings.boolean_columns.add(column)
        else:
            findings.errors.append(address)
    findings.uncalculated += [
        place_of(found[1])[1]
        for found in matches(UNCALCULATED, FORMULAS, rows)
        if TEXT_RESULT.search(found[1]) is None
    ]


def inspect_sheet(path: Path, sheet: Sheet) -> Findings:
    """Look through the cells as they are stored."""
    findings = Findings()
    try:
        for rows in stored_rows(path, sheet):
            inspect_rows(rows, findings)
    except (BadZipFile, KeyError) as error:
        reason = f"the sheet {sheet.name} is damaged."
        raise malformed(reason) from error
    return findings


def reader_of(path: Path) -> Reader:
    """Open a workbook with fastexcel."""
    return fastexcel.read_excel(path)


def load(path: Path, sheet: Sheet, booleans: set[int]) -> pl.DataFrame:
    """Read the cells, as text where true or false would become a number."""
    reader = reader_of(path)
    loaded = reader.load_sheet(sheet.name, schema_sample_rows=None, dtypes={})
    columns = loaded.available_columns()
    mixed: dict[str | int, fastexcel.DType] = {
        column.absolute_index: "string"
        for column in columns
        if column.absolute_index in booleans and column.dtype != "boolean"
    }
    if mixed:
        loaded = reader.load_sheet(sheet.name, schema_sample_rows=None, dtypes=mixed)
    names = {
        column.name: f"Column {column_letters(column.absolute_index)}"
        for column in columns
        if column.column_name_from == "generated"
    }
    taken = {column.name for column in columns}
    free = {old: new for old, new in names.items() if new not in taken}
    return loaded.to_polars().rename(free)


def dated(values: pl.Series) -> pl.Series:
    """Excel keeps dates and times of day as moments, so tell them apart."""
    days = values.dt.date()
    midnight = values.dt.time() == time(0)
    if midnight.all():
        return days
    if any((days == epoch).all() for epoch in EPOCHS):
        return values.dt.time()
    return values.cast(pl.Datetime("us"))


def typed(values: pl.Series) -> pl.Series:
    """Give a column the type that its values have in Excel."""
    if values.dtype == pl.Null or values.null_count() == values.len():
        return values.cast(pl.String)
    if values.dtype == pl.Float64 and is_whole(values) and fits(values):
        return values.cast(pl.Int64)
    if values.dtype.base_type() is pl.Datetime:
        return dated(values)
    return values


def is_whole(values: pl.Series) -> bool:
    """Tell whether a column has only whole numbers; Excel has no such type."""
    return (values == values.round()).all()


def fits(values: pl.Series) -> bool:
    """Tell whether every whole number is one that Excel can hold exactly."""
    return (values.abs() <= EXACT).all()


def imprecise(frame: pl.DataFrame) -> list[str]:
    """Name the columns of whole numbers that are too long for Excel."""
    return [
        values.name
        for values in frame.select(cs.float())
        if is_whole(values) and not fits(values)
    ]


def cells(addresses: list[str]) -> str:
    """Name some cells, such as "3 cells (A1, B2, C3)"."""
    count = len(addresses)
    shown = ", ".join(addresses[:NAMED_CELLS])
    if count > NAMED_CELLS:
        shown += ", …"
    if count == 1:
        return f"1 cell ({shown})"
    return f"{count:,} cells ({shown})"


def describe(findings: Findings, long_numbers: list[str]) -> list[str]:
    """Explain every value that is not what the workbook shows."""
    warnings: list[str] = []
    if findings.errors:
        warnings.append(
            f"{cells(findings.errors)} with an Excel error such as #N/A became blank."
        )
    if findings.uncalculated:
        warnings.append(
            f"{cells(findings.uncalculated)} with a formula that was never calculated"
            " became blank. Open and save the workbook in Excel, then import it again."
        )
    if long_numbers:
        warnings.append(
            "Excel keeps only 15 digits, so long numbers may be rounded in:"
            f" {', '.join(long_numbers)}."
        )
    return warnings


def read_table(path: Path, name: str | None) -> Table:
    """Read one sheet, whose first row with a value holds the column names."""
    sheets = list_sheets(path)
    sheet = choose_sheet(sheets, name)
    findings = inspect_sheet(path, sheet)
    try:
        loaded = load(path, sheet, findings.boolean_columns)
    except fastexcel.FastExcelError as error:
        reason = f"the sheet {sheet.name} cannot be read."
        raise malformed(reason) from error
    if not loaded.width:
        reason = f"the sheet {sheet.name} is empty."
        raise malformed(reason)
    frame = pl.DataFrame([typed(values) for values in loaded])
    warnings = describe(findings, imprecise(frame))
    return Table(sheet.name, len(sheets) == 1, frame, warnings)
