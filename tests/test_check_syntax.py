"""Tests for the syntax gate."""

import sys
from pathlib import Path

import pytest

from scripts.check_syntax import check, main

TWINS = '''def first(a: int) -> int:
    """One."""
    return a + 1


def second(a: int) -> int:
    return a + 1
'''


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("x = 1 if True else 2\n", "banned conditional expression"),
        ("x = lambda: 1\n", "banned lambda"),
        ("print(x := 1)\n", "banned assignment expression"),
        (TWINS, "second duplicates"),
    ],
)
def test_reports_violation(tmp_path: Path, source: str, message: str) -> None:
    """Each banned construct produces one message."""
    _ = (tmp_path / "bad.py").write_text(source)
    problems = check(tmp_path)
    assert len(problems) == 1
    assert message in problems[0]


@pytest.mark.parametrize(
    "body",
    [
        "...",
        "pass",
        '"""Only a docstring."""',
        "raise NotImplementedError",
        'raise NotImplementedError("later")',
    ],
)
def test_reports_stub(tmp_path: Path, body: str) -> None:
    """A function that does nothing is a stub."""
    _ = (tmp_path / "bad.py").write_text(f"def later():\n    {body}\n")
    problems = check(tmp_path)
    assert len(problems) == 1
    assert "stub later" in problems[0]


@pytest.mark.parametrize(
    "source",
    [
        "class A:\n    @abstractmethod\n    def run(self): ...\n",
        "class A:\n    @abc.abstractmethod\n    def run(self): ...\n",
        "@typing.overload\ndef run(a: int): ...\n",
        "class A(Protocol):\n    def run(self): ...\n",
        "class A(typing.Protocol[T]):\n    def run(self): ...\n",
        "def run():\n    raise ValueError\n",
    ],
)
def test_allows_declarations(tmp_path: Path, source: str) -> None:
    """Interface declarations and real error paths are not stubs."""
    _ = (tmp_path / "good.py").write_text(source)
    assert check(tmp_path) == []


@pytest.mark.parametrize("folder", [".venv", "node_modules", "databench-dev"])
def test_skips_vendored_folders(tmp_path: Path, folder: str) -> None:
    """Third-party and hidden folders are not checked."""
    (tmp_path / folder).mkdir()
    _ = (tmp_path / folder / "bad.py").write_text("x = lambda: 1\n")
    assert check(tmp_path) == []


@pytest.mark.parametrize(("source", "code"), [("x = 1\n", 0), ("x = lambda: 1\n", 1)])
def test_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, code: int
) -> None:
    """The command fails only when there are violations."""
    _ = (tmp_path / "module.py").write_text(source)
    monkeypatch.setattr(sys, "argv", ["check_syntax", str(tmp_path)])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == code
