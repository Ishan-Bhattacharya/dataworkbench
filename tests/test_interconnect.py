"""The Interconnect resolves, validates and reports every request."""

import logging
from collections.abc import Generator
from pathlib import Path

import pytest

from dataworkbench.contracts import (
    Contract,
    EffectType,
    ErrorCode,
    OperationFailedError,
    ResultStatus,
)
from dataworkbench.previews import PreviewStore
from dataworkbench.registry import (
    ExecutionContext,
    OperationDefinition,
    OperationRegistry,
    Outcome,
)
from tests.engine import JOBS, Engine, error_code, open_engine


class DivideParameters(Contract):
    """Input of the example operation."""

    divisor: int


def divide(_context: ExecutionContext, parameters: DivideParameters) -> Outcome:
    """Divide ten, crashing on zero."""
    return Outcome({"quotient": 10 // parameters.divisor}, "example")


DIVIDE = OperationDefinition(
    "example.divide", 1, EffectType.CREATE, DivideParameters, divide
)


@pytest.fixture
def example(tmp_path: Path) -> Generator[Engine]:
    """Provide an engine that only knows the example operation."""
    opened = open_engine(tmp_path, OperationRegistry([DIVIDE]))
    yield opened
    opened.close()


def test_a_valid_request_returns_the_handler_output(example: Engine) -> None:
    """The result echoes the request and carries the data."""
    result = example.interconnect.submit(
        example.request("example.divide", {"divisor": 5})
    )
    assert result.status is ResultStatus.SUCCEEDED
    assert result.request_id == "request-1"
    assert result.data == {"quotient": 2}


def test_invalid_parameters_are_named_without_echoing_values(example: Engine) -> None:
    """The message points at the field but does not repeat what was sent."""
    result = example.interconnect.submit(
        example.request("example.divide", {"divisor": "private"})
    )
    assert error_code(result) is ErrorCode.INVALID_PARAMETERS
    assert result.error is not None
    assert "divisor" in result.error.message
    assert "private" not in result.error.message


def test_a_crash_is_logged_and_hidden_from_the_caller(
    example: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    """An unexpected exception becomes a generic error with a log entry."""
    with caplog.at_level(logging.ERROR):
        result = example.interconnect.submit(
            example.request("example.divide", {"divisor": 0})
        )
    assert error_code(result) is ErrorCode.INTERNAL
    assert result.error is not None
    assert "ZeroDivision" not in result.error.message
    assert "ZeroDivisionError" in caplog.text


def test_unknown_operations_and_workspaces_are_rejected(example: Engine) -> None:
    """Both failures have their own code."""
    unknown = example.request("example.missing", {})
    foreign = unknown.model_copy(update={"workspace_id": "elsewhere"})
    submit = example.interconnect.submit
    assert error_code(submit(unknown)) is ErrorCode.OPERATION_NOT_FOUND
    assert error_code(submit(foreign)) is ErrorCode.WORKSPACE_NOT_FOUND


@pytest.mark.parametrize(
    ("operation_id", "dataset_id", "version"),
    [
        ("dataset.import", "some-dataset", None),
        ("dataset.import", None, 1),
        ("dataset.read_page", None, None),
        ("dataset.read_page", "some-dataset", None),
    ],
)
def test_the_scope_must_match_the_effect(
    engine: Engine, operation_id: str, dataset_id: str | None, version: int | None
) -> None:
    """Imports take no dataset and reads need a dataset and version."""
    request = engine.request(operation_id, {}, dataset_id, version)
    assert error_code(engine.interconnect.submit(request)) is ErrorCode.INVALID_SCOPE


def test_a_handler_cannot_use_a_target_it_did_not_receive(engine: Engine) -> None:
    """A missing target is a structured failure rather than a crash."""
    context = ExecutionContext(
        engine.request("any", {}),
        engine.storage,
        engine.metadata,
        PreviewStore(engine.storage),
        JOBS,
    )
    with pytest.raises(OperationFailedError, match="input version are required"):
        _ = context.require_target()


def test_duplicate_operations_are_rejected() -> None:
    """Two definitions cannot share an identifier."""
    with pytest.raises(ValueError, match=r"example\.divide"):
        _ = OperationRegistry([DIVIDE, DIVIDE])
