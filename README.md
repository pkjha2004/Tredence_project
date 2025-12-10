# Mini Agent Workflow Engine

A small but well-structured workflow/graph engine built with FastAPI.
It models an "agent" as a set of nodes connected by edges, sharing a
mutable state dictionary. Nodes are implemented as Python functions
("tools") registered in a global tool registry.

This project is designed to showcase clean Python structure, async
programming, and API design for the AI Engineering internship
assignment.

## Features

- **Nodes**: Python functions that read and mutate a shared `state` dict.
- **State**: Plain dictionary passed between nodes and exposed via APIs.
- **Edges / Graphs**:
  - `GraphDefinition` wires nodes together via `default_next` pointers.
  - Use `state["__next_node__"]` inside a node to override the next node
    at runtime (branching and looping).
- **Branching**:
  - Any node can set `state["__next_node__"]` to the name of another
    node, to implement conditional routing.
- **Looping**:
  - Nodes can point `default_next` back to an earlier node, or set
    `state["__next_node__"]` dynamically to create loops.
- **Tool registry**:
  - Global `ToolRegistry` that maps string names to callables.
  - Simple decorator `@tool_registry.tool()` for registration.
- **FastAPI endpoints**:
  - `POST /graph/create` – define a new graph at runtime.
  - `POST /graph/run` – run a graph synchronously or asynchronously.
  - `GET /graph/state/{run_id}` – inspect state and logs for a run.
- **Async execution**:
  - Core engine (`GraphEngine.execute_run`) is fully async.
  - `/graph/run` can schedule background execution with `synchronous=false`.
- **Execution logs**:
  - Each node execution produces a `StepLog` (timestamped input/output
    snapshot) stored on the run.

## Project Structure

```text
app/
  __init__.py
  main.py                 # FastAPI app factory & wiring
  core/
    models.py             # Pydantic models for graphs, runs, logs, API
    registry.py           # Tool registry
    storage.py            # In-memory storage for graphs & runs
    graph_engine.py       # Async workflow engine
  api/
    routes_graph.py       # FastAPI routes for graph management
  workflows/
    code_review.py        # Example Code Review mini-agent workflow
requirements.txt
README.md
```

## Running the API

1. **Install dependencies** (preferably in a virtual environment):

   ```bash
   pip install -r requirements.txt
   ```

2. **Start the server** from the project root:

   ```bash
   uvicorn app.main:app --reload
   ```

3. Open the interactive docs in your browser:

   - Swagger UI: http://127.0.0.1:8000/docs
   - ReDoc: http://127.0.0.1:8000/redoc

4. Quick health check:

   ```bash
   curl http://127.0.0.1:8000/health
   ```

## Example Workflow: Code Review Mini-Agent

The sample workflow demonstrates Option A (Code Review Mini-Agent).
It is pre-registered on startup with the ID `code_review_v1`.

### Nodes

1. **`extract_functions`**
   - Parses `state["code"]` using Python's `ast`.
   - Extracts top-level function definitions with basic metadata:
     name, start/end line, and length.
   - Stores the result in `state["functions"]`.

2. **`check_complexity`**
   - Walks the AST and computes a rough cyclomatic complexity score per
     function by counting control-flow nodes (`if`, `for`, `while`,
     `try`, `with`, boolean operations).
   - Stores metrics in `state["metrics"]["complexity_per_func"]` and
     `state["metrics"]["avg_complexity"]`.

3. **`detect_basic_issues`**
   - Purely rule-based checks (no ML):
     - File too long (> 200 lines).
     - Function too long (> 50 lines).
     - Too many parameters (> 5).
   - Appends human-readable issue descriptions to `state["issues"]` and
     sets `state["metrics"]["issue_count"]`.

4. **`suggest_improvements`**
   - Converts raw metrics and issues into higher-level suggestions in
     `state["suggestions"]`.
   - Computes a simple heuristic quality score in
     `state["metrics"]["quality_score"]`:
     - Start from `1.0`.
     - Subtract `0.05` per issue (capped at `0.5`).
     - Subtract `0.1` if average complexity > 5.

