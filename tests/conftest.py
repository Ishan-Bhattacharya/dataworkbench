"""Shared fixtures."""

from collections.abc import Callable, Generator
from functools import partial
from pathlib import Path

import polars as pl
import pytest

from tests.engine import JOBS, Engine, open_engine


@pytest.fixture(scope="session", autouse=True)
def workers() -> Generator[None]:
    """End the shared worker processes after the last test."""
    yield
    JOBS.close()


@pytest.fixture
def engine(tmp_path: Path) -> Generator[Engine]:
    """Provide an engine over an empty workspace."""
    opened = open_engine(tmp_path / "workspace")
    yield opened
    opened.close()


@pytest.fixture
def load(engine: Engine, tmp_path: Path) -> Callable[[pl.DataFrame], str]:
    """Import tables by way of files in the test's own folder."""
    return partial(engine.load_table, tmp_path)
