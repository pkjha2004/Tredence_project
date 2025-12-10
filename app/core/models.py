from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class NodeConfig(BaseModel):
    """Configuration for a single node in the workflow graph.

    - name: logical node identifier inside the graph
    - tool_name: name of the registered tool/function to execute
    - default_next: optional default successor node name
    """

    name: str
    tool_name: str
    default_next: Optional[str] = None


class GraphDefinition(BaseModel):
    """In-memory representation of a workflow graph definition."""

    id: str
    start_node: str
    nodes: Dict[str, NodeConfig]


class StepLog(BaseModel):
    """Log entry for a single node execution step in a run."""

    step_index: int
    node_name: str
    started_at: datetime
    finished_at: datetime
    input_state: Dict[str, Any]
    output_state: Dict[str, Any]


class RunStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class RunState(BaseModel):
    """State for a single execution of a graph (a run)."""

    id: str
    graph_id: str
    status: RunStatus = RunStatus.PENDING
    current_node: Optional[str]
    state: Dict[str, Any] = Field(default_factory=dict)
    log: List[StepLog] = Field(default_factory=list)
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ---------- API Schemas ----------


class GraphCreateRequest(BaseModel):
    """Schema for POST /graph/create.

    We reuse NodeConfig so the API closely matches the internal representation.
    """

    nodes: List[NodeConfig]
    start_node: str


class GraphCreateResponse(BaseModel):
    graph_id: str


class RunGraphRequest(BaseModel):
    """Schema for POST /graph/run."""

    graph_id: str
    initial_state: Dict[str, Any] = Field(default_factory=dict)
    # If False, the run is executed asynchronously in the background.
    synchronous: bool = True


class RunGraphResponse(BaseModel):
    run_id: str
    graph_id: str
    status: RunStatus
    final_state: Optional[Dict[str, Any]] = None
    log: Optional[List[StepLog]] = None


class RunStateResponse(BaseModel):
    run_id: str
    graph_id: str
    status: RunStatus
    current_node: Optional[str]
    state: Dict[str, Any]
    log: List[StepLog]
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
