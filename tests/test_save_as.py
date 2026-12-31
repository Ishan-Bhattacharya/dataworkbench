"""A saved copy is a dataset of its own with exactly the rows shown."""

from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal
from pydantic import JsonValue
from sqlalchemy import create_engine, text

from dataworkbench.contracts import (
    ErrorCode,
    ExecutionMode,
    OperationResult,
)
from dataworkbench.storage import ROW_ID
from tests.engine import Engine, error_code

ROWS = 50_000
TABLE = pl.DataFrame({
    "*": [row * 7919 % 1000 for row in range(ROWS)],
    "id": range(ROWS),
    "exact": [0.1 + row for row in range(ROWS)],
    "city": [["Pune", "Delhi", None][row % 3] for row in range(ROWS)],
})
RULES: list[JsonValue] = [{"operator": "eq", "column": "city", "value": "Delhi"}]
DOWN: list[JsonValue] = [{"column": "*", "descending": True}]


@pytest.fixture
def table(engine: Engine, tmp_path: Path) -> str:
    """Import the example table, called table.parquet."""
    dataset = engine.load_table(tmp_path, TABLE)
    assert names(engine) == ["table.parquet"]
    return dataset


def save(engine: Engine, dataset: str, **parameters: JsonValue) -> OperationResult:
    """Request a copy."""
    request = engine.request("dataset.save_as", parameters, dataset, 1)
    return engine.interconnect.submit(request)


def saved(engine: Engine, dataset: str, **parameters: JsonValue) -> str:
    """Save a copy that must succeed and return its dataset."""
    result = save(engine, dataset, **parameters)
    assert result.error is None
    assert result.dataset_id is not None
    return result.dataset_id


def stored(engine: Engine, dataset: str) -> pl.DataFrame:
    """Load the file of the first version."""
    return pl.read_parquet(engine.storage.version_path(dataset, 1))


def names(engine: Engine) -> list[str]:
    """List the names of the datasets."""
    return [dataset.name for dataset in engine.metadata.datasets()]


def test_the_copy_has_the_rows_shown_in_their_order(engine: Engine, table: str) -> None:
    """Values stay exact and rows are numbered anew."""
    copy = saved(engine, table, name=" Delhi ", filters=RULES, sort=DOWN)
    found = stored(engine, copy)
    expected = TABLE.filter(pl.col("city") == "Delhi").sort(
        pl.col("^\\*$"), pl.col("id"), descending=[True, False]
    )
    assert_frame_equal(found.drop(ROW_ID), expected, check_exact=True)
    assert found[ROW_ID].to_list() == list(range(len(expected)))
    [original, listed] = engine.metadata.datasets()
    assert (original.name, original.row_count) == ("table.parquet", ROWS)
    assert (listed.name, listed.row_count) == ("Delhi", len(expected))
    assert (listed.current_version, listed.can_undo, listed.can_redo) == (
        1,
        False,
        False,
    )


def test_the_copy_and_the_original_change_apart(engine: Engine, table: str) -> None:
    """Cleaning one leaves the other at its version."""
    copy = saved(engine, table, name="Copy")
    fill: dict[str, JsonValue] = {"column": "city", "method": "value", "value": "x"}
    request = engine.request("clean.fill_blanks", fill, copy, 1)
    preview = engine.interconnect.submit(
        request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    )
    update = {
        "execution_mode": ExecutionMode.COMMIT,
        "preview_id": preview.preview_id,
    }
    assert engine.interconnect.submit(request.model_copy(update=update)).error is None
    versions = [found.current_version for found in engine.metadata.datasets()]
    assert versions == [1, 2]
    assert stored(engine, table)["city"].null_count() > 0


def test_the_origin_is_recorded(engine: Engine, table: str) -> None:
    """A copy can be traced to a version, its filters and its order."""
    copy = saved(engine, table, name="Copy", filters=RULES, sort=DOWN)
    database = create_engine(f"sqlite:///{engine.storage.metadata_path}")
    query = text("SELECT * FROM dataset_origin")
    with database.connect() as connection:
        rows = [tuple(row) for row in connection.execute(query)]
    database.dispose()
    assert rows == [(copy, table, 1)]
    [entry] = engine.metadata.history(copy).versions
    assert entry.operation_id == "dataset.save_as"
    assert entry.parameters == {"name": "Copy", "filters": RULES, "sort": DOWN}


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"name": "  "}, ErrorCode.INVALID_PARAMETERS),
        ({"name": "table.parquet"}, ErrorCode.DATASET_NAME_TAKEN),
        ({"sort": [{"column": "gone"}]}, ErrorCode.COLUMN_NOT_FOUND),
        (
            {"filters": [{"operator": "eq", "column": "id", "value": "x"}]},
            ErrorCode.INVALID_FILTER,
        ),
        (
            {"filters": [{"operator": "lt", "column": "id", "value": 0}]},
            ErrorCode.COPY_REFUSED,
        ),
    ],
)
def test_a_refused_copy_leaves_nothing(
    engine: Engine, table: str, changes: dict[str, JsonValue], code: ErrorCode
) -> None:
    """Neither files nor a dataset remain."""
    wanted: dict[str, JsonValue] = {"name": "Copy", **changes}
    assert error_code(save(engine, table, **wanted)) is code
    assert [path.name for path in engine.published()] == [table]
    assert names(engine) == ["table.parquet"]


def allow(name: str) -> None:
    """Find every name free, as it was when the copy started."""
    assert name


def test_a_name_taken_meanwhile_is_refused(
    engine: Engine, table: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The name is checked again when the copy is recorded."""
    monkeypatch.setattr(engine.metadata, "require_free_name", allow)
    result = save(engine, table, name="table.parquet")
    assert error_code(result) is ErrorCode.DATASET_NAME_TAKEN
    assert [path.name for path in engine.published()] == [table]


def test_files_with_one_name_can_still_be_imported(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """Only a name that the user types has to be new."""
    assert engine.load_id(tmp_path / "table.parquet") != table
    assert names(engine) == ["table.parquet"] * 2
    taken = save(engine, table, name="table.parquet")
    assert error_code(taken) is ErrorCode.DATASET_NAME_TAKEN


def test_only_the_user_saves_copies(engine: Engine, table: str) -> None:
    """The AI must not fill the workspace."""
    request = engine.request("dataset.save_as", {"name": "Copy"}, table, 1)
    assert engine.refusal_for_ai(request) is ErrorCode.APPROVAL_REQUIRED
