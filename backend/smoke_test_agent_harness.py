"""Smoke test: calls the real Gemini API and uses API credits.

Run it on purpose with: python smoke_test_agent_harness.py
The filename does not start with "test", so unittest discovery skips it.
"""
import logging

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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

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
