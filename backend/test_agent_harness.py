"""Unit tests for the harness. Gemini is mocked, so no API credits are used.

Run with: python -m unittest -v test_agent_harness
"""
import os
import unittest
from unittest.mock import Mock, patch

# Set before importing llm_client. load_dotenv() does not override existing
# variables, so the real key is never loaded, even if a mock is missing.
os.environ["GEMINI_API_KEY"] = "fake-key-for-tests"

import httpx2
from google.genai import errors, types
from jsonschema import SchemaError

import llm_client
from agent_harness import execute_tool, run_agent
from tool_registry import Tool, ToolRegistry


def model_response(*parts):
    """Build the same response type that the real SDK returns."""
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(content=types.Content(role="model", parts=list(parts)))
        ]
    )


def text(value):
    return types.Part(text=value)


def tool_call(name, args=None, call_id=None):
    return types.Part(
        function_call=types.FunctionCall(name=name, args=args, id=call_id)
    )


def make_registry(function):
    registry = ToolRegistry()
    registry.register(
        Tool(
            name="get_topic",
            description="Returns a topic",
            parameters={
                "type": "object",
                "properties": {"topic": {"type": "string"}},
                "required": ["topic"],
                "additionalProperties": False
            },
            function=function
        )
    )
    return registry


class HarnessTestCase(unittest.TestCase):
    """Replaces the SDK's generate_content method with a mock."""

    def setUp(self):
        patcher = patch.object(llm_client.client.models, "generate_content")
        self.generate = patcher.start()
        self.addCleanup(patcher.stop)


class ExecuteToolTests(unittest.TestCase):
    def test_success(self):
        registry = make_registry(lambda topic: f"Topic: {topic}")
        result = execute_tool("get_topic", {"topic": "OOP"}, registry)
        self.assertEqual(result, {"result": "Topic: OOP"})

    def test_unknown_tool(self):
        result = execute_tool("missing", {}, ToolRegistry())
        self.assertEqual(result, {"error": "Unknown tool: missing"})

    def test_invalid_arguments_do_not_run_the_tool(self):
        function = Mock()
        registry = make_registry(function)

        for arguments in ({}, {"topic": 5}, {"topic": "OOP", "extra": 1}):
            with self.subTest(arguments=arguments):
                with self.assertLogs("agent_harness", "WARNING"):
                    result = execute_tool("get_topic", arguments, registry)
                self.assertIn("Invalid arguments", result["error"])

        function.assert_not_called()

    def test_failure_is_returned_without_leaking_details(self):
        registry = make_registry(Mock(side_effect=ValueError("private CV text")))

        with self.assertLogs("agent_harness", "INFO") as logs:
            result = execute_tool("get_topic", {"topic": "secret arg"}, registry)

        self.assertEqual(result, {"error": "Tool get_topic failed to run"})
        self.assertIn("ValueError", "".join(logs.output))
        self.assertNotIn("private CV text", "".join(logs.output))
        self.assertNotIn("secret arg", "".join(logs.output))

    def test_result_that_is_not_json_is_an_error(self):
        result = execute_tool(
            "get_topic", {"topic": "OOP"}, make_registry(lambda topic: object())
        )
        self.assertIn("error", result)


class RunAgentTests(HarnessTestCase):
    def test_text_answer_with_system_instruction_and_no_tools(self):
        self.generate.return_value = model_response(text("Hello"))

        answer = run_agent("Hi", ToolRegistry(), system_instruction="Be brief")

        self.assertEqual(answer, "Hello")
        config = self.generate.call_args.kwargs["config"]
        self.assertEqual(config.system_instruction, "Be brief")
        self.assertIsNone(config.tools)

    def test_tool_results_are_sent_back_to_the_model(self):
        self.generate.side_effect = [
            model_response(
                tool_call("get_topic", {"topic": "OOP"}, "a"),
                tool_call("missing", None, "b")
            ),
            model_response(text("Done"))
        ]

        answer = run_agent("Hi", make_registry(lambda topic: topic.lower()))

        self.assertEqual(answer, "Done")
        user, model, results = self.generate.call_args.kwargs["contents"]
        self.assertEqual([user.role, model.role, results.role],
                         ["user", "model", "user"])
        first, second = [part.function_response for part in results.parts]
        self.assertEqual((first.id, first.response), ("a", {"result": "oop"}))
        self.assertEqual(
            (second.id, second.response), ("b", {"error": "Unknown tool: missing"})
        )

    def test_agents_can_use_different_registries(self):
        self.generate.return_value = model_response(text("ok"))

        run_agent("Hi", make_registry(lambda topic: topic))
        tools = self.generate.call_args.kwargs["config"].tools
        self.assertEqual(tools[0].function_declarations[0].name, "get_topic")

        run_agent("Hi", ToolRegistry())
        self.assertIsNone(self.generate.call_args.kwargs["config"].tools)

    def test_stops_at_max_steps(self):
        self.generate.return_value = model_response(
            tool_call("get_topic", {"topic": "OOP"})
        )

        with self.assertRaisesRegex(RuntimeError, "maximum steps"):
            run_agent("Hi", make_registry(lambda topic: topic), max_steps=3)

        self.assertEqual(self.generate.call_count, 3)

    def test_empty_response_raises(self):
        self.generate.return_value = types.GenerateContentResponse(candidates=[])

        with self.assertRaisesRegex(RuntimeError, "no text"):
            run_agent("Hi", ToolRegistry())


class LLMErrorTests(HarnessTestCase):
    def test_errors_become_llm_errors_and_are_not_retried_by_us(self):
        body = {"error": {"message": "private CV text"}}
        cases = [
            (errors.ClientError(429, body), "rate limit"),
            (errors.ServerError(503, body), "temporarily unavailable"),
            (errors.ServerError(504, body), "timed out"),
            (errors.ClientError(400, body), "rejected"),
            (httpx2.ReadTimeout("private CV text"), "timed out"),
            (httpx2.ConnectError("private CV text"), "Could not connect"),
        ]

        for sdk_error, expected in cases:
            with self.subTest(expected=expected, error=type(sdk_error).__name__):
                self.generate.reset_mock()
                self.generate.side_effect = sdk_error

                with self.assertLogs("llm_client", "ERROR") as logs:
                    with self.assertRaisesRegex(llm_client.LLMError, expected) as raised:
                        run_agent("Hi", ToolRegistry())

                self.assertEqual(self.generate.call_count, 1)
                self.assertNotIn("private CV text", "".join(logs.output))
                self.assertNotIn("private CV text", str(raised.exception))


class RegistryTests(unittest.TestCase):
    def test_broken_schema_is_rejected_at_registration(self):
        tool = Tool("bad", "Bad schema", {"type": "not-a-type"}, lambda: None)

        with self.assertRaises(SchemaError):
            ToolRegistry().register(tool)


if __name__ == "__main__":
    unittest.main()
