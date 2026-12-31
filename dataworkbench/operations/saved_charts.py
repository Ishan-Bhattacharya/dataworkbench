"""Keep charts under a name, so they can be opened again."""

from typing import Annotated

from pydantic import StringConstraints

from dataworkbench.contracts import Contract, EffectType, NoParameters
from dataworkbench.metadata import SavedChart
from dataworkbench.operations.chart import ChartParameters, open_source
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome

type ChartName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class SaveChartParameters(ChartParameters):
    """A chart, its filters and the name to keep them under."""

    name: ChartName


class SavedChartId(Contract):
    """Which saved chart."""

    chart_id: str


class RenameChartParameters(SavedChartId):
    """Which saved chart, and what to call it from now on."""

    name: ChartName


class SavedCharts(Contract):
    """The saved charts of every dataset, oldest first."""

    charts: list[SavedChart]


def save_chart(context: ExecutionContext, parameters: SaveChartParameters) -> Outcome:
    """Save a chart that fits the dataset as it is now."""
    _ = open_source(context, parameters)
    kept = parameters.model_dump_json(include={"chart", "filters"}, exclude_none=True)
    chart_id = context.metadata.add_chart(context.request, parameters.name, kept)
    dataset_id = context.require_target().dataset_id
    return Outcome(SavedChartId(chart_id=chart_id).model_dump(mode="json"), dataset_id)


def list_charts(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Describe every saved chart of the workspace."""
    found = SavedCharts(charts=context.metadata.charts())
    return Outcome(found.model_dump(mode="json"), None)


def rename_chart(
    context: ExecutionContext, parameters: RenameChartParameters
) -> Outcome:
    """Change the name of a saved chart."""
    dataset_id = context.require_target().dataset_id
    chart_id, name = parameters.chart_id, parameters.name
    context.metadata.rename_chart(dataset_id, chart_id, name)
    return Outcome({}, dataset_id)


def delete_chart(context: ExecutionContext, parameters: SavedChartId) -> Outcome:
    """Forget a saved chart."""
    dataset_id = context.require_target().dataset_id
    context.metadata.delete_chart(dataset_id, parameters.chart_id)
    return Outcome({}, dataset_id)


SAVE_CHART = OperationDefinition(
    "chart.save", 1, EffectType.WRITE, SaveChartParameters, save_chart
)
LIST_CHARTS = OperationDefinition(
    "chart.list", 2, EffectType.LIST, NoParameters, list_charts
)
RENAME_CHART = OperationDefinition(
    "chart.rename", 1, EffectType.WRITE, RenameChartParameters, rename_chart
)
DELETE_CHART = OperationDefinition(
    "chart.delete", 1, EffectType.WRITE, SavedChartId, delete_chart
)
