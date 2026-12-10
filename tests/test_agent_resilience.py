import json
import unittest
from types import SimpleNamespace

import httpx
from agents import FunctionTool
from agents.models.chatcmpl_converter import Converter
from agents.run_internal.run_loop import stream_response_with_retry
from openai import BadRequestError
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice, ChoiceDelta, ChoiceDeltaToolCall, ChoiceDeltaToolCallFunction

from mindchan import MindchanClient, create_tool
from mindchan.tools.resilience import (
    make_tool_resilient,
    repair_tool_arguments,
    sanitize_call_model_input,
    sanitize_model_input,
)
from pydantic import BaseModel


class EchoArgs(BaseModel):
    text: str


class JsonRepairTests(unittest.IsolatedAsyncioTestCase):
    def test_valid_json_is_unchanged(self):
        raw = '{"text":"valid"}'
        self.assertEqual(repair_tool_arguments(raw, EchoArgs.model_json_schema()), raw)

    def test_repairs_unescaped_quotes_and_literal_newline(self):
        raw = '{"text":"say "hello"\nnow"}'
        repaired = repair_tool_arguments(raw, EchoArgs.model_json_schema())
        self.assertEqual(json.loads(repaired), {"text": 'say "hello"\nnow'})

    def test_repairs_escaped_quotes_and_comma_after_string(self):
        raw = '{"text":"say \\"hello\\", ok"}'
        repaired = repair_tool_arguments(raw, EchoArgs.model_json_schema())
        self.assertEqual(json.loads(repaired), {"text": 'say "hello", ok'})

    def test_repairs_fence_and_trailing_comma(self):
        raw = '```json\n{"text":"valid",}\n```'
        repaired = repair_tool_arguments(raw, EchoArgs.model_json_schema())
        self.assertEqual(json.loads(repaired), {"text": "valid"})

    def test_never_executes_truncated_or_incomplete_input(self):
        for raw in ('{"text":"unfinished', '{"text":', '[]', "not json"):
            with self.subTest(raw=raw):
                self.assertIsNone(repair_tool_arguments(raw, EchoArgs.model_json_schema()))

    async def test_missing_required_field_is_not_executed(self):
        called = False

        async def handler(args: EchoArgs):
            nonlocal called
            called = True
            return args.text

        tool = create_tool("echo", "Echo text", EchoArgs, handler)
        result = await tool.on_invoke_tool(None, '{"other":"wrong"}')
        self.assertFalse(called)
        self.assertIn("could not validate", result)
        self.assertIn("Field required", result)

    async def test_tool_executes_repaired_arguments_once(self):
        received = []

        async def handler(args: EchoArgs):
            received.append(args.text)
            return args.text

        tool = create_tool("echo", "Echo text", EchoArgs, handler)
        result = await tool.on_invoke_tool(None, '{"text":"say "hello""}')
        self.assertEqual(received, ['say "hello"'])
        self.assertEqual(json.loads(result), 'say "hello"')

    async def test_unrepairable_input_is_feedback_not_execution(self):
        called = False

        async def handler(args: EchoArgs):
            nonlocal called
            called = True
            return args.text

        tool = create_tool("echo", "Echo text", EchoArgs, handler)
        result = await tool.on_invoke_tool(None, '{"text":')
        self.assertFalse(called)
        self.assertIn("not executed", result)
        self.assertIn("correct the syntax", result)

    async def test_resilience_wrapper_does_not_mutate_the_original_tool(self):
        async def handler(args: EchoArgs):
            return args.text

        tool = create_tool("echo", "Echo text", EchoArgs, handler)
        original_invoke = tool.on_invoke_tool
        wrapped = make_tool_resilient(tool)
        self.assertIsNot(wrapped, tool)
        self.assertIs(tool.on_invoke_tool, original_invoke)
        self.assertEqual(wrapped.name, tool.name)
        self.assertEqual(wrapped.params_json_schema, tool.params_json_schema)
        result = await wrapped.on_invoke_tool(None, '{"text":"say "hello""}')
        self.assertEqual(json.loads(result), 'say "hello"')

    def test_sanitizes_history_without_mutating_stored_session(self):
        bad_call = {
            "type": "function_call", "name": "echo", "call_id": "call-1",
            "arguments": '{"text":"unfinished',
        }
        original = [bad_call]
        tool = FunctionTool(
            name="echo", description="Echo", params_json_schema=EchoArgs.model_json_schema(),
            on_invoke_tool=None, strict_json_schema=False,
        )
        sanitized = sanitize_model_input(original, [tool])
        self.assertEqual(json.loads(sanitized[0]["arguments"]), {})
        self.assertIn("not executed", sanitized[1]["output"])
        self.assertEqual(sanitized[1]["call_id"], "call-1")
        self.assertEqual(original[0]["arguments"], '{"text":"unfinished')

        messages = Converter.items_to_messages(sanitized)
        self.assertEqual(json.loads(messages[0]["tool_calls"][0]["function"]["arguments"]), {})
        self.assertEqual(messages[1]["role"], "tool")
        self.assertEqual(messages[1]["tool_call_id"], "call-1")


class ProviderReplayTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_is_repaired_by_public_model_input_filter(self):
        history = [{
            "type": "function_call", "name": "echo", "call_id": "call-1",
            "arguments": '{"text":"say "hello""}',
        }]
        tool = FunctionTool(
            name="echo", description="Echo", params_json_schema=EchoArgs.model_json_schema(),
            on_invoke_tool=None, strict_json_schema=False,
        )
        data = SimpleNamespace(
            model_data=SimpleNamespace(input=history, instructions=None),
            agent=SimpleNamespace(tools=[tool]),
            context=None,
        )
        forwarded = sanitize_call_model_input(data)
        self.assertEqual(json.loads(forwarded.input[0]["arguments"]), {"text": 'say "hello"'})
        self.assertEqual(history[0]["arguments"], '{"text":"say "hello""}')

    async def test_unrelated_bad_request_is_not_retried(self):
        request = httpx.Request("POST", "https://example.test/v1/chat/completions")
        error = BadRequestError(
            "BadRequestError",
            response=httpx.Response(400, request=request),
            body=None,
        )

        class FailingStream:
            def __init__(self):
                self.calls = 0
            async def get_stream(self):
                self.calls += 1
                raise error
                yield

        stream = FailingStream()
        with self.assertRaises(BadRequestError):
            async for _ in stream_response_with_retry(
                get_stream=stream.get_stream,
                rewind=lambda: None,
                retry_settings=None,
                get_retry_advice=lambda request: None,
                previous_response_id=None,
                conversation_id=None,
                failed_retry_attempts_out=[0],
            ):
                pass
        self.assertEqual(stream.calls, 1)


class FullAgentRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_malformed_streamed_call_executes_and_finishes_turn(self):
        chunks = [
            ChatCompletionChunk(
                id="one", created=0, model="test-model",
                object="chat.completion.chunk",
                choices=[Choice(
                    index=0,
                    delta=ChoiceDelta(tool_calls=[ChoiceDeltaToolCall(
                        index=0, id="call-1", type="function",
                        function=ChoiceDeltaToolCallFunction(
                            name="echo", arguments='{"text":"say "hello""}',
                        ),
                    )]),
                    finish_reason="tool_calls",
                )],
            ),
            ChatCompletionChunk(
                id="two", created=0, model="test-model",
                object="chat.completion.chunk",
                choices=[Choice(
                    index=0, delta=ChoiceDelta(content="Recovered."),
                    finish_reason="stop",
                )],
            ),
        ]
        requests = []

        async def fake_create(**kwargs):
            requests.append(kwargs)
            async def chunks_for_request():
                yield chunks[len(requests) - 1]
            return chunks_for_request()

        received = []
        async def handler(args: EchoArgs):
            received.append(args.text)
            return args.text
        tool = create_tool("echo", "Echo text", EchoArgs, handler)
        client = MindchanClient(api_key="test-key", extra_tools=[tool], instructions="test")
        client.client.chat.completions.create = fake_create
        result = await client.chat_box("test-model", "Use echo")
        async for _ in result.stream_events():
            pass
        self.assertEqual(received, ['say "hello"'])
        self.assertEqual(result.final_output, "Recovered.")
        self.assertEqual(len(requests), 2)
        replayed_calls = [
            call
            for message in requests[1]["messages"]
            for call in message.get("tool_calls", [])
        ]
        self.assertTrue(replayed_calls)
        for call in replayed_calls:
            json.loads(call["function"]["arguments"])
        await client.aclose()