5. **`review_decision`**
   - Implements **branching + looping**:
     - Reads `quality_score`, `quality_threshold` (default `0.8`),
       `max_loops` (default `3`), and `loop_index`.
     - If `quality_score >= threshold` **or** `loop_index >= max_loops`, it
       sets `state["decision"] = "stop"` and terminates (no next node).
     - Otherwise, it increments `loop_index`, sets
       `state["decision"] = "refine"` and `state["__next_node__"] = "detect_basic_issues"`,
       sending control back to the earlier node. This demonstrates a
       loop controlled purely via shared state.

Node wiring (edges) is defined in `build_default_code_review_graph()`.

### Running the Sample Workflow

1. Start the server (see instructions above).
2. Call `POST /graph/run` with the built-in graph id `code_review_v1`:

   ```bash
   curl -X POST "http://127.0.0.1:8000/graph/run" \
     -H "Content-Type: application/json" \
     -d '{
       "graph_id": "code_review_v1",
       "initial_state": {
         "code": "def add(a, b):\n    return a + b\n",
         "quality_threshold": 0.8,
         "max_loops": 3
       },
       "synchronous": true
     }'
   ```

3. The response includes:
   - `final_state`: shared state after the run (issues, suggestions,
     metrics, decision, loop count).
   - `log`: a list of step logs, one per node execution, with timestamps
     and state snapshots.

You can also run asynchronously:

```bash
curl -X POST "http://127.0.0.1:8000/graph/run" \
  -H "Content-Type: application/json" \
  -d '{
    "graph_id": "code_review_v1",
    "initial_state": {"code": "def foo(x):\n    if x: return 1\n    else: return 0\n"},
    "synchronous": false
  }'
```

This immediately returns a `run_id`. You can then poll the run state:

```bash
curl "http://127.0.0.1:8000/graph/state/{run_id}"
```

## Defining Custom Workflows via API

You can define your own workflow graphs at runtime by calling
`POST /graph/create`.

The payload shape matches `GraphCreateRequest`:

```json
{
  "start_node": "extract_functions",
  "nodes": [
    {"name": "extract_functions", "tool_name": "extract_functions", "default_next": "check_complexity"},
    {"name": "check_complexity", "tool_name": "check_complexity", "default_next": null}
  ]
}
```

Notes:

- `tool_name` must be the name of a registered tool in the `ToolRegistry`.
- You can reuse the built-in tools or register new ones in code.
- `default_next` defines the static edge; runtime branching is done via
  `state["__next_node__"]`.

The response is:

```json
{"graph_id": "<generated-uuid>"}
```

You can then run your new graph with `POST /graph/run` by passing this
`graph_id`.

## What Could Be Improved With More Time

If given more time, I would extend this project with:

1. **Persistent Storage**
   - Replace the in-memory `InMemoryStorage` with a pluggable repository
     interface and implement a SQLite/Postgres backend for graphs and
     runs.

2. **Typed State**
   - Allow graphs to declare a Pydantic model for state instead of a
     bare dict, enabling validation and better auto-complete.

3. **WebSocket Streaming**
   - Add a `/graph/stream/{run_id}` WebSocket endpoint that pushes each
     `StepLog` as soon as it is appended, so clients can follow progress
     live.

4. **Tool Metadata & Introspection**
   - Extend `ToolRegistry` to store metadata such as description,
     expected inputs/outputs, and example usage, and expose them via an
     introspection API.

5. **Graph Visualization**
   - Export graphs as DOT/JSON graph descriptions that can be visualized
     in a simple frontend.

6. **Error Handling & Retries**
   - Per-node retry policies and failure handling strategies
     ("fail-fast", "skip", "compensate").

7. **Test Suite**
   - Unit tests for the engine, registry, and workflows using pytest.
   - Contract tests for API endpoints with `httpx` and FastAPI's
     `TestClient`.

Even without those extensions, the current implementation keeps the
engine small, readable, and easy to extend while demonstrating
state-driven transitions, branching, looping, and clean async API
integration.
