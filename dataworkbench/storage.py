"""Dataset files inside a workspace folder."""

import os
import shutil
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

ROW_ID = "__row_id"


def flush_to_disk(path: Path) -> None:
    """Force a written file out of the operating system's cache."""
    with path.open("r+b") as file:
        os.fsync(file.fileno())


class Storage:
    """Owns the layout of dataset files under one root."""

    def __init__(self, root: Path) -> None:
        """Create the workspace folders when they do not exist."""
        super().__init__()
        self._root = root.resolve()
        self.metadata_path = root / "metadata.sqlite"
        self._datasets = root / "datasets"
        self._datasets.mkdir(parents=True, exist_ok=True)
        staging = root / "staging"
        staging.mkdir(exist_ok=True)
        self._staging = Path(tempfile.mkdtemp(dir=staging))
        self._removed: list[Path] = []

    def close(self) -> None:
        """Delete unpublished files, open previews and what was still in use."""
        for folder in self._removed:
            shutil.rmtree(folder, ignore_errors=True)
        shutil.rmtree(self._staging, ignore_errors=True)

    def owns(self, path: Path) -> bool:
        """Tell whether a path lies inside the workspace folder."""
        return path.resolve().is_relative_to(self._root)

    def remove(self, dataset_id: str) -> None:
        """Delete a dataset's files. Windows keeps open ones until closing."""
        folder = self._datasets / dataset_id
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            self._removed.append(folder)

    def version_path(self, dataset_id: str, number: int) -> Path:
        """Return where a published dataset version lives."""
        return self._datasets / dataset_id / f"{number}.parquet"

    def preview_path(self, preview_id: str) -> Path:
        """Return where the output of a preview waits for approval."""
        return self._staging / f"{preview_id}.parquet"

    def publish_version(self, preview_id: str, dataset_id: str, number: int) -> None:
        """Turn a preview's output into a dataset version."""
        staged = self.preview_path(preview_id)
        flush_to_disk(staged)
        _ = staged.replace(self.version_path(dataset_id, number))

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
