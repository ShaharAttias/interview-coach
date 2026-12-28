import logging
import os
from typing import Any

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from core.tool_registry import ToolRegistry

load_dotenv()

logger = logging.getLogger(__name__)

MODEL = "gemini-3.5-flash-lite"

# The SDK does not retry unless retry_options is set. With it set, the SDK
# retries timeouts, failed connections, rate limits (429) and temporary server
# errors (5xx). Do not add another retry loop on top: the attempts would multiply.
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(
        timeout=30000,  # milliseconds, per attempt
        retry_options=types.HttpRetryOptions(
            attempts=3,  # 1 original request + 2 retries
            initial_delay=1,
            max_delay=8,
        ),
    ),
)


class LLMError(RuntimeError):
    """A Gemini request failed, after any retries made by the SDK."""


def _generate(contents, config=None):
    """Call Gemini and turn SDK errors into LLMError.

    Only the status code is logged. The full error could repeat parts of the
    request, which may contain a CV.
    """
    try:
        return client.models.generate_content(
            model=MODEL,
            contents=contents,
            config=config
        )
    except errors.APIError as error:
        logger.error("Gemini API error: code=%s", error.code)

        if error.code == 429:
            message = "Gemini rate limit or quota exceeded"
        elif error.code in (408, 504):
            message = "Gemini request timed out"
        elif error.code >= 500:
            message = "Gemini is temporarily unavailable"
        else:
            message = f"Gemini rejected the request (code {error.code})"

        raise LLMError(message) from error
    except httpx2.TimeoutException as error:
        logger.error("Gemini request timed out")
        raise LLMError("Gemini request timed out") from error
    except httpx2.TransportError as error:
        logger.error("Gemini connection failed: %s", type(error).__name__)
        raise LLMError("Could not connect to Gemini") from error


def generate_response(prompt: str) -> str:
    return _generate(prompt).text


def generate_with_tools(
    contents,
    tools,
    system_instruction: str | None = None,
    response_schema: dict[str, Any] | None = None
):
    return _generate(
        contents,
        types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            # With a JSON Schema, Gemini answers in JSON instead of free text.
            response_mime_type="application/json" if response_schema else None,
            response_json_schema=response_schema,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            )
        )
    )


def prepare_tools(registry: ToolRegistry) -> list[types.Tool] | None:
    declarations = []

    for tool in registry.list_tools():
        declaration = types.FunctionDeclaration(
            name=tool.name,
            description=tool.description,
            parameters_json_schema=tool.parameters
        )

        declarations.append(declaration)

    # An agent without tools should send no tools field at all.
    if not declarations:
        return None

    return [types.Tool(function_declarations=declarations)]
