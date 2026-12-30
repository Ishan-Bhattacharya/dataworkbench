"""Start the local engine."""

import argparse
import os
import socket
import sys
from collections.abc import Sequence
from pathlib import Path
from threading import Thread
from typing import BinaryIO

import uvicorn
from fastapi import FastAPI

from dataworkbench.api import create_app
from dataworkbench.jobs import Jobs
from dataworkbench.metadata import MetadataStore
from dataworkbench.storage import Storage

ACCESS_VARIABLE = "DATAWORKBENCH_TOKEN"


class Arguments(argparse.Namespace):
    """Parsed command line."""

    workspace: Path = Path()
    port: int = 0
    managed: bool = False


def parse(argv: Sequence[str]) -> Arguments:
    """Read the workspace folder and port."""
    parser = argparse.ArgumentParser(prog="dataworkbench")
    _ = parser.add_argument("--workspace", type=Path, required=True)
    _ = parser.add_argument("--port", type=int, default=8765)
    _ = parser.add_argument(
        "--managed",
        action="store_true",
        help="print the port, and stop when standard input closes",
    )
    return parser.parse_args(argv, namespace=Arguments())


def private_input() -> BinaryIO:
    """Move standard input to a new handle, leaving an empty one for workers.

    On Windows, SciPy cannot load in a process whose standard input is being read.
    """
    standard = sys.stdin.fileno()
    pipe = os.fdopen(os.dup(standard), "rb")
    with Path(os.devnull).open("rb") as empty:
        _ = os.dup2(empty.fileno(), standard)
    return pipe


def stop_with_parent(pipe: BinaryIO, server: uvicorn.Server, jobs: Jobs) -> None:
    """Stop the server once the process that started it closes the pipe or dies."""
    with pipe:
        _ = pipe.read()
    jobs.close()
    server.should_exit = True


def serve(app: FastAPI, jobs: Jobs, port: int, parent: BinaryIO | None) -> None:
    """Listen on the loopback interface until told to stop."""
    with socket.create_server(("127.0.0.1", port)) as listener:
        server = uvicorn.Server(uvicorn.Config(app, access_log=parent is None))
        if parent is not None:
            _ = sys.stdout.write(f"{listener.getsockname()[1]}\n")
            _ = sys.stdout.flush()
            watched = (parent, server, jobs)
            Thread(target=stop_with_parent, args=watched, daemon=True).start()
        server.run(sockets=[listener])


def main(argv: Sequence[str]) -> None:
    """Open the workspace and serve it on the loopback interface."""
    arguments = parse(argv)
    token = os.environ.get(ACCESS_VARIABLE, "")
    if not token:
        sys.exit(f"Set {ACCESS_VARIABLE} before starting the engine.")
    parent: BinaryIO | None = None
    if arguments.managed:
        parent = private_input()
    storage = Storage(arguments.workspace)
    metadata = MetadataStore(storage.metadata_path)
    jobs = Jobs()
    try:
        jobs.warm()
        app = create_app(storage, metadata, jobs, token)
        serve(app, jobs, arguments.port, parent)
    finally:
        jobs.close()
        metadata.close()
        storage.close()


if __name__ == "__main__":
    main(sys.argv[1:])
