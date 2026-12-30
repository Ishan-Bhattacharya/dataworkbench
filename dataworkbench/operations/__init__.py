"""Every operation the engine offers."""

from dataworkbench.operations.import_dataset import IMPORT_DATASET
from dataworkbench.operations.profile_column import PROFILE_COLUMN
from dataworkbench.operations.read_page import READ_PAGE
from dataworkbench.registry import OperationRegistry


def build_registry() -> OperationRegistry:
    """Register the built-in operations."""
    return OperationRegistry([IMPORT_DATASET, READ_PAGE, PROFILE_COLUMN])
