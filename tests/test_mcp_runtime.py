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
    def test_initialize_list_tools_call_tool_and_exit(self):
        async def exercise():
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(ROOT / "server.py")],
                env={**os.environ, "PYTHONUNBUFFERED": "1", "TINYFISH_API_KEY": ""},
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    initialized = await session.initialize()
                    self.assertEqual(initialized.serverInfo.name, "prodoctorov-assistant")
                    listed = await session.list_tools()
                    by_name = {tool.name: tool for tool in listed.tools}
                    expected = {
                        "search_doctors", "inspect_doctor", "check_availability",
                        "check_existing_appointments", "prepare_booking", "confirm_booking",
                        "prepare_cancellation", "confirm_cancellation", "prepare_payment",
                        "confirm_payment", "cancel_appointment",
                    }
                    self.assertTrue(expected.issubset(by_name), expected - set(by_name))
                    for name in ("search_doctors", "inspect_doctor", "check_availability",
                                 "prepare_booking", "confirm_booking", "prepare_payment", "confirm_payment"):
                        self.assertIsInstance(by_name[name].inputSchema, dict)
                        self.assertEqual(by_name[name].inputSchema.get("type"), "object")
                    # A real tools/call request must be dispatched. With no API key the
                    # expected result is a structured tool error, not a transport failure.
                    result = await session.call_tool("search_doctors", {"query": "кардиолог, Санкт-Петербург"})
                    self.assertTrue(result.isError)
                    self.assertTrue(result.content)
            # Exiting stdio_client closes the child process; reaching here verifies clean shutdown.
        asyncio.run(exercise())

if __name__ == "__main__":
    unittest.main(verbosity=2)
