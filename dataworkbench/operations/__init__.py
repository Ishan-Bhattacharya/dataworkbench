"""Every operation the engine offers."""

from dataworkbench.operations.chart import CHART
from dataworkbench.operations.chart_rows import CHART_ROWS
from dataworkbench.operations.clean import CHANGE_TYPE, FILL_BLANKS, REMOVE_DUPLICATES
from dataworkbench.operations.correlate import CORRELATE
from dataworkbench.operations.describe_cell import DESCRIBE_CELL
from dataworkbench.operations.describe_range import DESCRIBE_RANGE
from dataworkbench.operations.edit_cell import EDIT_CELL
from dataworkbench.operations.export import EXPORT_IMAGE, EXPORT_ROWS
from dataworkbench.operations.import_dataset import DESCRIBE_WORKBOOK, IMPORT_DATASET
from dataworkbench.operations.jobs import CANCEL_JOB, LIST_JOBS
from dataworkbench.operations.list_datasets import LIST_DATASETS
from dataworkbench.operations.manage_dataset import DELETE, RENAME
from dataworkbench.operations.profile_column import PROFILE_COLUMN
from dataworkbench.operations.read_page import READ_PAGE
from dataworkbench.operations.run_test import RUN_TEST
from dataworkbench.operations.save_as import SAVE_AS
from dataworkbench.operations.saved_charts import (
    DELETE_CHART,
    LIST_CHARTS,
    RENAME_CHART,
    SAVE_CHART,
)
from dataworkbench.operations.summarise import SUMMARISE
from dataworkbench.operations.versions import HISTORY, REDO, UNDO
from dataworkbench.registry import OperationRegistry


def build_registry() -> OperationRegistry:
    """Register the built-in operations."""
    return OperationRegistry([
        IMPORT_DATASET,
        DESCRIBE_WORKBOOK,
        LIST_DATASETS,
        READ_PAGE,
        PROFILE_COLUMN,
        DESCRIBE_CELL,
        DESCRIBE_RANGE,
        SUMMARISE,
        CORRELATE,
        RUN_TEST,
        CHART,
        CHART_ROWS,
        SAVE_CHART,
        LIST_CHARTS,
        RENAME_CHART,
        DELETE_CHART,
        SAVE_AS,
        RENAME,
        DELETE,
        EXPORT_ROWS,
        EXPORT_IMAGE,
        FILL_BLANKS,
        REMOVE_DUPLICATES,
        CHANGE_TYPE,
        EDIT_CELL,
        HISTORY,
        UNDO,
        REDO,
        LIST_JOBS,
        CANCEL_JOB,
    ])
