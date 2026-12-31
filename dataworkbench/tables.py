"""Tables that hold workspace metadata."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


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
    """One dataset, imported or saved from another."""

    __tablename__ = "dataset"

    id: Mapped[str] = mapped_column(primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"))
    source_name: Mapped[str]
    source_sha256: Mapped[str]
    current_version: Mapped[int] = mapped_column(server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=now)


class OriginRow(Base):
    """The dataset version that a saved copy was made from."""

    __tablename__ = "dataset_origin"

    dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"), primary_key=True)
    source_dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"))
    source_version: Mapped[int]


class VersionRow(Base):
    """One immutable version of a dataset."""

    __tablename__ = "dataset_version"

    dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    parent: Mapped[int | None]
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


class ChartRow(Base):
    """One saved chart of a dataset, whatever its version."""

    __tablename__ = "chart"
    __table_args__ = (UniqueConstraint("dataset_id", "name"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("dataset.id"))
    name: Mapped[str]
    parameters_json: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=now)
