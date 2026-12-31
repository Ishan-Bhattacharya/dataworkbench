"""One cell is compared with the filled cells of its column in the filtered rows."""

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.describe_cell import CellData, MomentPlace, NumberPlace
from dataworkbench.operations.profile_column import ProfileData
from tests.engine import Engine, error_code

LARGE = 2**62
TABLE = pl.DataFrame({
    "ok": [True, True, False, None, True, True, True, True],
    "price": [10, 12, 11, 13, 12, None, 500, 9],
    "region": ["East", "east ", "West", "East", " EAST", None, "Ea  st", "ea st"],
    "noisy": [1.0, math.nan, 3.0, None, 2.0, math.nan, 4.0, 5.0],
    "endless": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, math.inf],
    "same": [7] * 8,
    "large": [LARGE + step for step in range(8)],
    "widest": pl.Series([2**127 - 1, *range(7)], dtype=pl.Int128),
    "money": [Decimal("0.10")] * 7 + [Decimal("0.30")],
    "day": [date(2024, 1, day) for day in (1, 2, 2, 4, 8, 9, 10, 31)],
    "at": [datetime(2024, 1, 1, hour, tzinfo=UTC) for hour in range(8)],
    "clock": [time(hour) for hour in range(8)],
    "kind": pl.Series(["b", "a"] * 4, dtype=pl.Categorical),
    "list": [[1]] * 7 + [None],
    "nothing": pl.Series([None] * 8, dtype=pl.Null),
})


@dataclass(frozen=True)
class Cells:
    """The example table in an engine that can be asked about its cells."""

    engine: Engine
    dataset: str

    def ask(
        self, operation: str, column: str, **parameters: JsonValue
    ) -> OperationResult:
        """Submit a request about a column."""
        asked = {"column": column, **parameters}
        request = self.engine.request(operation, asked, self.dataset, 1)
        return self.engine.interconnect.submit(request)

    def submit(self, column: str, row: int, *filters: JsonValue) -> OperationResult:
        """Ask about one cell."""
        return self.ask(
            "dataset.describe_cell", column, row_id=row, filters=list(filters)
        )

    def describe(self, column: str, row: int, *filters: JsonValue) -> CellData:
        """Describe a cell that must exist."""
        return CellData.model_validate(self.submit(column, row, *filters).data)

    def number(self, column: str, row: int) -> NumberPlace:
        """Describe a cell that must hold a number."""
        found = self.describe(column, row).number
        assert found is not None
        return found

    def moment(self, column: str, row: int) -> MomentPlace:
        """Describe a cell that must hold a date."""
        found = self.describe(column, row).moment
        assert found is not None
        return found


@pytest.fixture
def cells(engine: Engine, tmp_path: Path) -> Cells:
    """Import the example table."""
    return Cells(engine, engine.load_table(tmp_path, TABLE))


def test_a_number_is_placed_among_the_others(cells: Cells) -> None:
    """The figures match the ones worked out by hand from seven prices."""
    found = cells.describe("price", 6)
    assert (found.value, found.matching_rows, found.count) == (500, 8, 7)
    assert (found.equal, found.below, found.above) == (1, 6, 0)
    assert found.percentile == pytest.approx(100 * 6.5 / 7)
    assert found.number is not None
    assert found.number.from_mean == pytest.approx(500 - 81)
    assert found.number.from_median == 488
    assert found.number.deviations == pytest.approx(419 / 184.7746, abs=1e-4)
    assert (found.number.low, found.number.high) == (7.5, 15.5)
    assert found.number.outlier == "high"


def test_the_middle_value_is_at_percentile_50(cells: Cells) -> None:
    """Equal values share their place."""
    assert cells.describe("noisy", 2).percentile == 50
    assert cells.describe("same", 0).percentile == 50


def test_outliers_agree_with_the_column_profile(cells: Cells) -> None:
    """Describing every cell finds as many outliers as the profile counts."""
    for column in ("price", "money", "noisy", "large", "widest", "same"):
        asked = cells.ask("dataset.profile_column", column)
        profile = ProfileData.model_validate(asked.data).numeric
        assert profile is not None
        places = [cells.describe(column, row).number for row in range(8)]
        found = [
            cell
            for cell in places
            if cell is not None and cell.outlier in {"low", "high"}
        ]
        assert len(found) == profile.outliers


def test_large_whole_numbers_keep_their_differences(cells: Cells) -> None:
    """Neighbours beyond the precision of Float64 stay apart."""
    found = cells.number("large", 7)
    assert (found.from_mean, found.from_median) == (3.5, 3.5)
    assert cells.describe("large", 7).above == 0
    assert cells.describe("large", 6).above == 1


