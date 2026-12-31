"""Typed contracts shared by every caller of the Interconnect."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class EffectType(StrEnum):
    """What running an operation does to the workspace."""

    READ = "read"
    CREATE = "create"
    LIST = "list"
    MODIFY = "modify"
    RESTORE = "restore"
    CONTROL = "control"
    WRITE = "write"


class ExecutionMode(StrEnum):
    """Which part of an operation to run. Only modifications are previewed."""

    EXECUTE = "execute"
    PREVIEW = "preview"
    COMMIT = "commit"
    DISCARD = "discard"


class RequestSource(StrEnum):
    """Who submitted a request."""

    GUI = "gui"
    AI = "ai"
    REPLAY = "replay"


class ResultStatus(StrEnum):
    """How a request ended."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ErrorCode(StrEnum):
    """Stable identifiers for every failure a caller can receive."""

    APPROVAL_REQUIRED = "approval_required"
    CANCELLED = "cancelled"
    CHANGE_FAILED = "change_failed"
    CHART_CHANGED = "chart_changed"
    CHART_NAME_TAKEN = "chart_name_taken"
    CHART_NOT_FOUND = "chart_not_found"
    COLUMN_NOT_FOUND = "column_not_found"
    COPY_REFUSED = "copy_refused"
    CONVERSION_FAILED = "conversion_failed"
    DATASET_NAME_TAKEN = "dataset_name_taken"
    DATASET_NOT_FOUND = "dataset_not_found"
    EXPORT_REFUSED = "export_refused"
    FILE_EXISTS = "file_exists"
    FILE_MALFORMED = "file_malformed"
    FILE_NOT_FOUND = "file_not_found"
    FILE_UNREADABLE = "file_unreadable"
    FILE_UNWRITABLE = "file_unwritable"
    INTERNAL = "internal"
    INVALID_CHART = "invalid_chart"
    INVALID_FILTER = "invalid_filter"
    INVALID_MODE = "invalid_mode"
    INVALID_PARAMETERS = "invalid_parameters"
    INVALID_SCOPE = "invalid_scope"
    INVALID_SORT = "invalid_sort"
    JOB_NOT_FOUND = "job_not_found"
    JOB_STOPPED = "job_stopped"
    NO_VERSION_TO_RESTORE = "no_version_to_restore"
    OPERATION_NOT_FOUND = "operation_not_found"
    PREVIEW_MISMATCH = "preview_mismatch"
    PREVIEW_NOT_FOUND = "preview_not_found"
    RESERVED_COLUMN = "reserved_column"
    ROW_NOT_FOUND = "row_not_found"
    SHEET_NOT_FOUND = "sheet_not_found"
    STALE_VERSION = "stale_version"
    TEST_REFUSED = "test_refused"
    UNSUPPORTED_FORMAT = "unsupported_format"
    VERSION_NOT_FOUND = "version_not_found"
    WORKSPACE_NOT_FOUND = "workspace_not_found"


def distinct(names: list[str]) -> list[str]:
    """Reject a selection that names a column twice."""
    if len(set(names)) < len(names):
        message = "Columns must be distinct"
        raise ValueError(message)
    return names


class Contract(BaseModel):
    """Immutable model that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class NoParameters(Contract):
    """For operations whose scope says everything."""


class ColumnInfo(Contract):
    """Name and engine type of one column."""

    name: str
    dtype: str


class OperationRequest(Contract):
    """A request to run one registered operation."""

    request_id: str = Field(min_length=1)
    source: RequestSource
    workspace_id: str
    dataset_id: str | None = None
    input_version: int | None = None
    operation_id: str
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    execution_mode: ExecutionMode = ExecutionMode.EXECUTE
    preview_id: str | None = None


class OperationError(Contract):
    """Why a request failed."""

    code: ErrorCode
    message: str


class OperationResult(Contract):
    """The outcome of one request."""

    request_id: str
    status: ResultStatus
    dataset_id: str | None = None
    input_version: int | None = None
    output_version: int | None = None
    preview_id: str | None = None
    warnings: list[str] = Field(default_factory=list)
    data: dict[str, JsonValue] | None = None
    error: OperationError | None = None


class OperationFailedError(Exception):
    """An expected failure that is reported to the caller."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        """Keep the code and message for the structured error."""
        super().__init__(message)
        self.error = OperationError(code=code, message=message)
