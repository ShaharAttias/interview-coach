from tool_registry import Tool, ToolRegistry


def get_topic(topic: str):
    return f"Interview topic: {topic}"


registry = ToolRegistry()

registry.register(
    Tool(
        name="get_topic",
        description="Returns the interview topic",
        parameters={
            "type": "object",
            "properties": {
                "topic": {"type": "string"}
            },
            "required": ["topic"]
        },
        function=get_topic
    )
)

tool = registry.get("get_topic")

result = tool.function(topic="Python")

print(result)