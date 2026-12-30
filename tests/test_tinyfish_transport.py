"""Offline contract tests for the TinyFish HTTP boundary, using the real MCP SDK."""
import math
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


PRIVATE_VALUE = "synthetic-sensitive-value"


def response(payload, status_code=200):
    return httpx.Response(status_code, json=payload)


class TinyFishTransportTests(unittest.TestCase):
    def setUp(self):
        for patcher in (
            patch.object(server, "KEY", "test-api-key"),
            patch.object(server, "TIMEOUT", 150.0),
            patch.dict(os.environ, {"TINYFISH_PROFILE_ID": "test-profile"}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        post_patcher = patch.object(
            server.httpx,
            "post",
            return_value=response(
                {"status": "COMPLETED", "result": {"status": "ready"}, "error": None}
            ),
        )
        self.post = post_patcher.start()
        self.addCleanup(post_patcher.stop)

    def assert_rejected(self, payload, status_code=200):
        self.post.reset_mock()
        self.post.return_value = response(payload, status_code)
        with self.assertRaises(RuntimeError) as caught:
            server.run(server.BASE, "Read the public page only.")
        self.post.assert_called_once()
        self.assertNotIn(PRIVATE_VALUE, str(caught.exception))

    def test_real_mcp_runtime_is_used(self):
        self.assertIsInstance(server.mcp, FastMCP)

    def test_completed_result_is_returned_without_envelope_metadata(self):
        expected = {"doctors": [], "count": 0, "status": "incomplete"}
        for error_fields in ({}, {"error": None}):
            with self.subTest(error_fields=error_fields):
                self.post.return_value = response(
                    {
                        "status": "COMPLETED",
                        "result": expected,
                        "goal": PRIVATE_VALUE,
                        "run_id": "test-run",
                        **error_fields,
                    }
                )
                self.assertEqual(server.run(server.BASE, "Read only."), expected)

    def test_non_object_envelope_is_rejected(self):
        for payload in (None, [], PRIVATE_VALUE, 42, True):
            with self.subTest(payload_type=type(payload).__name__):
                self.assert_rejected(payload)

    def test_missing_or_invalid_status_is_rejected(self):
        for fields in ({}, {"status": None}, {"status": ""}, {"status": 42}):
            with self.subTest(fields=fields):
                self.assert_rejected({"result": {}, "error": None, **fields})

    def test_only_documented_completed_status_is_accepted(self):
        for status in (
            "PENDING", "RUNNING", "FAILED", "CANCELLED", "SUCCESS",
            "SUCCEEDED", "completed", PRIVATE_VALUE,
        ):
            with self.subTest(status=status):
                self.assert_rejected({"status": status, "result": {}, "error": None})

    def test_error_without_status_is_rejected_and_hidden(self):
        self.assert_rejected({"error": {"message": PRIVATE_VALUE}})

    def test_non_null_error_is_rejected_even_with_completed_status(self):
        for error in ({"message": PRIVATE_VALUE}, {}, [], "", False):
            with self.subTest(error_type=type(error).__name__):
                self.assert_rejected(
                    {"status": "COMPLETED", "result": {"status": "ready"}, "error": error}
                )

    def test_missing_result_is_rejected(self):
        self.assert_rejected({"status": "COMPLETED", "error": None})

    def test_non_object_result_is_rejected(self):
        for result in (None, [], 42, True, PRIVATE_VALUE, "[]", "null", "42"):
            with self.subTest(result=result):
                self.assert_rejected({"status": "COMPLETED", "result": result})

    def test_non_json_response_is_sanitized(self):
        self.post.return_value = httpx.Response(200, text=PRIVATE_VALUE)
        with self.assertRaises(RuntimeError) as caught:
            server.run(server.BASE, "Read only.")
        self.assertNotIn(PRIVATE_VALUE, str(caught.exception))
        self.post.assert_called_once()

    def test_http_errors_and_redirects_are_not_retried(self):
        payload = {
            "status": "COMPLETED",
            "result": {"status": "ready"},
            "private_data": PRIVATE_VALUE,
        }
        for status in (301, 302, 307, 308, 400, 401, 402, 403, 429, 500, 503):
            with self.subTest(status=status):
                self.assert_rejected(payload, status)

    def test_http_exception_is_sanitized_and_not_retried(self):
        self.post.side_effect = httpx.ConnectError(PRIVATE_VALUE)
        with self.assertRaises(RuntimeError) as caught:
            server.run(server.BASE, "Read only.")
        self.assertNotIn(PRIVATE_VALUE, str(caught.exception))
        self.post.assert_called_once()

    def test_timeout_reports_unknown_outcome_without_retry(self):
        self.post.side_effect = httpx.ReadTimeout(PRIVATE_VALUE)
        with self.assertRaises(RuntimeError) as caught:
            server.run(server.BASE, "Read only.")
        self.assertIn("неизвест", str(caught.exception))
        self.assertNotIn(PRIVATE_VALUE, str(caught.exception))
        self.post.assert_called_once()

    def test_public_payload_has_auth_and_schema_without_saved_profile(self):
        schema = {
            "type": "object",
            "properties": {"status": {"type": "string"}},
            "required": ["status"],
        }
        goal = "Read the page and do not submit forms."
        server.run(server.BASE, goal, schema)
        self.post.assert_called_once()
        args, kwargs = self.post.call_args
        self.assertEqual(args, (server.API,))
        self.assertEqual(kwargs["headers"]["X-API-Key"], "test-api-key")
        self.assertEqual(kwargs["headers"]["Content-Type"], "application/json")
        self.assertFalse(kwargs["follow_redirects"])
        self.assertFalse(kwargs["trust_env"])
        payload = kwargs["json"]
        self.assertEqual(payload["url"], server.BASE)
        self.assertIn(goal, payload["goal"])
        self.assertEqual(payload["output_schema"], schema)
        self.assertEqual(payload["browser_profile"], "lite")
        self.assertFalse(payload.get("use_profile", False))
        self.assertNotIn("profile_id", payload)
        self.assertFalse(payload.get("use_vault", False))

    def test_signed_in_payload_uses_requested_saved_profile(self):
        server.run(server.BASE, "Read the appointments only.", signed_in=True)
        payload = self.post.call_args.kwargs["json"]
        self.assertIs(payload["use_profile"], True)
        self.assertEqual(payload["profile_id"], "test-profile")
        self.assertFalse(payload.get("use_vault", False))

    def test_missing_key_prevents_network_request(self):
        with patch.object(server, "KEY", ""):
            with self.assertRaisesRegex(RuntimeError, "TINYFISH_API_KEY"):
                server.run(server.BASE, "Read only.")
        self.post.assert_not_called()

    def test_missing_profile_prevents_network_request(self):
        with patch.dict(os.environ, {"TINYFISH_PROFILE_ID": ""}):
            with self.assertRaisesRegex(RuntimeError, "TINYFISH_PROFILE_ID"):
                server.run(server.BASE, "Read only.", signed_in=True)
        self.post.assert_not_called()

    def test_http_read_timeout_allows_agent_wrapup_headroom(self):
        for timeout in (1.0, 30.0, 150.0, 600.0):
            with self.subTest(timeout=timeout), patch.object(server, "TIMEOUT", timeout):
                server.run(server.BASE, "Read only.")
                kwargs = self.post.call_args.kwargs
                duration = kwargs["json"]["agent_config"]["max_duration_seconds"]
                http_timeout = kwargs["timeout"]
                read_timeout = http_timeout.read if isinstance(http_timeout, httpx.Timeout) else http_timeout
                self.assertTrue(math.isfinite(read_timeout))
                self.assertGreater(duration, 0)
                self.assertGreater(read_timeout, duration)

    def test_invalid_timeout_prevents_network_request(self):
        for timeout in (0.0, -1.0, float("inf"), float("nan")):
            with self.subTest(timeout=timeout), patch.object(server, "TIMEOUT", timeout):
                self.post.reset_mock()
                with self.assertRaises((ValueError, RuntimeError)):
                    server.run(server.BASE, "Read only.")
                self.post.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
