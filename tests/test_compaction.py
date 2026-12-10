import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from mindchan.agents.workflow import _handle_max_turns
from mindchan.dashboard import DEFAULT_DASHBOARD_MAX_TURNS, _configured_max_turns
from mindchan.tools.compaction import compact_items, compact_model_input


def message(text: str) -> dict:
    return {
        "type": "message",
        "role": "assistant",
        "content": [{"type": "output_text", "text": text}],
    }


class CompactItemsTests(unittest.TestCase):
    def test_recent_items_and_short_payloads_are_untouched(self):
        items = [message("short") for _ in range(4)]

        self.assertEqual(compact_items(items, keep_recent=4), items)

    def test_old_tool_output_and_message_text_are_truncated(self):
        items = [
            {"type": "function_call_output", "call_id": "c1", "output": "x" * 5000},
            message("y" * 20000),
            *[message(f"recent {index}") for index in range(3)],
        ]

        compacted = compact_items(
            items,
            keep_recent=3,
            max_tool_output_chars=1000,
            max_text_chars=2000,
        )

        self.assertEqual(len(compacted), len(items))
        self.assertLess(len(compacted[0]["output"]), 1100)
        self.assertIn("compacted", compacted[0]["output"])
        self.assertLess(len(compacted[1]["content"][0]["text"]), 2100)
        self.assertIn("compacted", compacted[1]["content"][0]["text"])
        self.assertEqual(compacted[2:], items[2:])

    def test_input_items_are_not_mutated(self):
        items = [
            {"type": "function_call_output", "call_id": "c1", "output": "x" * 5000},
            message("recent"),
        ]

        compacted = compact_items(items, keep_recent=1, max_tool_output_chars=100)

        self.assertEqual(items[0]["output"], "x" * 5000)
        self.assertNotEqual(compacted[0]["output"], items[0]["output"])
        self.assertIs(compacted[1], items[1])

    def test_tool_call_arguments_are_never_rewritten(self):
        arguments = '{"path": "' + "a" * 5000 + '"}'
        items = [
            {"type": "function_call", "call_id": "c1", "arguments": arguments},
            message("recent"),
        ]

        compacted = compact_items(items, keep_recent=1)

        self.assertEqual(compacted[0]["arguments"], arguments)
        self.assertIs(compacted[0], items[0])

    def test_compact_model_input_reads_env_and_sanitizes_first(self):
        malformed_call = {
            "type": "function_call",
            "call_id": "broken",
            "name": "read_file",
            "arguments": '{"path": ',
        }
        data = SimpleNamespace(
            agent=SimpleNamespace(tools=()),
            model_data=SimpleNamespace(
                input=[message("z" * 5000), malformed_call]
            ),
        )

        with patch.dict(
            os.environ,
            {
                "MINDCHAN_COMPACT_KEEP_RECENT": "1",
                "MINDCHAN_MAX_TEXT_CHARS": "500",
            },
        ):
            model_data = compact_model_input(data)

        # The malformed call is repaired to "{}" and gains a corrective output,
        # and the old message is compacted. The stored items stay untouched.
        self.assertEqual(malformed_call["arguments"], '{"path": ')
        self.assertEqual(model_data.input[1]["arguments"], "{}")
        self.assertEqual(model_data.input[2]["type"], "function_call_output")
        self.assertLess(len(model_data.input[0]["content"][0]["text"]), 600)


class MaxTurnsConfigTests(unittest.TestCase):
    def test_default_turn_limit(self):
        with patch.dict("os.environ"):
            os.environ.pop("MINDCHAN_MAX_TURNS", None)

            self.assertEqual(_configured_max_turns(), DEFAULT_DASHBOARD_MAX_TURNS)

    def test_explicit_values_disable_or_bound_the_limit(self):
        for raw in ("0", "none", "unlimited", "off", "NONE"):
            with patch.dict("os.environ", {"MINDCHAN_MAX_TURNS": raw}):
                self.assertIsNone(_configured_max_turns(), raw)

        for raw, expected in (("5", 5), ("200", 200)):
            with patch.dict("os.environ", {"MINDCHAN_MAX_TURNS": raw}):
                self.assertEqual(_configured_max_turns(), expected)

    def test_invalid_value_falls_back_to_default(self):
        with patch.dict("os.environ", {"MINDCHAN_MAX_TURNS": "lots"}):
            self.assertEqual(_configured_max_turns(), DEFAULT_DASHBOARD_MAX_TURNS)

    def test_max_turns_handler_ends_the_run_cleanly(self):
        result = _handle_max_turns(None)

        self.assertFalse(result.include_in_history)
        self.assertIn("continue", result.final_output)


if __name__ == "__main__":
    unittest.main()
