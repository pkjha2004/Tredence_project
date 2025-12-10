from __future__ import annotations

import asyncio
import copy
import inspect
from datetime import datetime
from typing import Any, Dict, Optional

from .models import GraphDefinition, RunState, RunStatus, StepLog
from .registry import ToolRegistry
from .storage import InMemoryStorage


class GraphEngine:
    """Minimal async workflow engine.

    Responsibilities:
    - given a graph + run, execute nodes one-by-one
    - maintain shared mutable state dict
    - support branching by allowing tools to set ``state["__next_node__"]``
    - support looping by pointing ``default_next`` back to earlier nodes
    - record a structured execution log
    """

    def __init__(self, storage: InMemoryStorage, registry: ToolRegistry, *, max_steps: int = 1000) -> None:
        self._storage = storage
        self._registry = registry
        self._max_steps = max_steps

    async def _call_tool(self, name: str, state: Dict[str, Any]) -> None:
        func = self._registry.get(name)
        result = func(state)
        if inspect.isawaitable(result):
            await result

    async def execute_run(self, run_id: str) -> None:
        """Drive a run from its current node until completion or failure.

        This function is fully async and can be scheduled via ``asyncio.create_task``
        for background execution.
        """

        run = self._storage.get_run(run_id)
        if run is None:
            raise ValueError(f"Unknown run_id {run_id}")

        graph = self._storage.get_graph(run.graph_id)
        if graph is None:
            raise ValueError(f"Unknown graph_id {run.graph_id}")

        if run.current_node is None:
            # Nothing to execute.
            return

        run.status = RunStatus.RUNNING
        self._storage.update_run(run)

        steps = 0
        while run.current_node is not None and steps < self._max_steps:
            node_name = run.current_node
            node_cfg = graph.nodes.get(node_name)
            if node_cfg is None:
                run.status = RunStatus.FAILED
                run.error = f"Node '{node_name}' not found in graph '{graph.id}'"
                self._storage.update_run(run)
                return

            started_at = datetime.utcnow()
            input_snapshot = copy.deepcopy(run.state)

            try:
                await self._call_tool(node_cfg.tool_name, run.state)
            except Exception as exc:  # pragma: no cover - defensive
                run.status = RunStatus.FAILED
                run.error = f"Error in node '{node_name}': {exc!r}"
                finished_at = datetime.utcnow()
                run.log.append(
                    StepLog(
                        step_index=len(run.log),
                        node_name=node_name,
                        started_at=started_at,
                        finished_at=finished_at,
                        input_state=input_snapshot,
                        output_state=copy.deepcopy(run.state),
                    )
                )
                self._storage.update_run(run)
                return

            finished_at = datetime.utcnow()

            # Determine next node: explicit override from state takes precedence.
            explicit_next: Optional[str] = run.state.pop("__next_node__", None)
            next_node: Optional[str] = explicit_next or node_cfg.default_next

            run.log.append(
                StepLog(
                    step_index=len(run.log),
                    node_name=node_name,
                    started_at=started_at,
                    finished_at=finished_at,
                    input_state=input_snapshot,
                    output_state=copy.deepcopy(run.state),
                )
            )

            run.current_node = next_node
            steps += 1
            self._storage.update_run(run)

        if steps >= self._max_steps:
            run.status = RunStatus.FAILED
            run.error = f"Max steps limit ({self._max_steps}) reached"
        else:
            run.status = RunStatus.COMPLETED
        self._storage.update_run(run)
