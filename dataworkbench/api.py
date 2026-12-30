"""Authenticated loopback API over the Interconnect."""

import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dataworkbench.contracts import Contract, OperationRequest, OperationResult
from dataworkbench.interconnect import Interconnect
from dataworkbench.jobs import Jobs
from dataworkbench.metadata import MetadataStore
from dataworkbench.operations import build_registry
from dataworkbench.registry import OperationSummary
from dataworkbench.storage import Storage


class Health(Contract):
    """Proof that the engine is ready, and which workspace it holds."""

    status: str
    workspace_id: str


def create_app(
    storage: Storage, metadata: MetadataStore, jobs: Jobs, token: str
) -> FastAPI:
    """Build the API for one open workspace."""
    registry = build_registry()
    interconnect = Interconnect(registry, storage, metadata, jobs)
    bearer = HTTPBearer(auto_error=False)
    expected = token.encode()

    def authenticate(
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> None:
        if sent is None or not secrets.compare_digest(
            sent.credentials.encode(), expected
        ):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED)

    def health() -> Health:
        return Health(status="ready", workspace_id=metadata.workspace_id)

    def list_operations() -> list[OperationSummary]:
        return registry.summaries()

    def submit(request: OperationRequest) -> OperationResult:
        return interconnect.submit(request)

    app = FastAPI(
        title="DataWorkbench engine",
        dependencies=[Depends(authenticate)],
        openapi_url=None,
    )
    app.add_api_route("/health", health, methods=["GET"])
    app.add_api_route("/operations", list_operations, methods=["GET"])
    app.add_api_route("/operations", submit, methods=["POST"])
    return app
