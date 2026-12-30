"""Cleaning reports what it changes and never loses a value silently."""

from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal

import polars as pl
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from dataworkbench.changes import ChangeData
from dataworkbench.contracts import ErrorCode, ExecutionMode, OperationResult
from dataworkbench.operations.clean import (
    RemoveDuplicatesParameters,
    remove_duplicates,
)
from dataworkbench.storage import ROW_ID
from tests.engine import Engine, error_code

LARGE = 2**53 + 1
TABLE = pl.DataFrame(
    {
        "n": [1, None, 4, 4],
        "large": [LARGE, None, 2, 2],
        "small": pl.Series([1, None, 2, 2], dtype=pl.Int8),
        "f": [1.0, None, float("nan"), 2.0],
        "endless": [float("inf"), None, 1.0, 1.0],
        "money": pl.Series(
            [Decimal("1.10"), None, Decimal("2.00"), Decimal("2.00")],
            dtype=pl.Decimal(10, 2),
        ),
        "s": ["b", None, "a", "a"],
        "kind": pl.Series(["b", None, "a", "a"], dtype=pl.Categorical),
        "ok": [True, None, False, False],
        "d": [date(2024, 1, 1), None, date(2024, 1, 3), date(2024, 1, 3)],
        "tz": [datetime(2024, 1, 1, tzinfo=UTC), None, None, None],
        "blank": pl.Series([None] * 4, dtype=pl.Int64),
        "*": [None, 1, None, None],
    },
    strict=False,
)


def submit(
    engine: Engine, frame: pl.DataFrame, name: str, parameters: Mapping[str, JsonValue]
) -> OperationResult:
    """Import a table and preview a change to it."""
    source = engine.root / "table.parquet"
    frame.write_parquet(source)
    request = engine.request(f"clean.{name}", parameters, engine.load_id(source), 1)
    return engine.interconnect.submit(
        request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    )


def output(engine: Engine, result: OperationResult) -> pl.DataFrame:
    """Read what a preview would commit."""
    assert result.error is None
    assert result.preview_id is not None
    return pl.read_parquet(engine.storage.preview_path(result.preview_id))


def summary(result: OperationResult) -> ChangeData:
    """Return what the user is asked to approve."""
    return ChangeData.model_validate(result.data)


@pytest.mark.parametrize(
    ("column", "fill", "expected"),
    [
        ("n", {"method": "value", "value": 7}, 7),
        ("n", {"method": "value", "value": 7.0}, 7),
        ("n", {"method": "value", "value": "7"}, 7),
        ("n", {"method": "mean"}, 3),
        ("n", {"method": "most_common"}, 4),
        ("n", {"method": "previous"}, 1),
        ("n", {"method": "next"}, 4),
        ("large", {"method": "value", "value": str(LARGE)}, LARGE),
        ("f", {"method": "median"}, 1.5),
        ("money", {"method": "value", "value": "0.10"}, Decimal("0.10")),
        ("s", {"method": "value", "value": "new"}, "new"),
        ("kind", {"method": "value", "value": "new"}, "new"),
        ("s", {"method": "most_common"}, "a"),
        ("ok", {"method": "value", "value": True}, True),
        ("d", {"method": "value", "value": "2024-02-01"}, date(2024, 2, 1)),
        (
            "tz",
            {"method": "value", "value": "2024-02-01T01:00:00+01:00"},
            datetime(2024, 2, 1, tzinfo=UTC),
        ),
    ],
)
def test_a_fill_keeps_the_column_type_and_other_cells(
    engine: Engine, column: str, fill: dict[str, JsonValue], expected: object
) -> None:
    """Only blanks change, and only in the chosen column."""
    result = submit(engine, TABLE, "fill_blanks", {"column": column} | fill)
    found = output(engine, result).drop(ROW_ID)
    assert found.get_column(column).to_list()[1] == expected
    assert found.schema == TABLE.schema
    kept = TABLE.get_column(column).is_not_null()
    assert found.filter(kept).equals(TABLE.filter(kept))
    assert found.drop(column).equals(TABLE.drop(column))
    assert result.warnings == [] or column == "tz"


def test_the_preview_shows_affected_rows(engine: Engine) -> None:
    """Counts and samples describe exactly what the user approves."""
    fill: dict[str, JsonValue] = {"column": "*", "method": "previous"}
    result = submit(engine, TABLE, "fill_blanks", fill)
    found = summary(result)
    assert (found.rows_before, found.rows_after, found.affected_rows) == (4, 4, 2)
    assert found.sample_columns == ["*"]
    samples = [(row.row_id, row.before, row.after) for row in found.sample]
    assert samples == [(2, [None], [1]), (3, [None], [1])]
    assert result.warnings == ["1 cells stay blank."]


