"""A real engine over a temporary workspace, shared by the tests."""

import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import polars as pl
from pydantic import JsonValue

from dataworkbench.contracts import (
    ErrorCode,
    OperationRequest,
    OperationResult,
    RequestSource,
)
from dataworkbench.interconnect import Interconnect
from dataworkbench.jobs import Jobs
from dataworkbench.metadata import MetadataStore
from dataworkbench.operations import build_registry
from dataworkbench.operations.import_dataset import ImportData
from dataworkbench.operations.read_page import PageData
from dataworkbench.registry import OperationRegistry
from dataworkbench.storage import Storage

JOBS = Jobs()


def has_loaded_scipy() -> bool:
    """Tell whether this process loaded SciPy along with the engine."""
    return "scipy" in sys.modules


@dataclass(frozen=True)
class Engine:
    """An open workspace and the Interconnect in front of it."""

    root: Path
    storage: Storage
    metadata: MetadataStore
    interconnect: Interconnect

    def request(
        self,
        operation_id: str,
        parameters: Mapping[str, JsonValue],
        dataset_id: str | None = None,
        version: int | None = None,
    ) -> OperationRequest:
        """Build a request against this workspace."""
        return OperationRequest(
            request_id="request-1",
            source=RequestSource.GUI,
            workspace_id=self.metadata.workspace_id,
            dataset_id=dataset_id,
            input_version=version,
            operation_id=operation_id,
            parameters=dict(parameters),
        )

    def refusal_for_ai(self, request: OperationRequest) -> ErrorCode:
        """Submit a request as the AI, which must fail."""
        asked = request.model_copy(update={"source": RequestSource.AI})
        return error_code(self.interconnect.submit(asked))

    def load(self, path: Path) -> OperationResult:
        """Submit an import."""
        return self.interconnect.submit(
            self.request("dataset.import", {"path": str(path)})
        )

    def load_id(self, path: Path) -> str:
        """Import a file that must succeed and return its dataset."""
        result = self.load(path)
        assert result.error is None
        assert result.dataset_id is not None
        return result.dataset_id

    def load_table(self, folder: Path, table: pl.DataFrame) -> str:
        """Import a table by way of a file in a folder."""
        source = folder / "table.parquet"
        table.write_parquet(source)
        return self.load_id(source)

    def read(self, dataset_id: str, **parameters: JsonValue) -> OperationResult:
        """Submit a page read of the first version."""
        return self.interconnect.submit(
            self.request("dataset.read_page", parameters, dataset_id, 1)
        )

    def page(self, dataset_id: str, **parameters: JsonValue) -> PageData:
        """Read a page that must succeed."""
        return PageData.model_validate(self.read(dataset_id, **parameters).data)

    def published(self) -> list[Path]:
        """List every dataset or staging folder left on disk."""
        staged = (self.root / "staging").glob("*/*")
        return [*(self.root / "datasets").iterdir(), *staged]

    def names(self) -> list[str]:
        """List the names of the datasets."""
        return [dataset.name for dataset in self.metadata.datasets()]

    def close(self) -> None:
        """Close the workspace as the engine does when it stops."""
        self.metadata.close()
        self.storage.close()


def open_engine(
    root: Path, registry: OperationRegistry | None = None, jobs: Jobs = JOBS
) -> Engine:
    """Open a workspace with the built-in or the given operations."""
    storage = Storage(root)
    metadata = MetadataStore(storage.metadata_path)
    chosen = registry or build_registry()
    interconnect = Interconnect(chosen, storage, metadata, jobs)
    return Engine(root, storage, metadata, interconnect)


def error_code(result: OperationResult) -> ErrorCode:
    """Return the code of a request that must have failed."""
    assert result.error is not None
    assert result.data is None
    return result.error.code


def imported(result: OperationResult) -> ImportData:
    """Return the data of an import that must have succeeded."""
    return ImportData.model_validate(result.data)
