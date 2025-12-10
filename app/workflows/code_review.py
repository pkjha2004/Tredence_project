from __future__ import annotations

import ast
from typing import Any, Dict, List

from app.core.models import GraphDefinition, NodeConfig
from app.core.registry import tool_registry


def _ensure_meta(state: Dict[str, Any]) -> None:
    state.setdefault("issues", [])
    state.setdefault("suggestions", [])
    state.setdefault("metrics", {})


@tool_registry.tool("extract_functions")
def extract_functions(state: Dict[str, Any]) -> None:
    """Extract top-level function definitions from Python source code.

    Expects ``state["code"]`` to contain a Python source string. Populates
    ``state["functions"]`` with basic metadata (name, start/end line, length).
    """

    _ensure_meta(state)
    code = state.get("code", "")
    try:
        tree = ast.parse(code)
    except SyntaxError:
        state.setdefault("issues", []).append("Code has syntax errors; unable to parse.")
        state["functions"] = []
        return

    functions: List[Dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            end_lineno = getattr(node, "end_lineno", node.lineno)
            length = end_lineno - node.lineno + 1
            functions.append(
                {
                    "name": node.name,
                    "lineno": node.lineno,
                    "end_lineno": end_lineno,
                    "length": length,
                }
            )
    state["functions"] = functions


@tool_registry.tool("check_complexity")
def check_complexity(state: Dict[str, Any]) -> None:
    """Compute a very rough complexity metric per function.

    We count control-flow nodes (If, For, While, Try, BoolOp, With) as
    contributing to cyclomatic complexity.
    """

    _ensure_meta(state)
    code = state.get("code", "")
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # Error already handled in extract_functions.
        return

    complexity_per_func: Dict[str, int] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            current_name = node.name
            score = 1  # base complexity
            for inner in ast.walk(node):
                if isinstance(inner, (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.BoolOp)):
                    score += 1
            complexity_per_func[current_name] = score

    state["metrics"]["complexity_per_func"] = complexity_per_func
    if complexity_per_func:
        avg_complexity = sum(complexity_per_func.values()) / len(complexity_per_func)
    else:
        avg_complexity = 0.0
    state["metrics"]["avg_complexity"] = avg_complexity


@tool_registry.tool("detect_basic_issues")
def detect_basic_issues(state: Dict[str, Any]) -> None:
    """Detect simple, fully rule-based code smells.

    Rules (all deterministic, no ML):
    - file is too long (> 200 lines)
    - function is too long (> 50 lines)
    - too many function arguments (> 5)
    """

    _ensure_meta(state)
    code = state.get("code", "")
    lines = code.splitlines()

    if len(lines) > 200:
        state["issues"].append("File is quite long (>200 lines); consider splitting into modules.")

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            end_lineno = getattr(node, "end_lineno", node.lineno)
            length = end_lineno - node.lineno + 1
            if length > 50:
                state["issues"].append(
                    f"Function '{node.name}' is long ({length} lines); consider refactoring into helpers."
                )
            if len(node.args.args) > 5:
                state["issues"].append(
                    f"Function '{node.name}' has many parameters ({len(node.args.args)}); consider grouping into a config object."
                )

    state["metrics"]["issue_count"] = len(state["issues"])


@tool_registry.tool("suggest_improvements")
def suggest_improvements(state: Dict[str, Any]) -> None:
    """Generate textual suggestions and compute a simple quality score.

    The quality score is purely heuristic:
    - start from 1.0
    - subtract 0.05 per basic issue (capped)
    - subtract 0.05 if average complexity > 5
    """

    _ensure_meta(state)
    metrics = state.get("metrics", {})
    issue_count = int(metrics.get("issue_count", len(state["issues"])))
    avg_complexity = float(metrics.get("avg_complexity", 0.0))

    suggestions = state["suggestions"]

    if issue_count == 0:
        suggestions.append("No obvious issues detected. Great job keeping the code clean and small.")
    else:
        suggestions.append(
            f"Address the {issue_count} reported issue(s) starting with the longest functions and most complex areas."
        )
    if avg_complexity > 5:
        suggestions.append("Reduce cyclomatic complexity by extracting smaller helper functions and early returns.")

    # Extremely simple scoring; just to drive the loop.
    score = 1.0
    score -= min(0.5, 0.05 * issue_count)
    if avg_complexity > 5:
        score -= 0.1

    score = max(0.0, min(1.0, score))
    state["metrics"]["quality_score"] = score


@tool_registry.tool("review_decision")
def review_decision(state: Dict[str, Any]) -> None:
    """Decide whether another refinement loop is needed.

    This node demonstrates branching + looping. It reads ``quality_score`` and a
    ``quality_threshold`` from state and either:
    - jumps back to ``detect_basic_issues`` to simulate another review pass, or
    - terminates the workflow.
    """

    _ensure_meta(state)
    metrics = state.get("metrics", {})
    score = float(metrics.get("quality_score", 0.0))
    threshold = float(state.get("quality_threshold", 0.8))
    max_loops = int(state.get("max_loops", 3))
    current_loop = int(state.get("loop_index", 0))

    state["loop_index"] = current_loop

    if score >= threshold or current_loop >= max_loops:
        # End of workflow: we do not set __next_node__, so engine will use
        # default_next=None and terminate.
        state["decision"] = "stop"
        return

    # Otherwise branch back to ``detect_basic_issues``.
    state["decision"] = "refine"
    state["loop_index"] = current_loop + 1
    state["__next_node__"] = "detect_basic_issues"


def build_default_code_review_graph(graph_id: str = "code_review_v1") -> GraphDefinition:
    """Build a sample graph wiring the code review tools together.

    Nodes:
    - extract_functions -> check_complexity -> detect_basic_issues ->
      suggest_improvements -> review_decision
    - review_decision will loop back to ``detect_basic_issues`` using
      ``state["__next_node__"]`` when needed.
    """

    nodes = {
        "extract_functions": NodeConfig(
            name="extract_functions",
            tool_name="extract_functions",
            default_next="check_complexity",
        ),
        "check_complexity": NodeConfig(
            name="check_complexity",
            tool_name="check_complexity",
            default_next="detect_basic_issues",
        ),
        "detect_basic_issues": NodeConfig(
            name="detect_basic_issues",
            tool_name="detect_basic_issues",
            default_next="suggest_improvements",
        ),
        "suggest_improvements": NodeConfig(
            name="suggest_improvements",
            tool_name="suggest_improvements",
            default_next="review_decision",
        ),
        "review_decision": NodeConfig(
            name="review_decision",
            tool_name="review_decision",
            default_next=None,  # may override via state["__next_node__"]
        ),
    }

    return GraphDefinition(id=graph_id, start_node="extract_functions", nodes=nodes)
