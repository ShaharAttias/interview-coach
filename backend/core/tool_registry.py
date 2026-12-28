from dataclasses import dataclass
from typing import Callable, Any

from jsonschema import Draft202012Validator


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    function: Callable[..., Any]


class ToolRegistry:

    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"Tool already exists: {tool.name}")

        # Catch a broken schema at startup instead of during a conversation.
        Draft202012Validator.check_schema(tool.parameters)

        self.tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        if name not in self.tools:
            raise ValueError(f"Unknown tool: {name}")

        return self.tools[name]

    def list_tools(self) -> list[Tool]:
        return list(self.tools.values())