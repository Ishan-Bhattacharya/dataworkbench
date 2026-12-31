"""Workspace metadata: datasets, versions, columns and operation history."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from sqlite3 import Connection as SqliteConnection
from uuid import uuid4

from alembic import command
from alembic.config import Config
from pydantic import JsonValue, TypeAdapter
from sqlalchemy import (
    Engine,
    Select,
    create_engine,
    delete,
    event,
    exists,
    func,
    select,
    update,
)
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from dataworkbench.contracts import (
    ColumnInfo,
    Contract,
    ErrorCode,
    OperationFailedError,
    OperationRequest,
    RequestSource,
)
from dataworkbench.tables import (
    Base,
    ChartRow,
    ColumnRow,
    DatasetRow,
    OperationRow,
    OriginRow,
    VersionRow,
    WorkspaceRow,
)

MIGRATIONS = Path(__file__).parent / "migrations"
PARAMETERS = TypeAdapter(dict[str, JsonValue])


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


@dataclass(frozen=True)
class Content:
    """Shape of a version that has no number yet."""

    row_count: int
    columns: Sequence[ColumnInfo]


class RecordedParameters(Contract):
    """Parameters as stored with an operation."""

    parameters: dict[str, JsonValue]


class VersionEntry(Contract):
    """One version and the operation that made it."""

    number: int
    parent: int | None
    row_count: int
    operation_id: str
    source: RequestSource
    parameters: dict[str, JsonValue]
    created_at: datetime


class DatasetSummary(Contract):
    """A dataset at its current version."""

    dataset_id: str
    name: str
    current_version: int
    row_count: int
    can_undo: bool
    can_redo: bool


class SavedChart(Contract):
    """A named chart with the parameters it is drawn from."""

    chart_id: str
    dataset_id: str
    name: str
    parameters: dict[str, JsonValue]


class History(Contract):
    """Every version of a dataset, oldest first."""

    current_version: int
    versions: list[VersionEntry]


def describe(version: VersionRow, operation: OperationRow) -> VersionEntry:
    """Combine a version with its operation. SQLite drops the UTC marker."""
    recorded = RecordedParameters.model_validate_json(operation.parameters_json)
    return VersionEntry(
        number=version.number,
        parent=version.parent,
        row_count=version.row_count,
        operation_id=operation.operation_id,
        source=RequestSource(operation.source),
        parameters=recorded.parameters,
        created_at=version.created_at.replace(tzinfo=UTC),
    )


def stale() -> OperationFailedError:
    """Build the error for a request about an outdated version."""
    return OperationFailedError(
        ErrorCode.STALE_VERSION, "The dataset has changed. Reload it and try again."
    )


def scope_of(request: OperationRequest) -> tuple[str, int]:
    """Return the dataset and version a request acts on."""
    if request.dataset_id is None or request.input_version is None:
        raise OperationFailedError(
            ErrorCode.INVALID_SCOPE, "A dataset and input version are required."
        )
    return request.dataset_id, request.input_version


def move_current(session: Session, dataset_id: str, expected: int, new: int) -> None:
    """Change the current version, but only if nobody else has.

    Writing first also takes SQLite's write lock before anything is read.
    """
    moved = session.scalars(
        update(DatasetRow)
        .where(DatasetRow.id == dataset_id, DatasetRow.current_version == expected)
        .values(current_version=new)
        .returning(DatasetRow.id)
    ).one_or_none()
    if moved is None:
        raise stale()


def unknown_dataset(dataset_id: str) -> OperationFailedError:
    """Build the failure of a request for a dataset that is not there."""
    return OperationFailedError(
        ErrorCode.DATASET_NOT_FOUND, f"No dataset {dataset_id}."
    )


def unknown_chart() -> OperationFailedError:
    """Build the failure of a request for a saved chart that is not there."""
    return OperationFailedError(
        ErrorCode.CHART_NOT_FOUND, "That saved chart no longer exists."
    )


def chart_name_taken(name: str) -> OperationFailedError:
    """Build the failure of giving two charts of a dataset the same name."""
    return OperationFailedError(
        ErrorCode.CHART_NAME_TAKEN,
        f"This dataset already has a saved chart called {name}. Choose another name.",
    )


def check_name(session: Session, name: str, own_id: str | None) -> None:
    """Refuse a name that another dataset has."""
    query = select(DatasetRow.id).where(DatasetRow.source_name == name)
    if any(found != own_id for found in session.scalars(query)):
        raise OperationFailedError(
            ErrorCode.DATASET_NAME_TAKEN,
            f"There is already data called {name}. Choose another name.",
        )


def version_rows(
    request: OperationRequest, version: VersionRecord, parent: int | None
) -> list[Base]:
    """Build the rows that describe a version and the operation behind it."""
    key, number = version.dataset_id, version.number
    rows: list[Base] = [
        VersionRow(
            dataset_id=key, number=number, parent=parent, row_count=version.row_count
        ),
        OperationRow(
            id=str(uuid4()),
            request_id=request.request_id,
            source=request.source,
            operation_id=request.operation_id,
            parameters_json=request.model_dump_json(include={"parameters"}),
            dataset_id=key,
            output_version=number,
        ),
    ]
    rows.extend(
        ColumnRow(
            dataset_id=key,
            version=number,
            position=position,
            name=column.name,
            dtype=column.dtype,
        )
        for position, column in enumerate(version.columns)
    )
    return rows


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
        dataset = DatasetRow(
            id=version.dataset_id,
            workspace_id=self.workspace_id,
            source_name=source.name,
            source_sha256=source.sha256,
            current_version=version.number,
        )
        with Session(self._engine) as session, session.begin():
            session.add(dataset)
            session.flush()
            session.add_all(version_rows(request, version, None))

    def require_free_name(self, name: str) -> None:
        """Fail if a dataset already has this name."""
        with Session(self._engine) as session:
            check_name(session, name, None)

    def add_copy(
        self, request: OperationRequest, name: str, version: VersionRecord
    ) -> None:
        """Record a dataset made from the rows of another, and where it came from.

        Writing first takes SQLite's write lock, so two copies saved at once
        cannot both pass the check of the name.
        """
        source_id, source_version = scope_of(request)
        with Session(self._engine) as session, session.begin():
            source = session.get(DatasetRow, source_id)
            if source is None:
                raise unknown_dataset(source_id)
            copy = DatasetRow(
                id=version.dataset_id,
                workspace_id=self.workspace_id,
                source_name=name,
                source_sha256=source.source_sha256,
                current_version=version.number,
            )
            origin = OriginRow(
                dataset_id=version.dataset_id,
                source_dataset_id=source_id,
                source_version=source_version,
            )
            session.add(copy)
            session.flush()
            check_name(session, name, version.dataset_id)
            session.add_all([origin, *version_rows(request, version, None)])

    def rename_dataset(self, dataset_id: str, name: str) -> None:
        """Change the name. Writing first takes the lock, as for a copy."""
        query = (
            update(DatasetRow)
            .where(DatasetRow.id == dataset_id)
            .values(source_name=name)
        )
        with Session(self._engine) as session, session.begin():
            _ = session.execute(query)
            check_name(session, name, dataset_id)

    def delete_dataset(self, dataset_id: str) -> None:
        """Forget a dataset, its history and its charts in one transaction."""
        origins = delete(OriginRow).where(
            (OriginRow.dataset_id == dataset_id)
            | (OriginRow.source_dataset_id == dataset_id)
        )
        with Session(self._engine) as session, session.begin():
            _ = session.execute(origins)
            for row in (ChartRow, ColumnRow, OperationRow, VersionRow):
                _ = session.execute(delete(row).where(row.dataset_id == dataset_id))
            _ = session.execute(delete(DatasetRow).where(DatasetRow.id == dataset_id))

    def add_version(
        self, request: OperationRequest, content: Content, place: Callable[[int], None]
    ) -> int:
        """Record the next version of a dataset, and make it current.

        `place` stores the file while the transaction is open, so a failure on
        either side leaves the previous version current.
        """
        dataset_id, parent = scope_of(request)
        latest = select(func.max(VersionRow.number)).where(
            VersionRow.dataset_id == dataset_id
        )
        with Session(self._engine) as session, session.begin():
            move_current(session, dataset_id, parent, parent)
            number = session.scalars(latest).one() + 1
            move_current(session, dataset_id, parent, number)
            version = VersionRecord(
                dataset_id, number, content.row_count, content.columns
            )
            session.add_all(version_rows(request, version, parent))
            session.flush()
            place(number)
        return number

    def require_current(self, dataset_id: str, number: int) -> None:
        """Fail unless a version is the one the dataset currently shows."""
        with Session(self._engine) as session:
            row = session.get(DatasetRow, dataset_id)
            if row is None or row.current_version != number:
                raise stale()

    def undo(self, dataset_id: str, number: int) -> int:
        """Return to the version that the current one was made from."""
        parent = select(VersionRow.parent).where(
            VersionRow.dataset_id == dataset_id, VersionRow.number == number
        )
        return self._restore(dataset_id, number, parent)

    def redo(self, dataset_id: str, number: int) -> int:
        """Go forward to the newest version made from the current one."""
        child = select(func.max(VersionRow.number)).where(
            VersionRow.dataset_id == dataset_id, VersionRow.parent == number
        )
        return self._restore(dataset_id, number, child)

    def _restore[T: int | None](
        self, dataset_id: str, number: int, target: Select[T]
    ) -> int:
        with Session(self._engine) as session, session.begin():
            move_current(session, dataset_id, number, number)
            found = session.scalars(target).one()
            if found is None:
                raise OperationFailedError(
                    ErrorCode.NO_VERSION_TO_RESTORE, "There is no version to move to."
                )
            move_current(session, dataset_id, number, found)
            return found

    def datasets(self) -> list[DatasetSummary]:
        """List every dataset, oldest first."""
        child = aliased(VersionRow)
        has_child = exists().where(
            child.dataset_id == DatasetRow.id,
            child.parent == DatasetRow.current_version,
        )
        query = (
            select(DatasetRow, VersionRow, has_child)
            .join(
                VersionRow,
                (VersionRow.dataset_id == DatasetRow.id)
                & (VersionRow.number == DatasetRow.current_version),
            )
            .order_by(DatasetRow.created_at, DatasetRow.id)
        )
        with Session(self._engine) as session:
            return [
                DatasetSummary(
                    dataset_id=dataset.id,
                    name=dataset.source_name,
                    current_version=version.number,
                    row_count=version.row_count,
                    can_undo=version.parent is not None,
                    can_redo=redoable,
                )
                for dataset, version, redoable in session.execute(query)
            ]

    def history(self, dataset_id: str) -> History:
        """List every version of a dataset with the operation that made it."""
        query = (
            select(VersionRow, OperationRow)
            .join(
                OperationRow,
                (OperationRow.dataset_id == VersionRow.dataset_id)
                & (OperationRow.output_version == VersionRow.number),
            )
            .where(VersionRow.dataset_id == dataset_id)
            .order_by(VersionRow.number)
        )
        with Session(self._engine) as session:
            dataset = session.get_one(DatasetRow, dataset_id)
            return History(
                current_version=dataset.current_version,
                versions=[describe(*row) for row in session.execute(query)],
            )

    def add_chart(self, request: OperationRequest, name: str, parameters: str) -> str:
        """Save a chart under a name that the dataset does not use yet."""
        dataset_id, _version = scope_of(request)
        chart_id = str(uuid4())
        row = ChartRow(
            id=chart_id, dataset_id=dataset_id, name=name, parameters_json=parameters
        )
        try:
            with Session(self._engine) as session, session.begin():
                session.add(row)
        except IntegrityError as error:
            raise chart_name_taken(name) from error
        return chart_id

    def charts(self) -> list[SavedChart]:
        """List the saved charts of every dataset, oldest first."""
        query = select(ChartRow).order_by(ChartRow.created_at, ChartRow.id)
        with Session(self._engine) as session:
            return [
                SavedChart(
                    chart_id=row.id,
                    dataset_id=row.dataset_id,
                    name=row.name,
                    parameters=PARAMETERS.validate_json(row.parameters_json),
                )
                for row in session.scalars(query)
            ]

    def rename_chart(self, dataset_id: str, chart_id: str, name: str) -> None:
        """Rename a saved chart, unless the dataset has another of that name."""
        query = (
            update(ChartRow)
            .where(ChartRow.dataset_id == dataset_id, ChartRow.id == chart_id)
            .values(name=name)
            .returning(ChartRow.id)
        )
        try:
            with Session(self._engine) as session, session.begin():
                renamed = session.scalars(query).one_or_none()
        except IntegrityError as error:
            raise chart_name_taken(name) from error
        if renamed is None:
            raise unknown_chart()

    def delete_chart(self, dataset_id: str, chart_id: str) -> None:
        """Forget a saved chart, or fail if the dataset does not have it."""
        query = (
            delete(ChartRow)
            .where(ChartRow.dataset_id == dataset_id, ChartRow.id == chart_id)
            .returning(ChartRow.id)
        )
        with Session(self._engine) as session, session.begin():
            if session.scalars(query).one_or_none() is None:
                raise unknown_chart()

    def version(self, dataset_id: str, number: int) -> VersionRecord:
        """Load one version, or fail if the dataset or version is unknown."""
        columns = (
            select(ColumnRow)
            .where(ColumnRow.dataset_id == dataset_id, ColumnRow.version == number)
            .order_by(ColumnRow.position)
        )
        with Session(self._engine) as session:
            if session.get(DatasetRow, dataset_id) is None:
                raise unknown_dataset(dataset_id)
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
