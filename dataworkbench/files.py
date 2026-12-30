"""Write files the user asked for, without ever leaving half of one."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pydantic import Field

from dataworkbench.contracts import Contract, ErrorCode, OperationFailedError
from dataworkbench.storage import Storage, flush_to_disk


class Destination(Contract):
    """Where to write. `replace` means the user agreed to lose the old file."""

    path: Path
    replace: bool = Field(default=False)


def unwritable(path: Path, error: Exception) -> OperationFailedError:
    """Explain why a file could not be written."""
    reason = getattr(error, "strerror", None) or str(error)
    return OperationFailedError(
        ErrorCode.FILE_UNWRITABLE, f"Cannot write {path}: {reason}."
    )


def check_free(destination: Destination) -> None:
    """Refuse to replace a file that the user was not asked about."""
    if destination.path.exists() and not destination.replace:
        raise OperationFailedError(
            ErrorCode.FILE_EXISTS,
            f"{destination.path} already exists. Choose another name.",
        )


def check_place(storage: Storage, path: Path) -> None:
    """Refuse a destination that is unclear or would damage the workspace."""
    if not path.is_absolute() or path.is_dir():
        raise OperationFailedError(
            ErrorCode.EXPORT_REFUSED, f"{path} is not a full path to a file."
        )
    if storage.owns(path):
        raise OperationFailedError(
            ErrorCode.EXPORT_REFUSED,
            "Choose a folder outside the workspace, where datasets are stored.",
        )


@contextmanager
def written(storage: Storage, destination: Destination) -> Generator[Path]:
    """Provide a temporary neighbour that becomes the file if the block succeeds."""
    check_place(storage, destination.path)
    check_free(destination)
    final = destination.path.resolve()
    part = final.with_name(f".{uuid4().hex}.part")
    try:
        yield part
        flush_to_disk(part)
        check_free(destination)
        _ = part.replace(final)
    except OSError as error:
        raise unwritable(destination.path, error) from error
    finally:
        part.unlink(missing_ok=True)
