"""Editing one cell stores what was typed, or refuses."""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import (
    ErrorCode,
    ExecutionMode,
    OperationFailedError,
    OperationRequest,
    OperationResult,
)
from dataworkbench.operations.edit_cell import (
    EditCellParameters,
    edit_cell,
    read_value,
)
from dataworkbench.storage import ROW_ID
from tests.engine import Engine, error_code

LARGE = 2**53 + 1
CHOICE = pl.Enum(["a", "b"])
MICRO = pl.Datetime("us")
MILLI = pl.Datetime("ms")
ZONED = pl.Datetime("us", "UTC")

ACCEPTED: list[tuple[pl.DataType | type[pl.DataType], str, object]] = [
    (pl.String, " a ", " a "),
    (pl.Categorical, "new", "new"),
    (CHOICE, "b", "b"),
    (pl.Int8, "127", 127),
    (pl.Int8, " 5.0 ", 5),
    (pl.Int64, str(LARGE), LARGE),
    (pl.Float64, "0.1", 0.1),
    (pl.Float64, "1e3", 1000.0),
    (pl.Float32, "0.1", pytest.approx(0.1)),
    (pl.Float32, "0.10000000149011612", pytest.approx(0.1)),
    (pl.Decimal(10, 2), "1.20", Decimal("1.20")),
    (pl.Boolean, "Yes", True),
    (pl.Boolean, "0", False),
    (pl.Date, "2024-02-29", date(2024, 2, 29)),
    (pl.Time, "10:30:00", time(10, 30)),
    (
        MICRO,
        "2024-01-01T10:00:00.000001",
        datetime.fromisoformat("2024-01-01T10:00:00.000001"),
    ),
    (
        MICRO,
        "2024-01-01T10:00:00.0000010",
        datetime.fromisoformat("2024-01-01T10:00:00.000001"),
    ),
    (
        MILLI,
        "2024-01-01T10:00:00.001",
        datetime.fromisoformat("2024-01-01T10:00:00.001"),
    ),
    (ZONED, "2024-01-01T10:00:00+00:00", datetime(2024, 1, 1, 10, tzinfo=UTC)),
]

REFUSED: list[tuple[pl.DataType | type[pl.DataType], str]] = [
    (CHOICE, "c"),
    (pl.Int8, "128"),
    (pl.Int8, "2.5"),
    (pl.Int8, "x"),
    (pl.Int8, "  "),
    (pl.Int64, "1e40"),
    (pl.Float64, "0.12345678901234567890"),
    (pl.Float64, "nan"),
    (pl.Float64, "inf"),
    (pl.Float64, "1,000"),
    (pl.Float32, "0.123456789"),
    (pl.Decimal(10, 2), "1.234"),
    (pl.Decimal(10, 2), "123456789.00"),
    (pl.Boolean, "maybe"),
    (pl.Date, "2023-02-29"),
    (pl.Date, "2024-01-01T10:00"),
    (pl.Time, "10:30+01:00"),
    (MICRO, "2024-01-01T10:00:00.0000001"),
    (MICRO, "2024-01-01T10:00:00+00:00"),
    (MILLI, "2024-01-01T10:00:00.000001"),
    (ZONED, "2024-01-01T10:00:00"),
    (pl.List(pl.Int64), "[1]"),
]


@pytest.mark.parametrize(("dtype", "text", "stored"), ACCEPTED)
def test_reads_a_typed_value_as_the_column_type(
    dtype: pl.DataType | type[pl.DataType], text: str, stored: object
) -> None:
    """A value that fits is stored as typed."""
    found = read_value(pl.Series([], dtype=dtype).dtype, text)
    assert found.dtype == dtype
    assert found.item() == stored


@pytest.mark.parametrize(("dtype", "text"), REFUSED)
def test_refuses_a_value_that_would_change(
    dtype: pl.DataType | type[pl.DataType], text: str
) -> None:
    """Nothing is rounded, cut or guessed."""
    with pytest.raises(OperationFailedError) as raised:
        _ = read_value(pl.Series([], dtype=dtype).dtype, text)
    assert raised.value.error.code is ErrorCode.INVALID_PARAMETERS


TABLE = pl.DataFrame({"*": [1, 2, 3], "n": [4, None, 6], "s": ["a", "b", None]})


