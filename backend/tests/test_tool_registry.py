"""Unit tests for the tool registry."""
import unittest

from jsonschema import SchemaError

from core.tool_registry import Tool, ToolRegistry


def make_tool(**changes):
    values = {
        "name": "get_topic",
        "description": "Returns the interview topic",
        "parameters": {"type": "object", "properties": {}},
        "function": lambda: "Python",
    }
    return Tool(**{**values, **changes})


class ToolRegistryTests(unittest.TestCase):
    def test_registered_tool_can_be_used(self):
        registry = ToolRegistry()
        registry.register(make_tool())
        self.assertEqual(registry.get("get_topic").function(), "Python")
        self.assertEqual(len(registry.list_tools()), 1)

    def test_invalid_tools_are_rejected(self):
        registry = ToolRegistry()
        registry.register(make_tool())

        with self.assertRaisesRegex(ValueError, "already exists"):
            registry.register(make_tool())
        with self.assertRaisesRegex(ValueError, "Unknown tool"):
            registry.get("other")
        with self.assertRaises(SchemaError):
            registry.register(make_tool(name="broken", parameters={"type": "no"}))


if __name__ == "__main__":
    unittest.main()
