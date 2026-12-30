"""Workspace metadata: datasets, versions, columns and operation history."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from sqlite3 import Connection as SqliteConnection
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import DateTime, Engine, ForeignKey, create_engine, event, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from dataworkbench.contracts import (
    ColumnInfo,
    ErrorCode,
    OperationFailedError,
    OperationRequest,
)

MIGRATIONS = Path(__file__).parent / "migrations"


def now() -> datetime:
    """Return the current time in UTC."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for every metadata table."""


class WorkspaceRow(Base):
    """The single workspace a folder holds."""

    __tablename__ = "workspace"

    id: Mapped[str] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=now)


class DatasetRow(Base):
    """One imported dataset."""

    __tablename__ = "dataset"

    id: Mapped[str] = mapped_column(primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"))
    source_name: Mapped[str]
    source_sha256: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=now)


class VersionRow(Base):
    """One immutable version of a dataset."""

    __tablename__ = "dataset_version"

    dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    row_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=now)


class ColumnRow(Base):
    """One column of a dataset version."""

    __tablename__ = "column_schema"

    dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    dtype: Mapped[str]


class OperationRow(Base):
    """One operation that produced a dataset version."""

    __tablename__ = "operation"

    id: Mapped[str] = mapped_column(primary_key=True)
    request_id: Mapped[str]
    source: Mapped[str]
    operation_id: Mapped[str]
    parameters_json: Mapped[str]
    dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"))
    output_version: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=now)


@dataclass(frozen=True)
class VersionRecord:
    """What the engine needs to know about a stored version."""

    dataset_id: str
    number: int
    row_count: int
    columns: Sequence[ColumnInfo]

    def select(self, names: Sequence[str] | None) -> list[ColumnInfo]:
        """Return the named columns in the given order, or all of them."""
        if names is None:
            return list(self.columns)
        available = {column.name: column for column in self.columns}
        missing = [name for name in names if name not in available]
        if missing:
            raise OperationFailedError(
                ErrorCode.COLUMN_NOT_FOUND, f"No column named {', '.join(missing)}."
            )
        return [available[name] for name in names]


@dataclass(frozen=True)
class SourceRecord:
    """Where an imported dataset came from."""

    name: str
    sha256: str


def enforce_foreign_keys(connection: SqliteConnection, _record: object) -> None:
    """Turn on SQLite's foreign key checks, which are off by default."""
    connection.execute("PRAGMA foreign_keys=ON").close()


def open_engine(path: Path) -> Engine:
    """Connect to a metadata file and bring its schema up to date."""
    engine = create_engine(URL.create("sqlite", database=str(path)))
    event.listen(engine, "connect", enforce_foreign_keys)
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    return engine


def ensure_workspace(engine: Engine) -> str:
    """Return the workspace identifier, creating it on first use."""
    with Session(engine) as session, session.begin():
        found = session.scalars(select(WorkspaceRow.id)).one_or_none()
        if found is not None:
            return found
        created = str(uuid4())
        session.add(WorkspaceRow(id=created))
        return created


class MetadataStore:
    """Reads and writes workspace metadata."""

    def __init__(self, path: Path) -> None:
        """Open the metadata file, creating and migrating it if needed."""
        super().__init__()
        self._engine = open_engine(path)
        self.workspace_id = ensure_workspace(self._engine)

    def close(self) -> None:
        """Release every database connection."""
        self._engine.dispose()

    def add_dataset(
        self, request: OperationRequest, source: SourceRecord, version: VersionRecord
    ) -> None:
        """Record a dataset, its first version and its import in one transaction."""
        key = version.dataset_id
        rows: list[Base] = [
            VersionRow(
                dataset_id=key, number=version.number, row_count=version.row_count
            ),
            OperationRow(
                id=str(uuid4()),
                request_id=request.request_id,
                source=request.source,
                operation_id=request.operation_id,
                parameters_json=request.model_dump_json(include={"parameters"}),
                dataset_id=key,
                output_version=version.number,
            ),
        ]
        rows.extend(
            ColumnRow(
                dataset_id=key,
                version=version.number,
                position=position,
                name=column.name,
                dtype=column.dtype,
            )
            for position, column in enumerate(version.columns)
        )
        dataset = DatasetRow(
            id=key,
            workspace_id=self.workspace_id,
            source_name=source.name,
            source_sha256=source.sha256,
        )
        with Session(self._engine) as session, session.begin():
            session.add(dataset)
            session.flush()
            session.add_all(rows)

    def version(self, dataset_id: str, number: int) -> VersionRecord:
        """Load one version, or fail if the dataset or version is unknown."""
        columns = (
            select(ColumnRow)
            .where(ColumnRow.dataset_id == dataset_id, ColumnRow.version == number)
            .order_by(ColumnRow.position)
        )
        with Session(self._engine) as session:
            if session.get(DatasetRow, dataset_id) is None:
                raise OperationFailedError(
                    ErrorCode.DATASET_NOT_FOUND, f"No dataset {dataset_id}."
                )
            row = session.get(VersionRow, (dataset_id, number))
            if row is None:
                raise OperationFailedError(
                    ErrorCode.VERSION_NOT_FOUND, f"The dataset has no version {number}."
                )
            found = [
                ColumnInfo(name=column.name, dtype=column.dtype)
                for column in session.scalars(columns)
            ]
            return VersionRecord(dataset_id, number, row.row_count, found)