@dataclass(frozen=True)
class Typed:
    """What the user typed, and where."""

    column: str
    row_id: int
    value: str | None


def edit_request(
    engine: Engine, dataset_id: str, typed: Typed, version: int = 1
) -> OperationRequest:
    """Ask for a preview of one edit."""
    request = engine.request("clean.edit_cell", asdict(typed), dataset_id, version)
    return request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})


def committing(
    request: OperationRequest, previewed: OperationResult
) -> OperationRequest:
    """Turn a preview into the request that approves it."""
    changes = {
        "execution_mode": ExecutionMode.COMMIT,
        "preview_id": previewed.preview_id,
    }
    return request.model_copy(update=changes)


def edit(engine: Engine, dataset_id: str, typed: Typed, version: int = 1) -> None:
    """Preview and commit an edit that must succeed."""
    request = edit_request(engine, dataset_id, typed, version)
    previewed = engine.interconnect.submit(request)
    assert previewed.error is None
    result = engine.interconnect.submit(committing(request, previewed))
    assert result.output_version == version + 1


def cells(engine: Engine, dataset_id: str, version: int) -> list[list[JsonValue]]:
    """Read every row of a version."""
    request = engine.request("dataset.read_page", {}, dataset_id, version)
    data = engine.interconnect.submit(request).data
    assert data is not None
    rows = data["rows"]
    assert isinstance(rows, list)
    return [row for row in rows if isinstance(row, list)]


def test_edits_only_the_named_row(engine: Engine, tmp_path: Path) -> None:
    """A column named like a pattern changes alone, and keeps its type."""
    dataset_id = engine.load_table(tmp_path, TABLE)
    edit(engine, dataset_id, Typed("*", 1, "9"))
    assert cells(engine, dataset_id, 2) == [[1, 4, "a"], [9, None, "b"], [3, 6, None]]
    page = engine.interconnect.submit(
        engine.request("dataset.read_page", {}, dataset_id, 2)
    )
    assert page.data is not None
    assert page.data["columns"] == [
        {"name": "*", "dtype": "Int64"},
        {"name": "n", "dtype": "Int64"},
        {"name": "s", "dtype": "String"},
    ]


@pytest.mark.parametrize(("column", "row_id"), [("*", 0), ("s", 0)])
def test_null_blanks_the_cell(
    engine: Engine, tmp_path: Path, column: str, row_id: int
) -> None:
    """A missing value stores a blank."""
    dataset_id = engine.load_table(tmp_path, TABLE)
    edit(engine, dataset_id, Typed(column, row_id, None))
    assert cells(engine, dataset_id, 2)[row_id][TABLE.columns.index(column)] is None


@pytest.mark.parametrize(
    ("typed", "code"),
    [
        (Typed("*", 0, "1"), ErrorCode.INVALID_PARAMETERS),
        (Typed("n", 1, None), ErrorCode.INVALID_PARAMETERS),
        (Typed("*", 99, "1"), ErrorCode.ROW_NOT_FOUND),
        (Typed("missing", 0, "1"), ErrorCode.COLUMN_NOT_FOUND),
    ],
)
def test_refuses_an_edit_that_changes_nothing_or_nowhere(
    engine: Engine, tmp_path: Path, typed: Typed, code: ErrorCode
) -> None:
    """No version is made for an edit that cannot happen."""
    dataset_id = engine.load_table(tmp_path, TABLE)
    request = edit_request(engine, dataset_id, typed)
    assert error_code(engine.interconnect.submit(request)) is code


def test_refuses_a_stale_version(engine: Engine, tmp_path: Path) -> None:
    """An edit of an old version does not overwrite a newer one."""
    dataset_id = engine.load_table(tmp_path, TABLE)
    edit(engine, dataset_id, Typed("*", 0, "7"))
    request = edit_request(engine, dataset_id, Typed("*", 0, "8"))
    assert error_code(engine.interconnect.submit(request)) is ErrorCode.STALE_VERSION


