"""Start the local engine."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from dataworkbench.api import create_app
from dataworkbench.metadata import MetadataStore
from dataworkbench.storage import Storage

ACCESS_VARIABLE = "DATAWORKBENCH_TOKEN"


class Arguments(argparse.Namespace):
    """Parsed command line."""

    workspace: Path = Path()
    port: int = 0


def parse(argv: Sequence[str]) -> Arguments:
    """Read the workspace folder and port."""
    parser = argparse.ArgumentParser(prog="dataworkbench")
    _ = parser.add_argument("--workspace", type=Path, required=True)
    _ = parser.add_argument("--port", type=int, default=8765)
    return parser.parse_args(argv, namespace=Arguments())


def main(argv: Sequence[str]) -> None:
    """Open the workspace and serve it on the loopback interface."""
    arguments = parse(argv)
    token = os.environ.get(ACCESS_VARIABLE, "")
    if not token:
        sys.exit(f"Set {ACCESS_VARIABLE} before starting the engine.")
    storage = Storage(arguments.workspace)
    metadata = MetadataStore(storage.metadata_path)
    try:
        app = create_app(storage, metadata, token)
        uvicorn.run(app, host="127.0.0.1", port=arguments.port)
    finally:
        metadata.close()
        storage.close()


if __name__ == "__main__":
    main(sys.argv[1:])
