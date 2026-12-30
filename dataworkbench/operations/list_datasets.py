"""List the datasets of the open workspace."""

from dataworkbench.contracts import Contract, EffectType, NoParameters
from dataworkbench.metadata import DatasetSummary
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome


class DatasetList(Contract):
    """Every dataset, oldest first."""

    datasets: list[DatasetSummary]


def list_datasets(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Describe each dataset at its current version."""
    found = DatasetList(datasets=context.metadata.datasets())
    return Outcome(found.model_dump(mode="json"), None)


LIST_DATASETS = OperationDefinition(
    "dataset.list", 1, EffectType.LIST, NoParameters, list_datasets
)
