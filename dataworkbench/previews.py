"""Changes that were previewed and wait for approval."""

from dataclasses import dataclass
from threading import Lock

from dataworkbench.contracts import ErrorCode, OperationFailedError, OperationRequest
from dataworkbench.metadata import Content
from dataworkbench.storage import Storage


@dataclass(frozen=True)
class Preview:
    """A computed change and the request that asked for it."""

    preview_id: str
    request: OperationRequest
    content: Content


def same_change(first: OperationRequest, second: OperationRequest) -> bool:
    """Tell whether two requests describe the same change."""
    ignored = {"request_id", "source", "execution_mode", "preview_id"}
    return first.model_dump(exclude=ignored) == second.model_dump(exclude=ignored)


class PreviewStore:
    """Keeps at most one open preview for each dataset."""

    def __init__(self, storage: Storage) -> None:
        """Start without previews; they do not survive a restart."""
        super().__init__()
        self._storage = storage
        self._lock = Lock()
        self._open: dict[str | None, Preview] = {}

    def add(self, preview: Preview) -> None:
        """Keep a preview, dropping the dataset's previous one."""
        with self._lock:
            previous = self._open.get(preview.request.dataset_id)
            self._open[preview.request.dataset_id] = preview
        if previous is not None:
            self.delete_file(previous)

    def take(self, request: OperationRequest) -> Preview:
        """Remove and return the preview that a request approves or discards."""
        with self._lock:
            found = self._open.get(request.dataset_id)
            if found is None or found.preview_id != request.preview_id:
                raise OperationFailedError(
                    ErrorCode.PREVIEW_NOT_FOUND, "That preview is no longer open."
                )
            if not same_change(found.request, request):
                raise OperationFailedError(
                    ErrorCode.PREVIEW_MISMATCH,
                    "The request differs from what was previewed.",
                )
            del self._open[request.dataset_id]
            return found

    def forget(self, dataset_id: str) -> None:
        """Drop the open preview of a deleted dataset."""
        with self._lock:
            found = self._open.pop(dataset_id, None)
        if found is not None:
            self.delete_file(found)

    def delete_file(self, preview: Preview) -> None:
        """Delete the output of a preview that was not committed."""
        self._storage.preview_path(preview.preview_id).unlink(missing_ok=True)
