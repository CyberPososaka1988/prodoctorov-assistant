"""TinyFish transport failures are simulated; these tests never access the service."""

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


def response(payload=None, *, status=200, content=None):
    request = httpx.Request("POST", server.API)
    if content is not None:
        return httpx.Response(status, content=content, request=request)
    return httpx.Response(status, json=payload, request=request)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.key = patch.object(server, "KEY", "test-only-key")
        self.key.start()
        self.addCleanup(self.key.stop)

    def test_completed_object_result_is_unwrapped(self):
        data = {"doctors": [], "blocked": False, "search_notes": "Нет совпадений"}
        envelope = {"run_id": "test-run", "status": "COMPLETED", "result": data, "error": None}
        with patch.object(server.httpx, "post", return_value=response(envelope)) as post:
            result = server.run(server.BASE, "read-only test", server.DOCTOR_SCHEMA)
        self.assertEqual(result, data)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.args[0], server.API)
        self.assertEqual(post.call_args.kwargs["headers"]["X-API-Key"], "test-only-key")
        self.assertEqual(post.call_args.kwargs["json"]["output_schema"], server.DOCTOR_SCHEMA)
        self.assertFalse(post.call_args.kwargs["trust_env"])

    def test_completed_json_string_object_is_supported(self):
        data = {"status": "ready", "value": 1}
        envelope = {"run_id": "test-run", "status": "completed", "result": json.dumps(data), "error": None}
        with patch.object(server.httpx, "post", return_value=response(envelope)):
            self.assertEqual(server.run(server.BASE, "test"), data)

    def test_schema_is_validated_locally(self):
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"]}
        for result in ({}, {"count": "seven"}, {"count": True}):
            with self.subTest(result=result), patch.object(server.httpx, "post", return_value=response({"status": "COMPLETED", "result": result})):
                with self.assertRaises(RuntimeError):
                    server.run(server.BASE, "test", schema)

    def test_nonobject_or_malformed_result_is_rejected(self):
        for result in (None, [], 5, "not JSON", "[]"):
            with self.subTest(result=result), patch.object(server.httpx, "post", return_value=response({"status": "COMPLETED", "result": result})):
                with self.assertRaises(RuntimeError):
                    server.run(server.BASE, "test")

    def test_provider_error_cannot_masquerade_as_completed(self):
        envelope = {"status": "COMPLETED", "result": {"ok": True}, "error": {"message": "private provider error"}}
        with patch.object(server.httpx, "post", return_value=response(envelope)):
            with self.assertRaises(RuntimeError) as raised:
                server.run(server.BASE, "test")
        self.assertNotIn("private provider error", str(raised.exception))

    def test_private_run_uses_documented_browser_profile_fields(self):
        with patch.dict(os.environ, {"TINYFISH_PROFILE_ID": "test-profile"}), patch.object(server.httpx, "post", return_value=response({"status": "COMPLETED", "result": {"ok": True}})) as post:
            server.run(server.BASE, "test", signed_in=True)
        payload = post.call_args.kwargs["json"]
        self.assertTrue(payload["use_profile"])
        self.assertEqual(payload["profile_id"], "test-profile")
        self.assertEqual(payload["browser_profile"], "lite")
        self.assertNotIn("proxy_config", payload)

    def test_public_run_does_not_attach_personal_browser_profile(self):
        with patch.dict(os.environ, {"TINYFISH_PROFILE_ID": "test-profile"}), patch.object(server.httpx, "post", return_value=response({"status": "COMPLETED", "result": {"ok": True}})) as post:
            server.run(server.BASE, "test")
        payload = post.call_args.kwargs["json"]
        self.assertNotIn("profile_id", payload)
        self.assertFalse(payload.get("use_profile", False))

    def test_http_error_bodies_are_not_exposed_or_retried(self):
        private_marker = "private-patient-body-marker"
        for status in (400, 401, 402, 403, 404, 429, 500, 503):
            with self.subTest(status=status), patch.object(server.httpx, "post", return_value=response({"message": private_marker}, status=status)) as post:
                with self.assertRaises(RuntimeError) as raised:
                    server.run(server.BASE, "read-only test")
                self.assertNotIn(private_marker, str(raised.exception))
                self.assertEqual(post.call_count, 1)

    def test_redirects_fail_without_forwarding_credentials(self):
        for status in (301, 302, 307, 308):
            with self.subTest(status=status), patch.object(server.httpx, "post", return_value=response({"status": "COMPLETED", "result": {"ok": True}}, status=status)) as post:
                with self.assertRaises(RuntimeError):
                    server.run(server.BASE, "read-only test")
                self.assertEqual(post.call_count, 1)
                self.assertFalse(post.call_args.kwargs.get("follow_redirects", False))

    def test_timeout_does_not_retry_unknown_operation(self):
        with patch.object(server.httpx, "post", side_effect=httpx.ReadTimeout("private timeout context")) as post:
            with self.assertRaises(RuntimeError) as raised:
                server.run(server.BASE, "test")
        self.assertEqual(post.call_count, 1)
        self.assertNotIn("private timeout context", str(raised.exception))

    def test_connection_error_does_not_expose_details_or_retry(self):
        with patch.object(server.httpx, "post", side_effect=httpx.ConnectError("private connection context")) as post:
            with self.assertRaises(RuntimeError) as raised:
                server.run(server.BASE, "test")
        self.assertEqual(post.call_count, 1)
        self.assertNotIn("private connection context", str(raised.exception))

    def test_invalid_json_returns_controlled_failure(self):
        with patch.object(server.httpx, "post", return_value=response(content=b"<html>unexpected gateway page</html>")):
            with self.assertRaises(RuntimeError):
                server.run(server.BASE, "test")

    def test_nonobject_json_envelopes_return_controlled_failure(self):
        for body in (None, [], ["item"], 7, "string"):
            with self.subTest(body=body), patch.object(server.httpx, "post", return_value=response(content=json.dumps(body).encode())):
                with self.assertRaises(RuntimeError):
                    server.run(server.BASE, "test")

    def test_missing_or_unfinished_status_cannot_be_success(self):
        for body in ({"result": {"doctors": []}}, {}, {"status": "RUNNING"}, {"status": "PENDING"}, {"status": "FAILED"}):
            with self.subTest(body=body), patch.object(server.httpx, "post", return_value=response(body)):
                with self.assertRaises(RuntimeError):
                    server.run(server.BASE, "test")

    def test_completed_without_result_cannot_be_success(self):
        with patch.object(server.httpx, "post", return_value=response({"status": "COMPLETED"})):
            with self.assertRaises(RuntimeError):
                server.run(server.BASE, "test")

    def test_oversized_response_is_rejected(self):
        with patch.object(server.httpx, "post", return_value=response(content=b" " * 2_000_001)):
            with self.assertRaises(RuntimeError):
                server.run(server.BASE, "test")


if __name__ == "__main__":
    unittest.main()
