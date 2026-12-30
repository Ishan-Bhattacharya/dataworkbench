"""The questions a test can answer, free of SciPy so the engine can load it."""

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import AllowInfNan, Field, StrictFloat, StrictInt

from dataworkbench.contracts import Contract
from dataworkbench.inference.results import Finding
from dataworkbench.view import Scalar

type Number = StrictInt | Annotated[StrictFloat, AllowInfNan(allow_inf_nan=False)]
type SingleTest = Literal["t", "wilcoxon"]
type TwoTest = Literal["welch", "student", "mann_whitney"]
type ManyTest = Literal["welch_anova", "kruskal"]
type CategoryTest = Literal["chi_square", "fisher"]
type NumberTest = Literal["pearson", "spearman"]


class OneAverage(Contract):
    """Ask whether an average differs from a value."""

    kind: Literal["one_average"]
    column: str
    value: Number
    test: SingleTest = "t"


class TwoGroups(Contract):
    """Ask whether two groups differ."""

    kind: Literal["two_groups"]
    column: str
    group: str
    first: Scalar
    second: Scalar
    test: TwoTest = "welch"


class ManyGroups(Contract):
    """Ask whether three or more groups differ."""

    kind: Literal["many_groups"]
    column: str
    group: str
    test: ManyTest = "welch_anova"


class Paired(Contract):
    """Ask whether a value changed between two columns."""

    kind: Literal["paired"]
    first: str
    second: str
    test: SingleTest = "t"


class TwoCategories(Contract):
    """Ask whether two categories are related."""

    kind: Literal["two_categories"]
    first: str
    second: str
    test: CategoryTest = "chi_square"


class TwoNumbers(Contract):
    """Ask whether two numbers move together."""

    kind: Literal["two_numbers"]
    x: str
    y: str
    test: NumberTest = "pearson"


type Question = Annotated[
    OneAverage | TwoGroups | ManyGroups | Paired | TwoCategories | TwoNumbers,
    Field(discriminator="kind"),
]


@dataclass(frozen=True)
class Columns:
    """The columns a question needs, numbers before categories."""

    numbers: list[str]
    categories: list[str]

    @property
    def names(self) -> list[str]:
        """Return every column in the order the tests expect."""
        return [*self.numbers, *self.categories]


class Answer(Contract):
    """A finding, the rows behind it, and what was left out."""

    used_rows: int
    finding: Finding
    notes: list[str]


def columns_of(question: Question) -> Columns:
    """Tell which columns hold numbers and which form groups."""
    match question:
        case OneAverage():
            found = Columns([question.column], [])
        case TwoGroups() | ManyGroups():
            found = Columns([question.column], [question.group])
        case Paired():
            found = Columns([question.first, question.second], [])
        case TwoCategories():
            found = Columns([], [question.first, question.second])
        case TwoNumbers():
            found = Columns([question.x, question.y], [])
    return found
