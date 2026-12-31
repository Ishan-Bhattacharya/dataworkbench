"""A block of cells is counted and added up as the grid shows it."""

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
from pydantic import JsonValue

from dataworkbench.contracts import ErrorCode, OperationResult
from dataworkbench.operations.describe_range import RangeData
from tests.engine import Engine, error_code

LARGE = 2**62
TABLE = pl.DataFrame({
    "qty": [5, 3, None, 1],
    "price": [0.5, math.nan, 2.5, 1.0],
    "large": [LARGE, LARGE, LARGE, 1],
    "money": [Decimal("0.10"), Decimal("0.20"), Decimal("0.30"), None],
    "name": ["a", None, "c", "d"],
    "day": [date(2024, 1, day) for day in (3, 1, 2, 4)],
    "due": [date(2025, 1, 1), None, None, None],
    "at": [datetime(2024, 1, 1, hour, tzinfo=UTC) for hour in range(4)],
    "endless": [math.inf, -math.inf, 1.0, 2.0],
})


@dataclass(frozen=True)
class Ranges:
    """The example table, asked about blocks of cells."""

    engine: Engine
    dataset: str

    def submit(
        self, columns: list[JsonValue], first: int, rows: int, **view: JsonValue
    ) -> OperationResult:
        """Ask about a block."""
        asked = {"columns": columns, "offset": first, "limit": rows, **view}
        return self.engine.interconnect.submit(
            self.engine.request("dataset.describe_range", asked, self.dataset, 1)
        )

    def describe(
        self, columns: list[JsonValue], first: int, rows: int, **view: JsonValue
    ) -> RangeData:
        """Describe a block that must be accepted."""
        found = self.submit(columns, first, rows, **view)
        return RangeData.model_validate(found.data)


@pytest.fixture
def ranges(engine: Engine, tmp_path: Path) -> Ranges:
    """Open the example table."""
    return Ranges(engine, engine.load_table(tmp_path, TABLE))


def test_numbers_of_several_columns_are_added(ranges: Ranges) -> None:
    """Text is counted as filled but not added."""
    found = ranges.describe(["qty", "price", "name"], 0, 3)
    assert (found.rows, found.cells, found.filled) == (3, 9, 6)
    assert (found.blank, found.nan) == (2, 1)
    assert found.numbers is not None
    assert (found.numbers.count, found.numbers.sum) == (4, 11.0)
    assert found.numbers.mean == 2.75
    assert (found.numbers.minimum, found.numbers.maximum) == (0.5, 5)


def test_exact_numbers_stay_exact(ranges: Ranges) -> None:
    """Whole and fixed-point numbers are not added as floats."""
    whole = ranges.describe(["large"], 0, 4).numbers
    assert whole is not None
    assert whole.sum == str(3 * LARGE + 1)
    both = ranges.describe(["qty", "money"], 0, 4).numbers
    assert both is not None
    assert both.sum == "9.60"
    assert both.mean == pytest.approx(1.6)


def test_the_range_follows_sorting_and_filters(ranges: Ranges) -> None:
    """The block is the one on screen, not the one in the file."""
    sort: JsonValue = [{"column": "qty", "descending": True}]
    top = ranges.describe(["qty"], 0, 2, sort=sort).numbers
    assert top is not None
    assert top.sum == 8
    small: JsonValue = [{"column": "qty", "operator": "lt", "value": 5}]
    kept = ranges.describe(["qty"], 0, 4, filters=small, sort=sort)
    assert (kept.rows, kept.cells) == (2, 2)
    assert kept.numbers is not None
    assert kept.numbers.maximum == 3


def test_dates_have_an_extent(ranges: Ranges) -> None:
    """Dates and moments cannot be compared with each other."""
    days = ranges.describe(["day", "due", "qty"], 0, 2).dates
    assert days is not None
    assert (days.count, days.earliest, days.latest) == (3, "2024-01-01", "2025-01-01")
    mixed = ranges.submit(["day", "at"], 0, 2)
    assert RangeData.model_validate(mixed.data).dates is None
    assert "different kinds" in mixed.warnings[0]


def test_nothing_to_add_is_missing(ranges: Ranges) -> None:
    """Text and blanks have no sum, and opposite infinities no average."""
    assert ranges.describe(["name"], 0, 4).numbers is None
    assert ranges.describe(["qty"], 2, 1).numbers is None
    assert ranges.describe(["due"], 1, 2).dates is None
    assert ranges.describe(["qty"], 9, 1).cells == 0
    endless = ranges.submit(["endless"], 0, 4)
    numbers = RangeData.model_validate(endless.data).numbers
    assert numbers is not None
    assert (numbers.sum, numbers.mean) == (None, None)
    assert "infinite" in endless.warnings[0]


def test_unknown_columns_are_refused(ranges: Ranges) -> None:
    """A range needs columns that exist."""
    assert error_code(ranges.submit(["gone"], 0, 1)) == ErrorCode.COLUMN_NOT_FOUND
    assert error_code(ranges.submit([], 0, 1)) == ErrorCode.INVALID_PARAMETERS
