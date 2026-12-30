"""Typed contracts shared by every caller of the Interconnect."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class EffectType(StrEnum):
    """What running an operation does to the workspace."""

    READ = "read"
    CREATE = "create"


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

    COLUMN_NOT_FOUND = "column_not_found"
    DATASET_NOT_FOUND = "dataset_not_found"
    FILE_MALFORMED = "file_malformed"
    FILE_NOT_FOUND = "file_not_found"
    FILE_UNREADABLE = "file_unreadable"
    INTERNAL = "internal"
    INVALID_FILTER = "invalid_filter"
    INVALID_PARAMETERS = "invalid_parameters"
    INVALID_SCOPE = "invalid_scope"
    INVALID_SORT = "invalid_sort"
    OPERATION_NOT_FOUND = "operation_not_found"
    RESERVED_COLUMN = "reserved_column"
    UNSUPPORTED_FORMAT = "unsupported_format"
    VERSION_NOT_FOUND = "version_not_found"
    WORKSPACE_NOT_FOUND = "workspace_not_found"


class Contract(BaseModel):
    """Immutable model that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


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
    data: dict[str, JsonValue] | None = None
    error: OperationError | None = None


class OperationFailedError(Exception):
    """An expected failure that is reported to the caller."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        """Keep the code and message for the structured error."""
        super().__init__(message)
        self.error = OperationError(code=code, message=message)