def test_undo_restores_the_old_value(engine: Engine, tmp_path: Path) -> None:
    """Undo returns to the version before the edit."""
    dataset_id = engine.load_table(tmp_path, TABLE)
    edit(engine, dataset_id, Typed("*", 0, "7"))
    undo = engine.request("dataset.undo", {}, dataset_id, 2)
    assert engine.interconnect.submit(undo).output_version == 1
    assert cells(engine, dataset_id, 1)[0][0] == 1


def test_ai_cannot_commit(engine: Engine, tmp_path: Path) -> None:
    """Only the interface may save an edit."""
    dataset_id = engine.load_table(tmp_path, TABLE)
    request = edit_request(engine, dataset_id, Typed("*", 0, "7"))
    previewed = engine.interconnect.submit(request)
    asked = committing(request, previewed)
    assert engine.refusal_for_ai(asked) is ErrorCode.APPROVAL_REQUIRED


TYPED = pl.DataFrame({
    "int": pl.Series([1], dtype=pl.UInt8),
    "short": pl.Series([1.0], dtype=pl.Float32),
    "money": pl.Series([Decimal("1.00")], dtype=pl.Decimal(10, 2)),
    "text": ["a"],
    "kind": pl.Series(["a"], dtype=pl.Categorical),
    "choice": pl.Series(["a"], dtype=CHOICE),
    "ok": [True],
    "day": [date(2024, 1, 1)],
    "clock": [time(1, 0)],
    "moment": pl.Series([datetime.fromisoformat("2024-01-01")], dtype=MILLI),
    "zoned": pl.Series([datetime(2024, 1, 1, tzinfo=UTC)], dtype=ZONED),
})


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("int", "2"),
        ("short", "0.1"),
        ("money", "2.50"),
        ("text", "b"),
        ("kind", "new"),
        ("choice", "b"),
        ("ok", "no"),
        ("day", "2024-02-01"),
        ("clock", "02:00:00"),
        ("moment", "2024-01-02T00:00:00.001"),
        ("zoned", "2024-01-02T00:00:00+00:00"),
    ],
)
def test_an_edit_never_changes_the_column_type(
    engine: Engine, tmp_path: Path, column: str, value: str
) -> None:
    """Every editable type stays what it was."""
    dataset_id = engine.load_table(tmp_path, TYPED)
    before = engine.page(dataset_id).columns
    edit(engine, dataset_id, Typed(column, 0, value))
    request = engine.request("dataset.read_page", {}, dataset_id, 2)
    after = engine.interconnect.submit(request).data
    assert after is not None
    assert after["columns"] == [item.model_dump() for item in before]


def test_refuses_to_blank_a_type_that_cannot_be_edited(
    engine: Engine, tmp_path: Path
) -> None:
    """A list cell stays as it is."""
    dataset_id = engine.load_table(tmp_path, pl.DataFrame({"many": [[1, 2]]}))
    request = edit_request(engine, dataset_id, Typed("many", 0, None))
    result = engine.interconnect.submit(request)
    assert error_code(result) is ErrorCode.INVALID_PARAMETERS


def nanosecond_times() -> pl.DataFrame:
    """Two rows, one holding nanoseconds."""
    stamps = pl.Series("at", [36_000_123_456_789, 36_000_123_456_000], dtype=pl.Int64)
    return pl.DataFrame([
        pl.Series(ROW_ID, [0, 1], dtype=pl.Int64),
        stamps.cast(pl.Time).alias("time"),
        stamps.cast(pl.Datetime("ns")).alias("stamp"),
    ])


@pytest.mark.parametrize(
    ("column", "value"),
    [("time", "11:00:00.123456"), ("stamp", "1970-01-01T11:00:00.123456")],
)
def test_nanoseconds_are_never_dropped(column: str, value: str) -> None:
    """An edit never loses digits that cannot be typed."""
    parameters = EditCellParameters(column=column, row_id=0, value=value)
    with pytest.raises(OperationFailedError, match="nanoseconds"):
        _ = edit_cell(nanosecond_times().lazy(), parameters)


@pytest.mark.parametrize(("row_id", "value"), [(0, None), (1, "11:00:00")])
def test_a_time_without_loss_is_still_editable(row_id: int, value: str | None) -> None:
    """Blanking, or editing a whole value, is allowed."""
    parameters = EditCellParameters(column="time", row_id=row_id, value=value)
    _ = edit_cell(nanosecond_times().lazy(), parameters)
