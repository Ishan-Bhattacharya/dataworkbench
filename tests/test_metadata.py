"""Metadata persists, matches its migrations and rejects orphans."""

import hashlib
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from dataworkbench.metadata import SourceRecord, VersionRecord
from dataworkbench.tables import Base
from tests.engine import Engine, open_engine


def test_a_workspace_reopens_with_its_datasets(engine: Engine, tmp_path: Path) -> None:
    """Identity and data survive a restart."""
    source = tmp_path / "a.csv"
    _ = source.write_text("a\n1\n")
    dataset_id = engine.load_id(source)
    reopened = open_engine(engine.root)
    assert reopened.metadata.workspace_id == engine.metadata.workspace_id
    assert reopened.page(dataset_id).rows == [[1]]
    reopened.close()


def test_migrations_build_the_schema_the_code_expects(engine: Engine) -> None:
    """A model change without a migration fails here."""
    database = create_engine(f"sqlite:///{engine.storage.metadata_path}")
    with database.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []
    database.dispose()


def test_an_import_records_its_source_and_operation(
    engine: Engine, tmp_path: Path
) -> None:
    """History is enough to trace a dataset back to its request."""
    source = tmp_path / "a.csv"
    _ = source.write_text("a\n1\n")
    dataset_id = engine.load_id(source)
    query = text(
        "SELECT o.request_id, o.source, o.operation_id, o.output_version,"
        " d.id, d.source_name, d.source_sha256"
        " FROM operation o JOIN dataset d ON d.id = o.dataset_id"
    )
    database = create_engine(f"sqlite:///{engine.storage.metadata_path}")
    with database.connect() as connection:
        rows = [tuple(row) for row in connection.execute(query)]
    database.dispose()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    expected = ("request-1", "gui", "dataset.import", 1, dataset_id, "a.csv", digest)
    assert rows == [expected]


def test_a_workspace_from_before_copies_opens_unchanged(
    engine: Engine, tmp_path: Path
) -> None:
    """Updating the app keeps the data and lets it be copied."""
    source = tmp_path / "a.csv"
    _ = source.write_text("a\n1\n")
    dataset_id = engine.load_id(source)
    before = engine.metadata.datasets()
    engine.close()
    database = create_engine(f"sqlite:///{engine.storage.metadata_path}")
    with database.begin() as connection:
        _ = connection.execute(text("DROP TABLE dataset_origin"))
        _ = connection.execute(text("UPDATE alembic_version SET version_num = '0003'"))
    database.dispose()
    reopened = open_engine(engine.root)
    assert reopened.metadata.datasets() == before
    assert reopened.page(dataset_id).rows == [[1]]
    request = reopened.request("dataset.save_as", {"name": "b"}, dataset_id, 1)
    assert reopened.interconnect.submit(request).error is None
    reopened.close()


def test_foreign_keys_are_enforced(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite ignores foreign keys unless each connection enables them."""
    monkeypatch.setattr(engine.metadata, "workspace_id", "missing")
    request = engine.request("dataset.import", {})
    version = VersionRecord("orphan", 1, 0, [])
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        engine.metadata.add_dataset(request, SourceRecord("a", "b"), version)
