"""List the versions of a dataset and move between them."""

from dataworkbench.contracts import Contract, EffectType
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome


class NoParameters(Contract):
    """The request's scope says everything."""


def history(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Describe every version and which one is current."""
    dataset_id = context.require_target().dataset_id
    found = context.metadata.history(dataset_id)
    return Outcome(found.model_dump(mode="json"), dataset_id)


def undo(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Make the previous version current again. No version is deleted."""
    target = context.require_target()
    number = context.metadata.undo(target.dataset_id, target.number)
    return Outcome({"current_version": number}, target.dataset_id, number)


def redo(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Reapply the change that was undone last."""
    target = context.require_target()
    number = context.metadata.redo(target.dataset_id, target.number)
    return Outcome({"current_version": number}, target.dataset_id, number)


HISTORY = OperationDefinition(
    "dataset.history", 1, EffectType.READ, NoParameters, history
)
UNDO = OperationDefinition("dataset.undo", 1, EffectType.RESTORE, NoParameters, undo)
REDO = OperationDefinition("dataset.redo", 1, EffectType.RESTORE, NoParameters, redo)