def test_a_fraction_widens_an_integer_column_with_a_warning(engine: Engine) -> None:
    """The type change is announced."""
    fill: dict[str, JsonValue] = {"column": "n", "method": "value", "value": 0.5}
    result = submit(engine, TABLE, "fill_blanks", fill)
    assert output(engine, result).get_column("n").to_list() == [1.0, 0.5, 4.0, 4.0]
    assert "Float64" in result.warnings[0]


@pytest.mark.parametrize(
    ("column", "fill", "code"),
    [
        ("n", {"method": "value"}, ErrorCode.INVALID_PARAMETERS),
        ("n", {"method": "mean", "value": 1}, ErrorCode.INVALID_PARAMETERS),
        ("n", {"method": "value", "value": "x"}, ErrorCode.INVALID_PARAMETERS),
        ("n", {"method": "value", "value": "nan"}, ErrorCode.INVALID_PARAMETERS),
        ("large", {"method": "value", "value": 0.5}, ErrorCode.INVALID_PARAMETERS),
        ("small", {"method": "value", "value": 1000}, ErrorCode.CHANGE_FAILED),
        ("money", {"method": "value", "value": "0.129"}, ErrorCode.INVALID_PARAMETERS),
        ("s", {"method": "mean"}, ErrorCode.INVALID_PARAMETERS),
        ("endless", {"method": "mean"}, ErrorCode.INVALID_PARAMETERS),
        ("blank", {"method": "median"}, ErrorCode.INVALID_PARAMETERS),
        ("missing", {"method": "previous"}, ErrorCode.COLUMN_NOT_FOUND),
        ("__row_id", {"method": "previous"}, ErrorCode.COLUMN_NOT_FOUND),
    ],
)
def test_a_fill_that_would_be_wrong_is_refused(
    engine: Engine, column: str, fill: dict[str, JsonValue], code: ErrorCode
) -> None:
    """Values are never rounded or changed to make a fill fit."""
    result = submit(engine, TABLE, "fill_blanks", {"column": column} | fill)
    assert error_code(result) is code
    assert len(engine.published()) == 1


@pytest.mark.parametrize(
    ("parameters", "kept"),
    [
        ({}, [0, 1, 2]),
        ({"keep": "last"}, [0, 1, 3]),
        ({"columns": ["*"]}, [0, 1]),
        ({"columns": ["*"], "keep": "last"}, [1, 3]),
        ({"columns": ["f", "n"]}, [0, 1, 2, 3]),
    ],
)
def test_duplicates_are_removed_in_file_order(
    engine: Engine, parameters: dict[str, JsonValue], kept: list[int]
) -> None:
    """Blanks and NaN equal themselves, and row identifiers do not count."""
    table = TABLE.with_columns(f=pl.Series([1.0, None, float("nan"), float("nan")]))
    expected = kept
    if "f" in str(parameters.get("columns")):
        expected = [0, 1, 2]
    result = submit(engine, table, "remove_duplicates", parameters)
    assert output(engine, result).get_column(ROW_ID).to_list() == expected
    found = summary(result)
    assert found.affected_rows == found.rows_before - found.rows_after
    assert all(row.after is None for row in found.sample)


def test_duplicate_columns_must_exist_and_differ(engine: Engine) -> None:
    """Both mistakes are reported before anything is computed."""
    unknown: dict[str, JsonValue] = {"columns": ["missing"]}
    repeated: dict[str, JsonValue] = {"columns": ["n", "n"]}
    result = submit(engine, TABLE, "remove_duplicates", unknown)
    assert error_code(result) is ErrorCode.COLUMN_NOT_FOUND
    result = submit(engine, TABLE, "remove_duplicates", repeated)
    assert error_code(result) is ErrorCode.INVALID_PARAMETERS


@given(st.lists(st.tuples(st.integers(0, 3), st.none() | st.integers(0, 1))))
def test_duplicates_agree_with_a_plain_implementation(
    rows: list[tuple[int, int | None]],
) -> None:
    """The kept rows are the first of each distinct value."""
    schema = {"a": pl.Int64, "b": pl.Int64}
    frame = pl.DataFrame(rows, schema=schema, orient="row").with_row_index(ROW_ID)
    found = remove_duplicates(frame.lazy(), RemoveDuplicatesParameters())
    kept = found.frame.collect().drop(ROW_ID).rows()
    assert kept == list(dict.fromkeys(rows))
    assert len(found.affected) == len(rows) - len(kept)


