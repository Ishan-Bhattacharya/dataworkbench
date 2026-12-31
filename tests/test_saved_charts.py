"""Saved charts belong to a dataset and outlive its versions."""

from pathlib import Path

import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.metadata import SavedChart
from dataworkbench.operations.saved_charts import SavedCharts
from tests.engine import Engine, error_code, open_engine

BAR: dict[str, JsonValue] = {"kind": "bar", "x": "city", "measure": "count"}
RULES: list[JsonValue] = [{"operator": "ge", "column": "n", "value": "2"}]


@pytest.fixture
def table(engine: Engine, tmp_path: Path) -> str:
    """Import a small table."""
    source = tmp_path / "table.csv"
    _ = source.write_text("city,n\nPune,1\nDelhi,2\nDelhi,3\n")
    return engine.load_id(source)


def submit(
    engine: Engine, dataset: str, operation: str, **parameters: JsonValue
) -> OperationResult:
    """Run an operation on saved charts."""
    request = engine.request(f"chart.{operation}", parameters, dataset, 1)
    return engine.interconnect.submit(request)


def listed(engine: Engine) -> list[SavedChart]:
    """List the saved charts of every dataset."""
    result = engine.interconnect.submit(engine.request("chart.list", {}))
    return SavedCharts.model_validate(result.data).charts


def names(engine: Engine, dataset: str) -> list[str]:
    """List the names of the charts saved for a dataset."""
    return [chart.name for chart in listed(engine) if chart.dataset_id == dataset]


def two_charts(engine: Engine, dataset: str) -> str:
    """Save the charts A and B, and return the identifier of A."""
    for name in ("A", "B"):
        assert submit(engine, dataset, "save", name=name, chart=BAR).error is None
    return listed(engine)[0].chart_id


def test_a_chart_is_kept_with_its_filters(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """Closing the workspace does not lose it."""
    saved = submit(engine, table, "save", name=" Cities ", chart=BAR, filters=RULES)
    assert saved.error is None
    assert saved.output_version is None
    engine.close()
    reopened = open_engine(tmp_path / "workspace")
    [chart] = listed(reopened)
    assert chart.name == "Cities"
    assert chart.parameters == {
        "chart": BAR,
        "filters": [{"operator": "ge", "column": "n", "value": "2"}],
    }
    request = reopened.request("dataset.chart", chart.parameters, table, 1)
    assert reopened.interconnect.submit(request).error is None
    reopened.close()


def test_names_are_unique_within_a_dataset(
    engine: Engine, table: str, tmp_path: Path
) -> None:
    """Saving never replaces another chart."""
    assert submit(engine, table, "save", name="A", chart=BAR).error is None
    again = submit(engine, table, "save", name="A", chart=BAR)
    assert error_code(again) is ErrorCode.CHART_NAME_TAKEN
    other = engine.load_id(tmp_path / "table.csv")
    assert submit(engine, other, "save", name="A", chart=BAR).error is None
    assert (names(engine, table), names(engine, other)) == (["A"], ["A"])


def test_deleting(engine: Engine, table: str, tmp_path: Path) -> None:
    """Only the chart of that dataset goes."""
    first = two_charts(engine, table)
    other = engine.load_id(tmp_path / "table.csv")
    wrong = submit(engine, other, "delete", chart_id=first)
    assert error_code(wrong) is ErrorCode.CHART_NOT_FOUND
    assert submit(engine, table, "delete", chart_id=first).error is None
    assert names(engine, table) == ["B"]


def test_renaming(engine: Engine, table: str) -> None:
    """A name stays unique, and a chart that is gone is reported."""
    first = two_charts(engine, table)
    taken = submit(engine, table, "rename", chart_id=first, name="B")
    assert error_code(taken) is ErrorCode.CHART_NAME_TAKEN
    assert submit(engine, table, "rename", chart_id=first, name=" C ").error is None
    assert names(engine, table) == ["C", "B"]
    gone = submit(engine, table, "rename", chart_id="gone", name="D")
    assert error_code(gone) is ErrorCode.CHART_NOT_FOUND


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"name": "  "}, ErrorCode.INVALID_PARAMETERS),
        ({"chart": {**BAR, "x": "gone"}}, ErrorCode.COLUMN_NOT_FOUND),
        ({"chart": {"kind": "histogram", "x": "city"}}, ErrorCode.INVALID_CHART),
        (
            {"filters": [{"operator": "ge", "column": "n", "value": "x"}]},
            ErrorCode.INVALID_FILTER,
        ),
    ],
)
def test_only_working_charts_are_saved(
    engine: Engine, table: str, changes: dict[str, JsonValue], code: ErrorCode
) -> None:
    """A chart that cannot be drawn is refused at once."""
    wanted: dict[str, JsonValue] = {"name": "A", "chart": BAR, **changes}
    assert error_code(submit(engine, table, "save", **wanted)) is code
    assert names(engine, table) == []


def test_only_the_user_saves(engine: Engine, table: str) -> None:
    """The AI may draw charts but not keep them."""
    request = engine.request("chart.save", {"name": "A", "chart": BAR}, table, 1)
    assert engine.refusal_for_ai(request) is ErrorCode.APPROVAL_REQUIRED
