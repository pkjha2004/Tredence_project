from __future__ import annotations

from fastapi import FastAPI

from app.api.routes_graph import router as graph_router
from app.core.graph_engine import GraphEngine
from app.core.registry import tool_registry
from app.core.storage import InMemoryStorage
from app.workflows.code_review import build_default_code_review_graph


def create_app() -> FastAPI:
    """Application factory to make testing and reuse easier."""

    app = FastAPI(title="Mini Agent Workflow Engine", version="0.1.0")

    # Core engine singletons attached to app.state for easy access in routes.
    storage = InMemoryStorage()
    engine = GraphEngine(storage=storage, registry=tool_registry)

    app.state.storage = storage
    app.state.engine = engine

    # Register example workflow graph on startup.
    @app.on_event("startup")
    async def _init_default_graph() -> None:  # pragma: no cover - simple wiring
        default_graph = build_default_code_review_graph()
        # If a graph with the same id already exists, we just overwrite it.
        storage.add_graph(default_graph)

    app.include_router(graph_router)

    @app.get("/health")
    async def healthcheck() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
