import json
import logging
from typing import Any

from google.genai import types
from jsonschema import Draft202012Validator, ValidationError
from llm_client import generate_with_tools, prepare_tools
from tool_registry import ToolRegistry

logger = logging.getLogger(__name__)


def execute_tool(
    name: str,
    arguments: dict[str, Any],
    registry: ToolRegistry
) -> dict[str, Any]:
    """Run one tool and return {"result": ...} or {"error": ...}.

    Errors are returned instead of raised so the model can read them and
    correct itself. Arguments, results and exception messages are never logged,
    because they may contain personal information.
    """
    try:
        tool = registry.get(name)
    except ValueError:
        logger.warning("Model requested an unknown tool")
        return {"error": f"Unknown tool: {name}"}

    try:
        Draft202012Validator(tool.parameters).validate(arguments)
    except ValidationError as error:
        logger.warning("Invalid arguments for tool: %s", name)
        return {"error": f"Invalid arguments: {error.message}"}

    logger.info("Executing tool: %s", name)

    try:
        result = tool.function(**arguments)
        json.dumps(result)  # Results must be JSON to be sent to Gemini.
    except Exception as error:
        logger.error("Tool %s failed: %s", name, type(error).__name__)
        return {"error": f"Tool {name} failed to run"}

    return {"result": result}


def run_agent(
    prompt: str,
    registry: ToolRegistry,
    max_steps: int = 5,
    system_instruction: str | None = None
) -> str:
    """Call the model, running the tools it asks for, until it answers in text.

    Raises LLMError if Gemini fails, and RuntimeError if the model returns no
    text or does not finish within max_steps model calls.
    """
    tools = prepare_tools(registry)

    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)]
        )
    ]

    for step in range(max_steps):
        logger.info("Agent step %d of %d", step + 1, max_steps)

        response = generate_with_tools(contents, tools, system_instruction)

        if not response.function_calls:
            if not response.text:
                raise RuntimeError("Model returned no text")

            return response.text

        # Keep the model's own message, so it can see what it asked for.
        contents.append(response.candidates[0].content)

        tool_results = []

        for call in response.function_calls:
            tool_results.append(
                types.Part.from_function_response(
                    name=call.name,
                    response=execute_tool(call.name, call.args or {}, registry),
                    id=call.id  # Matches each result to its call.
                )
            )

        contents.append(
            types.Content(
                role="user",
                parts=tool_results
            )
        )

    logger.error("Agent stopped after %d steps", max_steps)
    raise RuntimeError("Agent exceeded maximum steps")