@pytest.mark.parametrize(
    ("values", "target", "expected"),
    [
        (["1", " 2 ", None], "integer", [1, 2, None]),
        (["1.5", "2", None], "number", [1.5, 2.0, None]),
        (["Yes", "0", "TRUE"], "boolean", [True, False, True]),
        ([1, 0, None], "boolean", [True, False, None]),
        ([1, 2], "number", [1.0, 2.0]),
        ([1, 2], "text", ["1", "2"]),
        ([1.0, 2.0], "integer", [1, 2]),
        ([1.5], "text", ["1.5"]),
        ([Decimal("2.0")], "integer", [2]),
        ([True, None], "integer", [1, None]),
        ([True], "text", ["true"]),
        ([date(2024, 1, 2)], "text", ["2024-01-02"]),
        ([date(2024, 1, 2)], "datetime", [datetime.fromisoformat("2024-01-02")]),
        (["2024-01-02"], "date", [date(2024, 1, 2)]),
        (
            ["2024-01-02T03:04:05", "2024-01-02 03:04:05"],
            "datetime",
            [datetime.fromisoformat("2024-01-02T03:04:05")] * 2,
        ),
    ],
)
def test_types_change_when_every_value_fits(
    engine: Engine, values: list[object], target: str, expected: list[object]
) -> None:
    """Blanks stay blank and are not counted as changed."""
    table = pl.DataFrame({"*": values})
    result = submit(engine, table, "change_type", {"column": "*", "target": target})
    assert output(engine, result).get_column("*").to_list() == expected
    assert summary(result).affected_rows == sum(value is not None for value in values)
    assert result.warnings == []


@pytest.mark.parametrize(
    ("values", "target"),
    [
        (["1", "x"], "integer"),
        (["1", "1.5"], "integer"),
        (["1", "maybe"], "boolean"),
        ([1, 2], "boolean"),
        ([1, LARGE], "number"),
        ([1.0, 2.5], "integer"),
        ([1.0, float("nan")], "integer"),
        ([1.0, 1e19], "integer"),
        ([Decimal("1.0"), Decimal("12345678901234567.5")], "integer"),
        (["2024-01-01", "2024-13-01"], "date"),
    ],
)
def test_a_value_that_does_not_fit_stops_the_change(
    engine: Engine, values: list[object], target: str
) -> None:
    """Blanking needs an explicit choice, and lost cells are shown first."""
    table = pl.DataFrame({"a": values})
    change: dict[str, JsonValue] = {"column": "a", "target": target}
    refused = submit(engine, table, "change_type", change)
    assert error_code(refused) is ErrorCode.CONVERSION_FAILED
    assert refused.error is not None
    assert refused.error.message.startswith("1 cells")
    allowed = submit(engine, table, "change_type", change | {"on_error": "blank"})
    assert output(engine, allowed).get_column("a").is_null().to_list() == [False, True]
    assert summary(allowed).sample[0].row_id == 1
    assert allowed.warnings == ["1 cells do not fit and become blank."]


def test_dates_can_be_read_in_a_given_format(engine: Engine) -> None:
    """Day-first dates are ambiguous, so the format is explicit."""
    table = pl.DataFrame({"a": ["03/01/2024"]})
    change: dict[str, JsonValue] = {"column": "a", "target": "date"}
    parsed = submit(engine, table, "change_type", change | {"date_format": "%d/%m/%Y"})
    assert output(engine, parsed).get_column("a").to_list() == [date(2024, 1, 3)]
    broken = submit(engine, table, "change_type", change | {"date_format": "%H"})
    assert error_code(broken) is ErrorCode.CHANGE_FAILED


def test_dropping_the_time_of_day_is_announced(engine: Engine) -> None:
    """Every cell converts, but each one loses information."""
    table = pl.DataFrame({"a": [datetime.fromisoformat("2024-01-02T03:04")]})
    change: dict[str, JsonValue] = {"column": "a", "target": "date"}
    result = submit(engine, table, "change_type", change)
    assert output(engine, result).get_column("a").to_list() == [date(2024, 1, 2)]
    assert result.warnings == ["The time of day is removed."]


@pytest.mark.parametrize(
    "change",
    [
        {"column": "d", "target": "number"},
        {"column": "n", "target": "integer"},
        {"column": "n", "target": "text", "date_format": "%Y"},
    ],
)
def test_meaningless_conversions_are_refused(
    engine: Engine, change: dict[str, JsonValue]
) -> None:
    """The message names the column's type instead of blanking everything."""
    result = submit(engine, TABLE, "change_type", change)
    assert error_code(result) is ErrorCode.INVALID_PARAMETERS
