"""Regression tests for the default TinyFish proxy configuration."""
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

    def test_russian_proxy_is_default_for_public_runs(self):
        payload = self._run_and_get_payload()
        self.assertEqual(payload["proxy_config"], {"enabled": True, "country_code": "RU"})

    def test_russian_proxy_is_also_requested_with_existing_profile(self):
        payload = self._run_and_get_payload(signed_in=True)
        self.assertEqual(payload["proxy_config"], {"enabled": True, "country_code": "RU"})
        self.assertTrue(payload["use_profile"])
        self.assertEqual(payload["profile_id"], "existing-profile")


if __name__ == "__main__":
    unittest.main()
