import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
from tool_registry import ToolRegistry

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options={"timeout": 30000}
)

def generate_response(prompt: str) -> str:
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text

def generate_with_tools(contents, tools):
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=contents,
        config=types.GenerateContentConfig(
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            )
        )
    )

    return response

def prepare_tools(registry: ToolRegistry):
    declarations = []

    for tool in registry.list_tools():
        declaration = types.FunctionDeclaration(
            name=tool.name,
            description=tool.description,
            parameters_json_schema=tool.parameters
        )

        declarations.append(declaration)

    return [types.Tool(function_declarations=declarations)]