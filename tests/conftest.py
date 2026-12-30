"""Shared fixtures."""

from collections.abc import Generator
from pathlib import Path

import pytest

from tests.engine import Engine, open_engine


@pytest.fixture
def engine(tmp_path: Path) -> Generator[Engine]:
    """Provide an engine over an empty workspace."""
    opened = open_engine(tmp_path / "workspace")
    yield opened
    opened.metadata.close()
