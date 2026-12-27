from google.genai import types
from llm_client import generate_with_tools, prepare_tools
from tool_registry import ToolRegistry


def run_agent(
    prompt: str,
    registry: ToolRegistry,
    max_steps: int = 5
) -> str:

    tools = prepare_tools(registry)

    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)]
        )
    ]

    for step in range(max_steps):

        response = generate_with_tools(contents, tools)

        if not response.function_calls:
            if response.text is None:
                raise RuntimeError("Model returned no text")

            return response.text

        contents.append(response.candidates[0].content)

        tool_results = []

        for call in response.function_calls:

            tool = registry.get(call.name)
            arguments = call.args or {}

            print(f"Executing tool: {call.name}")

            result = tool.function(**arguments)

            tool_results.append(
                types.Part.from_function_response(
                    name=call.name,
                    response={"result": result}
                )
            )

        contents.append(
            types.Content(
                role="user",
                parts=tool_results
            )
        )

    raise RuntimeError("Agent exceeded maximum steps")