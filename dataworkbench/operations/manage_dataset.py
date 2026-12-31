"""Rename a dataset, or delete it with everything that belongs to it."""

from dataworkbench.contracts import Contract, EffectType, NoParameters
from dataworkbench.operations.save_as import DatasetName
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome


class RenameParameters(Contract):
    """What to call the dataset from now on."""

    name: DatasetName


def rename(context: ExecutionContext, parameters: RenameParameters) -> Outcome:
    """Change the name; the rows and versions stay as they are."""
    dataset_id = context.require_target().dataset_id
    context.metadata.rename_dataset(dataset_id, parameters.name)
    return Outcome({}, dataset_id)


def delete(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Forget the dataset first, so a failure can only leave unused files."""
    dataset_id = context.require_target().dataset_id
    context.metadata.delete_dataset(dataset_id)
    context.jobs.stop_for(dataset_id)
    context.previews.forget(dataset_id)
    context.storage.remove(dataset_id)
    return Outcome({}, dataset_id)


RENAME = OperationDefinition(
    "dataset.rename", 1, EffectType.WRITE, RenameParameters, rename
)
DELETE = OperationDefinition(
    "dataset.delete", 1, EffectType.WRITE, NoParameters, delete
)