def test_the_widest_whole_numbers_do_not_wrap(cells: Cells) -> None:
    """The distance of the largest number is positive."""
    found = cells.number("widest", 0)
    assert found.from_median is not None
    assert found.from_median > 1e38


def test_fixed_point_differences_are_exact(cells: Cells) -> None:
    """Money is subtracted before it becomes a float."""
    found = cells.number("money", 7)
    assert found.from_median == 0.2
    assert found.outlier == "high"


def test_filters_choose_the_comparison(cells: Cells) -> None:
    """Only matching rows count."""
    cheap: JsonValue = {"column": "price", "operator": "lt", "value": 12}
    found = cells.describe("price", 2, cheap)
    assert (found.matching_rows, found.count, found.above) == (3, 3, 0)


def test_a_cell_outside_the_filters_is_refused(cells: Cells) -> None:
    """A row that the grid does not show has no place in it."""
    cheap: JsonValue = {"column": "price", "operator": "lt", "value": 12}
    hidden = cells.submit("price", 6, cheap)
    assert error_code(hidden) == ErrorCode.ROW_NOT_FOUND
    missing = cells.submit("price", 99)
    assert error_code(missing) == ErrorCode.ROW_NOT_FOUND
    unknown = cells.submit("nowhere", 0)
    assert error_code(unknown) == ErrorCode.COLUMN_NOT_FOUND


def test_a_blank_cell_reports_blanks(cells: Cells) -> None:
    """The other blanks of the row are counted, and nothing is compared."""
    found = cells.describe("price", 5)
    assert (found.state, found.value, found.equal) == ("blank", None, 1)
    assert (found.blank_in_row, found.columns_in_row) == (3, len(TABLE.columns))
    assert (found.percentile, found.number) == (None, None)


def test_nan_is_not_a_number_to_compare(cells: Cells) -> None:
    """NaN counts the other NaN cells."""
    found = cells.describe("noisy", 1)
    assert (found.state, found.equal, found.count) == ("nan", 2, 5)
    assert (found.percentile, found.number) == (None, None)


def test_missing_figures_say_why(cells: Cells) -> None:
    """Equal, single and infinite values have no standard distance."""
    same = cells.submit("same", 0)
    assert "every value is the same" in same.warnings[0]
    assert cells.number("same", 0).deviations is None
    only: JsonValue = {"column": "price", "operator": "eq", "value": 500}
    single = cells.submit("price", 6, only)
    assert "only filled value" in single.warnings[0]
    endless = cells.submit("endless", 7)
    assert "infinite" in endless.warnings[0]
    place = cells.number("endless", 7)
    assert (place.from_mean, place.from_median) == (None, None)
    assert place.outlier == "high"
    assert cells.number("endless", 0).from_median == -3.5


def test_an_outlier_without_spread_is_explained(cells: Cells) -> None:
    """If the middle half is one value, every other value is an outlier."""
    found = cells.submit("money", 7)
    assert "middle half" in found.warnings[0]
    assert cells.submit("money", 0).warnings == []


def test_a_date_has_neighbours(cells: Cells) -> None:
    """Equal dates are not neighbours, and the ends have only one."""
    found = cells.moment("day", 1)
    assert found.weekday == 2
    assert (found.previous, found.previous_seconds) == ("2024-01-01", 86400)
    assert (found.next, found.next_seconds) == ("2024-01-04", 2 * 86400)
    assert found.from_median_seconds == -4 * 86400
    first = cells.moment("day", 0)
    assert (first.previous, first.previous_seconds) == (None, None)
    later = cells.moment("at", 7)
    assert (later.from_median_seconds, later.next) == (3.5 * 3600, None)


def test_text_finds_near_matches(cells: Cells) -> None:
    """Values that differ only in case or outer and repeated spaces are listed."""
    found = cells.describe("region", 0)
    assert found.text is not None
    assert (found.text.length, found.text.stray_spaces) == (4, False)
    similar = [(item.value, item.count) for item in found.text.similar]
    assert (similar, found.text.similar_values) == ([(" EAST", 1), ("east ", 1)], 2)
    assert (found.equal, found.percentile) == (2, None)
    spaced = cells.describe("region", 6).text
    assert spaced is not None
    assert spaced.stray_spaces
    assert [item.value for item in spaced.similar] == ["ea st"]


def test_other_types_report_what_applies(cells: Cells) -> None:
    """Truth values, categories, times and lists have fewer statistics."""
    truth = cells.describe("ok", 0)
    assert (truth.equal, truth.count, truth.percentile) == (6, 7, None)
    kind = cells.describe("kind", 0)
    assert (kind.value, kind.equal) == ("b", 4)
    clock = cells.describe("clock", 0)
    assert (clock.below, clock.above, clock.moment) == (0, 7, None)
    assert cells.describe("list", 0).equal is None
    assert cells.describe("nothing", 0).equal == 8
