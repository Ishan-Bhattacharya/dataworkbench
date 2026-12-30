"""Every operation the engine offers."""

from dataworkbench.operations.clean import CHANGE_TYPE, FILL_BLANKS, REMOVE_DUPLICATES
from dataworkbench.operations.import_dataset import IMPORT_DATASET
from dataworkbench.operations.profile_column import PROFILE_COLUMN
from dataworkbench.operations.read_page import READ_PAGE
from dataworkbench.operations.versions import HISTORY, REDO, UNDO
from dataworkbench.registry import OperationRegistry


def build_registry() -> OperationRegistry:
    """Register the built-in operations."""
    return OperationRegistry([
        IMPORT_DATASET,
        READ_PAGE,
        PROFILE_COLUMN,
        FILL_BLANKS,
        REMOVE_DUPLICATES,
        CHANGE_TYPE,
        HISTORY,
        UNDO,
        REDO,
    ])
