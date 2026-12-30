"""Dataset files inside a workspace folder."""

import hashlib
import os
import shutil
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

ROW_ID = "__row_id"


def flush_to_disk(path: Path) -> None:
    """Force a written file out of the operating system's cache."""
    with path.open("r+b") as file:
        os.fsync(file.fileno())


def sha256(path: Path) -> str:
    """Return the hex digest of a file."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class Storage:
    """Owns the layout of dataset files under one root."""

    def __init__(self, root: Path) -> None:
        """Create the workspace folders when they do not exist."""
        super().__init__()
        self.metadata_path = root / "metadata.sqlite"
        self._datasets = root / "datasets"
        self._staging = root / "staging"
        self._datasets.mkdir(parents=True, exist_ok=True)
        self._staging.mkdir(exist_ok=True)

    def version_path(self, dataset_id: str, number: int) -> Path:
        """Return where a published dataset version lives."""
        return self._datasets / dataset_id / f"{number}.parquet"

    @contextmanager
    def staged(self, dataset_id: str) -> Generator[Path]:
        """Provide a private folder that disappears unless it is published."""
        folder = self._staging / dataset_id
        folder.mkdir()
        try:
            yield folder
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @contextmanager
    def published(self, dataset_id: str) -> Generator[None]:
        """Move a staged folder into place, undoing it if the block fails."""
        staged = self._staging / dataset_id
        final = self._datasets / dataset_id
        for path in staged.iterdir():
            flush_to_disk(path)
        _ = staged.rename(final)
        try:
            yield
        except BaseException:
            shutil.rmtree(final, ignore_errors=True)
            raise
