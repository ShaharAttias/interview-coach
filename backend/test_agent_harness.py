from agent_harness import run_agent
from tool_registry import Tool, ToolRegistry


def get_interview_history():
    return [
        "What is polymorphism?",
        "What is inheritance?"
    ]


registry = ToolRegistry()

registry.register(
    Tool(
        name="get_interview_history",
        description="Returns the interview questions already asked",
        parameters={
            "type": "object",
            "properties": {}
        },
        function=get_interview_history
    )
)

result = run_agent(
    prompt=(
        "Use the interview history tool to check which "
        "questions were already asked. "
        "Then generate a new OOP interview question "
        "that does not repeat them."
    ),
    registry=registry
)

print(result)