from __future__ import annotations

import copy
from datetime import datetime
from typing import Dict, Optional
from uuid import uuid4

from .models import GraphDefinition, RunState, RunStatus


class InMemoryStorage:
    """Simple in-memory storage for graphs and runs.

    This keeps the implementation focused on core engine logic. It can be
    swapped out for a database-backed storage without changing the engine.
    """

    def __init__(self) -> None:
        self._graphs: Dict[str, GraphDefinition] = {}
        self._runs: Dict[str, RunState] = {}

    # --- Graph operations ---

    def add_graph(self, graph: GraphDefinition) -> None:
        self._graphs[graph.id] = graph

    def create_graph(self, start_node: str, nodes: Dict[str, GraphDefinition.__fields__['nodes'].type_.__args__[1]]) -> GraphDefinition:  # type: ignore[valid-type]
        """Create and register a new graph.

        The slightly awkward type annotation above lets us reuse the
        NodeConfig type from GraphDefinition.nodes without importing it here.
        It's purely cosmetic; the code works fine without it.
        """

        graph_id = str(uuid4())
        graph = GraphDefinition(id=graph_id, start_node=start_node, nodes=nodes)
        self.add_graph(graph)
        return graph

    def get_graph(self, graph_id: str) -> Optional[GraphDefinition]:
        return self._graphs.get(graph_id)

    # --- Run operations ---

    def create_run(self, graph_id: str, initial_state: Optional[dict] = None, *, start_node: str) -> RunState:
        now = datetime.utcnow()
        run_id = str(uuid4())
        run = RunState(
            id=run_id,
            graph_id=graph_id,
            status=RunStatus.PENDING,
            current_node=start_node,
            state=copy.deepcopy(initial_state or {}),
            log=[],
            error=None,
            created_at=now,
            updated_at=now,
        )
        self._runs[run_id] = run
        return run

    def get_run(self, run_id: str) -> Optional[RunState]:
        return self._runs.get(run_id)

    def update_run(self, run: RunState) -> None:
        run.updated_at = datetime.utcnow()
        self._runs[run.id] = run

    def list_runs(self) -> Dict[str, RunState]:
        return dict(self._runs)
