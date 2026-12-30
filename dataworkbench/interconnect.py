"""The single path through which every operation runs."""

import logging

from pydantic import ValidationError

from dataworkbench.contracts import (
    EffectType,
    ErrorCode,
    ExecutionMode,
    OperationError,
    OperationFailedError,
    OperationRequest,
    OperationResult,
    RequestSource,
    ResultStatus,
)
from dataworkbench.jobs import Jobs
from dataworkbench.metadata import MetadataStore, VersionRecord
from dataworkbench.previews import PreviewStore
from dataworkbench.registry import ExecutionContext, OperationRegistry
from dataworkbench.storage import Storage

logger = logging.getLogger(__name__)
USER_ONLY = {EffectType.RESTORE, EffectType.CONTROL, EffectType.WRITE}


def describe(error: ValidationError) -> OperationError:
    """Summarise parameter problems without echoing the submitted values."""
    problems = (
        f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()
    )
    return OperationError(
        code=ErrorCode.INVALID_PARAMETERS, message="; ".join(problems)
    )


def failed(request: OperationRequest, error: OperationError) -> OperationResult:
    """Build the result of a request that did not succeed."""
    return OperationResult(
        request_id=request.request_id,
        status=ResultStatus.FAILED,
        dataset_id=request.dataset_id,
        input_version=request.input_version,
        error=error,
    )


def enforce_policy(request: OperationRequest, effect: EffectType) -> None:
    """Require a preview before a change, and a person to approve it."""
    runs_directly = request.execution_mode is ExecutionMode.EXECUTE
    if runs_directly == (effect is EffectType.MODIFY):
        raise OperationFailedError(
            ErrorCode.INVALID_MODE,
            "Changes must be previewed and then committed; other operations run"
            " directly.",
        )
    commits = request.execution_mode is ExecutionMode.COMMIT
    needs_user = commits or effect in USER_ONLY
    if needs_user and request.source is not RequestSource.GUI:
        raise OperationFailedError(
            ErrorCode.APPROVAL_REQUIRED,
            "Only the user can change a dataset, save something or cancel work.",
        )


class Interconnect:
    """Resolves, validates and runs operation requests."""

    def __init__(
        self,
        registry: OperationRegistry,
        storage: Storage,
        metadata: MetadataStore,
        jobs: Jobs,
    ) -> None:
        """Bind the registry to one open workspace."""
        super().__init__()
        self._registry = registry
        self._storage = storage
        self._metadata = metadata
        self._jobs = jobs
        self._previews = PreviewStore(storage)

    def submit(self, request: OperationRequest) -> OperationResult:
        """Run a request and always return a typed result."""
        try:
            return self._run(request)
        except OperationFailedError as failure:
            return failed(request, failure.error)
        except ValidationError as invalid:
            return failed(request, describe(invalid))
        except Exception:
            logger.exception("Operation %s failed", request.operation_id)
            message = "The operation failed unexpectedly. See the engine log."
            return failed(
                request, OperationError(code=ErrorCode.INTERNAL, message=message)
            )

    def _run(self, request: OperationRequest) -> OperationResult:
        if request.workspace_id != self._metadata.workspace_id:
            raise OperationFailedError(
                ErrorCode.WORKSPACE_NOT_FOUND, "That workspace is not open."
            )
        operation = self._registry.get(request.operation_id)
        enforce_policy(request, operation.effect)
        target = self._resolve(request, operation.effect)
        outcome = operation.execute(
            ExecutionContext(
                request,
                self._storage,
                self._metadata,
                self._previews,
                self._jobs,
                target,
            )
        )
        return OperationResult(
            request_id=request.request_id,
            status=ResultStatus.SUCCEEDED,
            dataset_id=outcome.dataset_id,
            input_version=request.input_version,
            output_version=outcome.output_version,
            preview_id=outcome.preview_id,
            warnings=list(outcome.warnings),
            data=outcome.data,
        )

    def _resolve(
        self, request: OperationRequest, effect: EffectType
    ) -> VersionRecord | None:
        dataset, version = request.dataset_id, request.input_version
        takes_none = effect in {
            EffectType.CREATE,
            EffectType.LIST,
            EffectType.CONTROL,
        }
        if takes_none and dataset is None and version is None:
            return None
        if takes_none or dataset is None or version is None:
            raise OperationFailedError(
                ErrorCode.INVALID_SCOPE,
                "This operation needs a dataset and input version, or takes neither.",
            )
        return self._metadata.version(dataset, version)
