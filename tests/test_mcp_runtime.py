"""End-to-end MCP stdio protocol test against the real SDK and subprocess."""
import asyncio
import os
import sys
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


class MCPStdioRuntimeTests(unittest.TestCase):
    def assert_tool_error_contains(self, result, expected):
        self.assertTrue(result.isError)
        error_text = "\n".join(
            block.text for block in result.content if block.type == "text"
        )
        self.assertIn(expected, error_text)

    def test_initialize_list_tools_call_tool_and_exit(self):
        async def exercise():
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(ROOT / "server.py")],
                env={
                    **os.environ,
                    "PYTHONUNBUFFERED": "1",
                    "TINYFISH_API_KEY": "",
                    "TINYFISH_PROFILE_ID": "",
                    "TINYFISH_TIMEOUT_SECONDS": "150",
                    "MAX_DOCTORS": "8",
                },
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    initialized = await session.initialize()
                    self.assertEqual(initialized.serverInfo.name, "prodoctorov-assistant")
                    listed = await session.list_tools()
                    by_name = {tool.name: tool for tool in listed.tools}
                    required_inputs = {
                        "search_doctors": {"query"},
                        "inspect_doctor": {"profile_url"},
                        "check_availability": {"profile_url"},
                        "check_existing_appointments": set(),
                        "prepare_booking": {
                            "profile_url", "slot_date", "slot_time",
                            "patient_name", "patient_phone",
                        },
                        "confirm_booking": {"confirmation_token", "confirmation_phrase"},
                        "prepare_cancellation": {"appointment_description"},
                        "confirm_cancellation": {"confirmation_token", "confirmation_phrase"},
                        "prepare_payment": {"payment_url", "expected_amount", "payment_description"},
                        "confirm_payment": {"confirmation_token", "confirmation_phrase"},
                        "cancel_appointment": {"confirmation_token", "confirmation_phrase"},
                    }
                    self.assertTrue(set(required_inputs).issubset(by_name), set(required_inputs) - set(by_name))
                    for name, required in required_inputs.items():
                        with self.subTest(tool=name):
                            schema = by_name[name].inputSchema
                            self.assertEqual(schema.get("type"), "object")
                            self.assertEqual(set(schema.get("required", [])), required)
                            for argument in required:
                                self.assertEqual(schema["properties"][argument]["type"], "string")

                    # Invalid input must be rejected through the real protocol, before
                    # credentials or remote network access become relevant.
                    invalid_url = await session.call_tool(
                        "inspect_doctor", {"profile_url": "https://example.com/doctor"}
                    )
                    self.assert_tool_error_contains(invalid_url, "prodoctorov.ru")
                    missing_argument = await session.call_tool("search_doctors", {})
                    self.assert_tool_error_contains(missing_argument, "query")

                    # A real tools/call request must be dispatched. With no API key the
                    # expected result is a structured tool error, not a transport failure.
                    result = await session.call_tool("search_doctors", {"query": "кардиолог, Санкт-Петербург"})
                    self.assert_tool_error_contains(result, "TINYFISH_API_KEY")
            # Exiting stdio_client closes the child process; reaching here verifies clean shutdown.
        asyncio.run(asyncio.wait_for(exercise(), timeout=30))

if __name__ == "__main__":
    unittest.main(verbosity=2)
