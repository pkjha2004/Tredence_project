from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Optional


ToolCallable = Callable[[Dict[str, Any]], Any]


class ToolRegistry:
    """Simple registry mapping string names to Python callables.

    Nodes in the graph reference tools by name. Tools receive and mutate a
    shared ``state`` dictionary in-place. A tool can be synchronous or async.
    """

    def __init__(self) -> None:
        self._tools: Dict[str, ToolCallable] = {}

    def register(self, name: str, func: ToolCallable) -> None:
        if name in self._tools:
            raise ValueError(f"Tool '{name}' already registered")
        self._tools[name] = func

    def get(self, name: str) -> ToolCallable:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"Unknown tool '{name}'") from exc

    def list_tools(self) -> Dict[str, ToolCallable]:
        return dict(self._tools)

    def tool(self, name: Optional[str] = None) -> Callable[[ToolCallable], ToolCallable]:
        """Decorator for convenient registration.

        Usage::

            @tool_registry.tool()
            def my_tool(state: dict):
                ...
        """

        def decorator(func: ToolCallable) -> ToolCallable:
            tool_name = name or func.__name__
            self.register(tool_name, func)
            return func

        return decorator


# Global singleton used across the app.

tool_registry = ToolRegistry()
