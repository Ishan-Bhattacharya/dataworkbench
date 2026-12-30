"""Tests for the placeholder entry point."""

import runpy
from pathlib import Path

import pytest

MAIN = Path(__file__).parent.parent / "main.py"


def test_running_the_script_prints_a_greeting(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Running main.py writes one greeting line."""
    _ = runpy.run_path(str(MAIN), run_name="__main__")
    assert capsys.readouterr().out == "Hello from dataworkbench!\n"
