"""Excel files written by hand, so that tests control how each cell is stored."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from zipfile import ZipFile

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
FORMATS = ("General", "yyyy-mm-dd", "yyyy-mm-dd hh:mm:ss", "hh:mm", "[h]:mm")
DATE, MOMENT, CLOCK, LENGTH = range(1, 5)


def number(value: float | str, style: int = 0) -> str:
    """Store a number, or a date or time by its style."""
    return f'<c r="@" s="{style}"><v>{value}</v></c>'


def words(value: str) -> str:
    """Store text."""
    return f'<c r="@" t="inlineStr"><is><t>{value}</t></is></c>'


def truth(value: int) -> str:
    """Store true or false."""
    return f'<c r="@" t="b"><v>{value}</v></c>'


def formula(result: str, kind: str = "n") -> str:
    """Store a formula with its last result, which may be missing."""
    return f'<c r="@" t="{kind}"><f>A1</f>{result}</c>'


def sheet_xml(rows: Sequence[Sequence[str]]) -> str:
    """Give each cell its address; an empty string leaves a cell out."""
    lines = [
        "".join(
            cell.replace("@", f"{chr(ord('A') + column)}{row}", 1)
            for column, cell in enumerate(cells)
        )
        for row, cells in enumerate(rows, 1)
    ]
    body = "".join(f'<row r="{row}">{line}</row>' for row, line in enumerate(lines, 1))
    return f'<worksheet xmlns="{MAIN}"><sheetData>{body}</sheetData></worksheet>'


def styles_xml() -> str:
    """Describe the date and time formats that a style number stands for."""
    formats = "".join(
        f'<numFmt numFmtId="{200 + index}" formatCode="{code}"/>'
        for index, code in enumerate(FORMATS)
    )
    styles = "".join(f'<xf numFmtId="{200 + index}"/>' for index in range(len(FORMATS)))
    return (
        f'<styleSheet xmlns="{MAIN}"><numFmts>{formats}</numFmts>'
        f"<cellXfs>{styles}</cellXfs></styleSheet>"
    )


def write_workbook(
    path: Path,
    sheets: Mapping[str, Sequence[Sequence[str]]],
    *,
    hidden: Sequence[str] = (),
    charts: Sequence[str] = (),
) -> Path:
    """Write a workbook; the named sheets are hidden or hold only a chart."""
    states = dict.fromkeys(hidden, "hidden")
    kinds = dict.fromkeys(charts, "chartsheet")
    listed = "".join(
        f'<sheet name="{name}" sheetId="{index}" r:id="r{index}"'
        f' state="{states.get(name, "visible")}"/>'
        for index, name in enumerate(sheets, 1)
    )
    links = "".join(
        f'<Relationship Id="r{index}" Target="worksheets/sheet{index}.xml"'
        f' Type="{OFFICE}/{kinds.get(name, "worksheet")}"/>'
        for index, name in enumerate(sheets, 1)
    )
    styles = f'<Relationship Id="s" Target="styles.xml" Type="{OFFICE}/styles"/>'
    with ZipFile(path, "w") as file:
        file.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{PACKAGE}"><Relationship Id="w"'
            f' Target="xl/workbook.xml" Type="{OFFICE}/officeDocument"/>'
            "</Relationships>",
        )
        file.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{MAIN}" xmlns:r="{OFFICE}">'
            f"<sheets>{listed}</sheets></workbook>",
        )
        file.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{PACKAGE}">{links}{styles}</Relationships>',
        )
        file.writestr("xl/styles.xml", styles_xml())
        for index, rows in enumerate(sheets.values(), 1):
            file.writestr(f"xl/worksheets/sheet{index}.xml", sheet_xml(rows))
    return path
