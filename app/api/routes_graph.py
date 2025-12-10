from __future__ import annotations

import asyncio
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request

from app.core.graph_engine import GraphEngine
from app.core.models import (
    GraphCreateRequest,
    GraphCreateResponse,
    RunGraphRequest,
    RunGraphResponse,
    RunStateResponse,
    RunStatus,
)
from app.core.storage import InMemoryStorage


router = APIRouter(prefix="/graph", tags=["graph"])


def _get_storage(request: Request) -> InMemoryStorage:
    return request.app.state.storage  # type: ignore[attr-defined]


def _get_engine(request: Request) -> GraphEngine:
    return request.app.state.engine  # type: ignore[attr-defined]


@router.post("/create", response_model=GraphCreateResponse)
async def create_graph(payload: GraphCreateRequest, request: Request) -> GraphCreateResponse:
    """Create a new graph at runtime.

    This lets you define arbitrary workflows beyond the built-in code review
    example. Nodes reference tools by their registered names.
    """

    storage = _get_storage(request)

    nodes_by_name = {n.name: n for n in payload.nodes}
    if payload.start_node not in nodes_by_name:
        raise HTTPException(status_code=400, detail="start_node must be one of the node names")

    graph = storage.create_graph(start_node=payload.start_node, nodes=nodes_by_name)
    return GraphCreateResponse(graph_id=graph.id)


@router.post("/run", response_model=RunGraphResponse)
async def run_graph(payload: RunGraphRequest, request: Request) -> RunGraphResponse:
    """Execute a graph run either synchronously or in the background."""

    storage = _get_storage(request)
    engine = _get_engine(request)

    graph = storage.get_graph(payload.graph_id)
    if graph is None:
        raise HTTPException(status_code=404, detail=f"Graph '{payload.graph_id}' not found")

    run = storage.create_run(graph_id=graph.id, initial_state=payload.initial_state, start_node=graph.start_node)

    if payload.synchronous:
        await engine.execute_run(run.id)
        # Reload to get final state after execution.
        run = storage.get_run(run.id)
        assert run is not None
        return RunGraphResponse(
            run_id=run.id,
            graph_id=run.graph_id,
            status=run.status,
            final_state=run.state,
            log=run.log,
        )

    # Async: schedule background task and return immediately.
    asyncio.create_task(engine.execute_run(run.id))
    return RunGraphResponse(
        run_id=run.id,
        graph_id=run.graph_id,
        status=run.status,
        final_state=None,
        log=None,
    )


@router.get("/state/{run_id}", response_model=RunStateResponse)
async def get_run_state(run_id: str, request: Request) -> RunStateResponse:
    """Inspect the current state and log of an existing run."""

    storage = _get_storage(request)
    run = storage.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    return RunStateResponse(
        run_id=run.id,
        graph_id=run.graph_id,
        status=run.status,
        current_node=run.current_node,
        state=run.state,
        log=run.log,
        error=run.error,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )
