"""Offline protocol smoke tests: real SDK, real subprocess, no external requests."""

import asyncio
from datetime import timedelta
import os
from pathlib import Path
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server

EXPECTED_TOOLS = {
    "search_doctors", "inspect_doctor", "check_availability", "check_existing_appointments",
    "prepare_booking", "confirm_booking", "prepare_cancellation", "confirm_cancellation",
    "prepare_payment", "confirm_payment", "cancel_appointment", "get_status",
}


class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_sdk_registration_contains_valid_schemas(self):
        tools = await server.mcp.list_tools()
        self.assertTrue(EXPECTED_TOOLS.issubset({tool.name for tool in tools}))
        for tool in tools:
            with self.subTest(tool=tool.name):
                self.assertEqual(tool.inputSchema["type"], "object")
                self.assertTrue(tool.description)

    async def test_stdio_initialize_list_and_invalid_url(self):
        env = dict(os.environ)
        env.update(TINYFISH_API_KEY="", TINYFISH_PROFILE_ID="", PYTHONUNBUFFERED="1")
        params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env=env, cwd=str(ROOT))
        with tempfile.TemporaryFile(mode="w+") as errors:
            async with asyncio.timeout(25):
                async with stdio_client(params, errlog=errors) as (reader, writer):
                    async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=10)) as session:
                        initialized = await session.initialize()
                        self.assertTrue(initialized.protocolVersion)
                        listed = await session.list_tools()
                        self.assertTrue(EXPECTED_TOOLS.issubset({tool.name for tool in listed.tools}))
                        # URL validation is local; even accidental key inheritance cannot submit a request.
                        result = await session.call_tool("inspect_doctor", {"profile_url": "https://invalid.example/"})
                        self.assertTrue(result.isError)


if __name__ == "__main__":
    unittest.main()
