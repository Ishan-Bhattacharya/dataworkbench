"""Operation definitions and the registry that callers discover them from."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from pydantic import JsonValue

from dataworkbench.contracts import (
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
    OperationRequest,
)
from dataworkbench.jobs import Jobs
from dataworkbench.metadata import MetadataStore, VersionRecord
from dataworkbench.previews import PreviewStore
from dataworkbench.storage import Storage


@dataclass(frozen=True)
class ExecutionContext:
    """Everything a handler may use."""

    request: OperationRequest
    storage: Storage
    metadata: MetadataStore
    previews: PreviewStore
    jobs: Jobs
    target: VersionRecord | None = None

    def require_target(self) -> VersionRecord:
        """Return the resolved input version of an operation that needs one."""
        if self.target is None:
            raise OperationFailedError(
                ErrorCode.INVALID_SCOPE, "A dataset and input version are required."
            )
        return self.target


@dataclass(frozen=True)
class Outcome:
    """What a handler produced."""

    data: dict[str, JsonValue]
    dataset_id: str | None
    output_version: int | None = None
    preview_id: str | None = None
    warnings: Sequence[str] = ()


class OperationSummary(Contract):
    """Public description of an operation."""

    operation_id: str
    version: int
    effect: EffectType
    parameter_schema: dict[str, JsonValue]


class Operation(Protocol):
    """An operation with its parameter type hidden."""

    @property
    def operation_id(self) -> str:
        """Unique name of the operation."""
        ...

    @property
    def effect(self) -> EffectType:
        """What the operation does to the workspace."""
        ...

    def execute(self, context: ExecutionContext) -> Outcome:
        """Validate the request's parameters and run the handler."""
        ...

    def summary(self) -> OperationSummary:
        """Describe the operation for callers."""
        ...


@dataclass(frozen=True)
class OperationDefinition[P: Contract]:
    """A handler together with the contract it is called through."""

    operation_id: str
    version: int
    effect: EffectType
    parameters: type[P]
    handler: Callable[[ExecutionContext, P], Outcome]

    def execute(self, context: ExecutionContext) -> Outcome:
        """Validate the request's parameters and run the handler."""
        parsed = self.parameters.model_validate(context.request.parameters)
        return self.handler(context, parsed)

    def summary(self) -> OperationSummary:
        """Describe the operation for callers."""
        return OperationSummary(
            operation_id=self.operation_id,
            version=self.version,
            effect=self.effect,
            parameter_schema=self.parameters.model_json_schema(),
        )


class OperationRegistry:
    """Looks up operations by identifier."""

    def __init__(self, operations: Iterable[Operation]) -> None:
        """Index the operations, rejecting duplicate identifiers."""
        super().__init__()
        found: dict[str, Operation] = {}
        for operation in operations:
            if operation.operation_id in found:
                message = f"Duplicate operation {operation.operation_id}"
                raise ValueError(message)
            found[operation.operation_id] = operation
        self._operations: Mapping[str, Operation] = found

    def get(self, operation_id: str) -> Operation:
        """Return an operation, or fail if it is not registered."""
        found = self._operations.get(operation_id)
        if found is None:
            raise OperationFailedError(
                ErrorCode.OPERATION_NOT_FOUND, f"No operation {operation_id}."
            )
        return found

    def summaries(self) -> list[OperationSummary]:
        """Describe every registered operation."""
        return [operation.summary() for operation in self._operations.values()]
