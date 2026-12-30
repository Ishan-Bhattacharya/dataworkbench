"""Changes are previewed, approved and undone without losing any version."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import JsonValue
from sqlalchemy import create_engine, text

from dataworkbench.contracts import (
    ErrorCode,
    ExecutionMode,
    OperationRequest,
    OperationResult,
    RequestSource,
)
from dataworkbench.metadata import MIGRATIONS, History, MetadataStore
from dataworkbench.operations.list_datasets import DatasetList
from dataworkbench.operations.read_page import PageData
from tests.engine import Engine, error_code, open_engine

FILL: dict[str, JsonValue] = {"column": "a", "method": "value", "value": 9}


@pytest.fixture
def dataset(engine: Engine, tmp_path: Path) -> str:
    """Import three rows with one blank."""
    source = tmp_path / "a.csv"
    _ = source.write_text("a,b\n1,x\n,y\n3,z\n")
    return engine.load_id(source)


def preview(engine: Engine, dataset: str, version: int = 1) -> OperationRequest:
    """Preview the example change and return the request that would commit it."""
    request = engine.request("clean.fill_blanks", FILL, dataset, version)
    result = engine.interconnect.submit(
        request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    )
    assert result.error is None
    assert result.output_version is None
    return request.model_copy(
        update={
            "execution_mode": ExecutionMode.COMMIT,
            "preview_id": result.preview_id,
        }
    )


def move(engine: Engine, action: str, dataset: str, version: int) -> OperationResult:
    """Undo or redo from a version."""
    request = engine.request(f"dataset.{action}", {}, dataset, version)
    return engine.interconnect.submit(request)


def history(engine: Engine, dataset: str) -> History:
    """List the versions."""
    result = move(engine, "history", dataset, 1)
    return History.model_validate(result.data)


def column(engine: Engine, dataset: str, version: int) -> list[JsonValue]:
    """Read the example column, checking that rows keep their identifiers."""
    request = engine.request("dataset.read_page", {}, dataset, version)
    page = PageData.model_validate(engine.interconnect.submit(request).data)
    assert page.row_ids == [0, 1, 2]
    return [row[0] for row in page.rows]


def test_a_preview_changes_nothing_until_it_is_committed(
    engine: Engine, dataset: str
) -> None:
    """The first version stays as imported even after the commit."""
    approved = preview(engine, dataset)
    assert history(engine, dataset).current_version == 1
    assert len(history(engine, dataset).versions) == 1
    result = engine.interconnect.submit(approved)
    assert result.output_version == 2
    assert column(engine, dataset, 1) == [1, None, 3]
    assert column(engine, dataset, 2) == [1, 9, 3]
    assert len(engine.published()) == 1


def test_history_says_how_each_version_was_made(engine: Engine, dataset: str) -> None:
    """The operation and its parameters are kept."""
    _ = engine.interconnect.submit(preview(engine, dataset))
    found = history(engine, dataset)
    assert found.current_version == 2
    assert [entry.operation_id for entry in found.versions] == [
        "dataset.import",
        "clean.fill_blanks",
    ]
    last = found.versions[1]
    assert (last.parent, last.parameters, last.source) == (1, FILL, "gui")
    assert last.created_at.utcoffset() is not None


def test_undo_and_redo_move_between_versions(engine: Engine, dataset: str) -> None:
    """Both ends of the history are reported rather than ignored."""
    _ = engine.interconnect.submit(preview(engine, dataset))
    _ = engine.interconnect.submit(preview(engine, dataset, 2))
    assert move(engine, "undo", dataset, 3).output_version == 2
    assert move(engine, "undo", dataset, 2).output_version == 1
    ends = error_code(move(engine, "undo", dataset, 1))
    assert ends is ErrorCode.NO_VERSION_TO_RESTORE
    assert move(engine, "redo", dataset, 1).output_version == 2
    assert move(engine, "redo", dataset, 2).output_version == 3
    ends = error_code(move(engine, "redo", dataset, 3))
    assert ends is ErrorCode.NO_VERSION_TO_RESTORE


def test_a_change_after_an_undo_starts_a_new_branch(
    engine: Engine, dataset: str
) -> None:
    """The undone version keeps its number and data; redo follows the new one."""
    _ = engine.interconnect.submit(preview(engine, dataset))
    _ = move(engine, "undo", dataset, 2)
    assert engine.interconnect.submit(preview(engine, dataset)).output_version == 3
    assert [entry.parent for entry in history(engine, dataset).versions] == [None, 1, 1]
    assert column(engine, dataset, 2) == [1, 9, 3]
    _ = move(engine, "undo", dataset, 3)
    assert move(engine, "redo", dataset, 1).output_version == 3


def test_an_outdated_version_cannot_be_changed(engine: Engine, dataset: str) -> None:
    """Previewing, undoing and committing all check the current version."""
    _ = engine.interconnect.submit(preview(engine, dataset))
    request = engine.request("clean.fill_blanks", FILL, dataset, 1)
    late = request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    assert error_code(engine.interconnect.submit(late)) is ErrorCode.STALE_VERSION
    assert error_code(move(engine, "undo", dataset, 1)) is ErrorCode.STALE_VERSION
    approved = preview(engine, dataset, 2)
    _ = move(engine, "undo", dataset, 2)
    assert error_code(engine.interconnect.submit(approved)) is ErrorCode.STALE_VERSION
    assert history(engine, dataset).current_version == 1
    assert len(engine.published()) == 1


def test_only_the_first_of_two_commits_wins(engine: Engine, dataset: str) -> None:
    """Two engines on one workspace cannot both build on the same version."""
    other = open_engine(engine.root)
    first, second = preview(engine, dataset), preview(other, dataset)
    assert engine.interconnect.submit(first).output_version == 2
    assert error_code(other.interconnect.submit(second)) is ErrorCode.STALE_VERSION
    other.close()
    assert len(history(engine, dataset).versions) == 2


def test_only_the_user_can_change_the_dataset(engine: Engine, dataset: str) -> None:
    """The copilot may preview a change but not approve, undo or redo one."""
    approved = preview(engine, dataset)
    copilot = {"source": RequestSource.AI}
    requests = [
        approved.model_copy(update=copilot),
        engine.request("dataset.undo", {}, dataset, 1).model_copy(update=copilot),
        engine.request("dataset.redo", {}, dataset, 1).model_copy(update=copilot),
    ]
    codes = [error_code(engine.interconnect.submit(item)) for item in requests]
    assert codes == [ErrorCode.APPROVAL_REQUIRED] * 3
    suggestion = approved.model_copy(
        update=copilot | {"execution_mode": ExecutionMode.PREVIEW, "preview_id": None}
    )
    preview_id = engine.interconnect.submit(suggestion).preview_id
    accepted = approved.model_copy(update={"preview_id": preview_id})
    assert engine.interconnect.submit(accepted).output_version == 2
    assert history(engine, dataset).versions[1].source is RequestSource.AI


def test_a_commit_must_match_its_preview(engine: Engine, dataset: str) -> None:
    """What was approved is exactly what is applied, and only once."""
    approved = preview(engine, dataset)
    altered = approved.model_copy(update={"parameters": FILL | {"value": 8}})
    submit = engine.interconnect.submit
    assert error_code(submit(altered)) is ErrorCode.PREVIEW_MISMATCH
    replaced = preview(engine, dataset)
    assert error_code(submit(approved)) is ErrorCode.PREVIEW_NOT_FOUND
    assert submit(replaced).output_version == 2
    assert error_code(submit(replaced)) is ErrorCode.PREVIEW_NOT_FOUND


def test_a_discarded_preview_is_deleted(engine: Engine, dataset: str) -> None:
    """Neither the file nor the approval survives."""
    approved = preview(engine, dataset)
    assert len(engine.published()) == 2
    dropped = approved.model_copy(update={"execution_mode": ExecutionMode.DISCARD})
    assert engine.interconnect.submit(dropped).error is None
    assert len(engine.published()) == 1
    result = engine.interconnect.submit(approved)
    assert error_code(result) is ErrorCode.PREVIEW_NOT_FOUND


def test_modes_only_apply_to_changes(engine: Engine, dataset: str) -> None:
    """A change never runs unseen, and a read has nothing to preview."""
    change = engine.request("clean.fill_blanks", FILL, dataset, 1)
    read = engine.request("dataset.read_page", {}, dataset, 1).model_copy(
        update={"execution_mode": ExecutionMode.PREVIEW}
    )
    for request in (change, read):
        result = engine.interconnect.submit(request)
        assert error_code(result) is ErrorCode.INVALID_MODE


@pytest.mark.parametrize("failing", ["storage", "metadata"])
def test_a_failed_commit_keeps_the_previous_version(
    engine: Engine, dataset: str, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    """Files and metadata agree again, and the next commit succeeds."""
    approved = preview(engine, dataset)
    publish = engine.storage.publish_version

    def fail(preview_id: str, dataset_id: str, number: int) -> None:
        if failing == "metadata":
            publish(preview_id, dataset_id, number)
        message = "disk full"
        raise OSError(message)

    with monkeypatch.context() as patched:
        patched.setattr(engine.storage, "publish_version", fail)
        result = engine.interconnect.submit(approved)
    assert error_code(result) is ErrorCode.INTERNAL
    assert history(engine, dataset).current_version == 1
    assert len(history(engine, dataset).versions) == 1
    assert engine.interconnect.submit(preview(engine, dataset)).output_version == 2
    assert column(engine, dataset, 2) == [1, 9, 3]


def test_versions_survive_a_restart_but_previews_do_not(
    engine: Engine, dataset: str
) -> None:
    """An approval cannot outlive the engine that computed it."""
    _ = engine.interconnect.submit(preview(engine, dataset))
    approved = preview(engine, dataset, 2)
    engine.close()
    assert len(engine.published()) == 1
    reopened = open_engine(engine.root)
    assert column(reopened, dataset, 2) == [1, 9, 3]
    result = reopened.interconnect.submit(approved)
    assert error_code(result) is ErrorCode.PREVIEW_NOT_FOUND
    assert move(reopened, "undo", dataset, 2).output_version == 1
    reopened.close()


def test_datasets_are_listed_at_their_current_version(
    engine: Engine, dataset: str
) -> None:
    """The list says whether undo and redo would do anything."""

    def listed() -> list[tuple[str, int, bool, bool]]:
        result = engine.interconnect.submit(engine.request("dataset.list", {}))
        found = DatasetList.model_validate(result.data).datasets
        assert [(item.dataset_id, item.row_count) for item in found] == [(dataset, 3)]
        return [
            (item.name, item.current_version, item.can_undo, item.can_redo)
            for item in found
        ]

    assert listed() == [("a.csv", 1, False, False)]
    _ = engine.interconnect.submit(preview(engine, dataset))
    assert listed() == [("a.csv", 2, True, False)]
    _ = move(engine, "undo", dataset, 2)
    assert listed() == [("a.csv", 1, False, True)]


OLD_ROWS = """
INSERT INTO workspace (id, created_at) VALUES ('w', '2024-01-01 00:00:00.0');
INSERT INTO dataset (id, workspace_id, source_name, source_sha256, created_at)
VALUES ('d', 'w', 'a.csv', 'x', '2024-01-01 00:00:00.0');
INSERT INTO dataset_version (dataset_id, number, row_count, created_at)
VALUES ('d', 1, 3, '2024-01-01 00:00:00.0')
"""


def test_an_older_workspace_is_upgraded(tmp_path: Path) -> None:
    """Datasets imported before versioning start at version 1."""
    path = tmp_path / "metadata.sqlite"
    database = create_engine(f"sqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    with database.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0001")
        for statement in OLD_ROWS.split(";"):
            _ = connection.execute(text(statement))
    database.dispose()
    store = MetadataStore(path)
    store.require_current("d", 1)
    assert store.version("d", 1).row_count == 3
    store.close()
