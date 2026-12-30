"""Regression tests for TinyFish proxy semantics with and without saved profiles."""
import os
import unittest
from unittest.mock import Mock, patch

import server


class ProxyPayloadTests(unittest.TestCase):
    def _run_and_get_payload(self, *, signed_in=False):
        response = Mock()
        response.status_code = 200
        response.content = b'{"status":"COMPLETED","result":{"ok":true}}'
        response.json.return_value = {"status": "COMPLETED", "result": {"ok": True}}
        with patch.object(server, "KEY", "test-key"), patch.object(server.httpx, "post", return_value=response) as post, patch.dict(
            os.environ, {"TINYFISH_PROFILE_ID": "existing-profile"}
        ):
            server.run(server.BASE, "test", signed_in=signed_in)
        return post.call_args.kwargs["json"]

    def test_proxy_is_requested_for_public_runs(self):
        payload = self._run_and_get_payload()
        self.assertEqual(payload["proxy_config"], {"enabled": True, "country_code": "RU"})
        self.assertNotIn("use_profile", payload)
        self.assertNotIn("profile_id", payload)

    def test_saved_profile_run_does_not_send_ignored_proxy_override(self):
        payload = self._run_and_get_payload(signed_in=True)
        self.assertNotIn("proxy_config", payload)
        self.assertTrue(payload["use_profile"])
        self.assertEqual(payload["profile_id"], "existing-profile")

    def test_status_explains_proxy_scope_and_does_not_claim_egress_verification(self):
        with patch.dict(os.environ, {"TINYFISH_PROFILE_ID": "existing-profile"}):
            status = server.get_status()
        self.assertEqual(status["proxy_config_scope"], "non_profile_runs_only")
        self.assertEqual(status["proxy_config_status"], "requested_for_non_profile_runs")
        self.assertEqual(status["profile_proxy_config_source"], "browser_context_profile")
        self.assertIs(status["profile_egress_verified"], False)


if __name__ == "__main__":
    unittest.main()
