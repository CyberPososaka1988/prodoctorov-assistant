"""Offline contract tests for the TinyProfile setup helper."""
import unittest
from unittest.mock import patch

import httpx

import setup_tinyprofile as setup


def response(payload=None, status=200, content=None):
    request = httpx.Request("POST", f"{setup.API_BASE}/test")
    if content is not None:
        return httpx.Response(status, content=content, request=request)
    return httpx.Response(status, json=payload or {}, request=request)


class TinyProfileSetupTests(unittest.TestCase):
    def test_setup_session_uses_existing_profile_and_official_endpoint(self):
        body = {
            "session_id": "sess-test",
            "cdp_url": "wss://browser.example.test/cdp",
            "base_url": "https://browser.example.test",
        }
        with patch.object(setup.httpx, "post", return_value=response(body)) as post:
            result = setup.start_setup_session(
                "prof_existing", setup.DEFAULT_LOGIN_URL, 1800, "test-key"
            )
        self.assertEqual(result["session_id"], "sess-test")
        self.assertEqual(
            post.call_args.args[0],
            f"{setup.API_BASE}/profiles/prof_existing/setup-session",
        )
        self.assertEqual(post.call_args.kwargs["json"], {
            "url": setup.DEFAULT_LOGIN_URL,
            "timeout_seconds": 1800,
        })
        self.assertEqual(post.call_args.kwargs["headers"]["X-API-Key"], "test-key")
        self.assertFalse(post.call_args.kwargs["trust_env"])
        self.assertFalse(post.call_args.kwargs["follow_redirects"])

    def test_profile_id_is_url_encoded(self):
        body = {"session_id": "s", "cdp_url": "wss://x.test/cdp", "base_url": "https://x.test"}
        with patch.object(setup.httpx, "post", return_value=response(body)) as post:
            setup.start_setup_session("prof/a", setup.DEFAULT_LOGIN_URL, 1800, "k")
        self.assertIn("/profiles/prof%2Fa/setup-session", post.call_args.args[0])

    def test_inspector_url_uses_first_nonblank_page(self):
        pages = [
            {"url": "about:blank", "devtoolsFrontendUrl": "/devtools/blank"},
            {"url": "https://prodoctorov.ru/profile/login/", "devtoolsFrontendUrl": "/devtools/page/1"},
        ]
        request = httpx.Request("GET", "https://session.example.test/pages")
        result = httpx.Response(200, json=pages, request=request)
        with patch.object(setup.httpx, "get", return_value=result):
            inspector = setup.get_inspector_url("https://session.example.test")
        self.assertEqual(inspector, "https://session.example.test/devtools/page/1")

    def test_inspector_url_rejects_cross_origin_target(self):
        pages = [{"url": "https://prodoctorov.ru/", "devtoolsFrontendUrl": "https://evil.example/inspect"}]
        request = httpx.Request("GET", "https://session.example.test/pages")
        result = httpx.Response(200, json=pages, request=request)
        with patch.object(setup.httpx, "get", return_value=result):
            with self.assertRaises(RuntimeError):
                setup.get_inspector_url("https://session.example.test", attempts=1)

    def test_setup_rejects_non_prodoctorov_urls_before_network(self):
        for url in ("http://prodoctorov.ru/", "https://prodoctorov.ru.evil.test/", "https://example.com/"):
            with self.subTest(url=url), patch.object(setup.httpx, "post") as post:
                with self.assertRaises(ValueError):
                    setup.start_setup_session("prof", url, 1800, "k")
                post.assert_not_called()

    def test_setup_rejects_missing_session_fields(self):
        for body in ({}, {"session_id": "s"}, {"session_id": "s", "cdp_url": "https://x.test", "base_url": "https://x.test"}):
            with self.subTest(body=body), patch.object(setup.httpx, "post", return_value=response(body)):
                with self.assertRaises(RuntimeError):
                    setup.start_setup_session("prof", setup.DEFAULT_LOGIN_URL, 1800, "k")

    def test_setup_rejects_invalid_timeout(self):
        with patch.object(setup.httpx, "post") as post:
            with self.assertRaises(ValueError):
                setup.start_setup_session("prof", setup.DEFAULT_LOGIN_URL, 4, "k")
            post.assert_not_called()

    def test_missing_api_key_fails_before_network(self):
        with patch.object(setup.httpx, "post") as post:
            with self.assertRaisesRegex(RuntimeError, "TINYFISH_API_KEY"):
                setup.start_setup_session("prof", setup.DEFAULT_LOGIN_URL, 1800, "")
            post.assert_not_called()

    def test_save_uses_session_id_only(self):
        with patch.object(setup.httpx, "post", return_value=response({"saved": True})) as post:
            result = setup.save_setup_session("prof_existing", "sess-1", "k")
        self.assertEqual(result, {"saved": True})
        self.assertEqual(post.call_args.args[0], f"{setup.API_BASE}/profiles/prof_existing/save")
        self.assertEqual(post.call_args.kwargs["json"], {"session_id": "sess-1"})

    def test_cancel_uses_official_setup_session_cancel_endpoint(self):
        with patch.object(setup.httpx, "post", return_value=response({"cancelled": True})) as post:
            result = setup.cancel_setup_session("prof_existing", "sess-1", "k")
        self.assertEqual(result, {"cancelled": True})
        self.assertEqual(
            post.call_args.args[0],
            f"{setup.API_BASE}/profiles/prof_existing/setup-session/cancel",
        )
        self.assertEqual(post.call_args.kwargs["json"], {"session_id": "sess-1"})

    def test_interactive_decline_cancels_temporary_session(self):
        import builtins
        import sys
        from types import ModuleType, SimpleNamespace

        page = SimpleNamespace(
            url="https://prodoctorov.ru/profile/login/",
            wait_for_load_state=lambda *args, **kwargs: None,
        )
        browser = SimpleNamespace(contexts=[SimpleNamespace(pages=[page])])
        playwright = SimpleNamespace(
            chromium=SimpleNamespace(connect_over_cdp=lambda _: browser)
        )
        class Manager:
            def __enter__(self):
                return playwright

            def __exit__(self, *args):
                return False

        manager = Manager()
        package = ModuleType("playwright")
        package.__path__ = []
        api = ModuleType("playwright.sync_api")
        api.sync_playwright = lambda: manager

        with (
            patch.dict(sys.modules, {"playwright": package, "playwright.sync_api": api}),
            patch.object(setup, "start_setup_session", return_value={
                "session_id": "sess-1",
                "cdp_url": "wss://browser.example.test/cdp",
                "base_url": "https://browser.example.test",
            }),
            patch.object(setup, "get_inspector_url", return_value="https://browser.example.test/devtools"),
            patch.object(setup.webbrowser, "open", return_value=True),
            patch.object(builtins, "input", return_value="NO"),
            patch.object(setup, "save_setup_session") as save,
            patch.object(setup, "cancel_setup_session") as cancel,
        ):
            setup.run_interactive("prof_existing", setup.DEFAULT_LOGIN_URL, 1800, "k")

        save.assert_not_called()
        cancel.assert_called_once_with("prof_existing", "sess-1", "k")

    def test_http_error_body_is_not_exposed(self):
        marker = "private-session-cookie-marker"
        with patch.object(setup.httpx, "post", return_value=response({"error": marker}, status=403)):
            with self.assertRaises(RuntimeError) as raised:
                setup.start_setup_session("prof", setup.DEFAULT_LOGIN_URL, 1800, "k")
        self.assertNotIn(marker, str(raised.exception))

    def test_non_json_and_non_object_responses_are_rejected(self):
        with patch.object(setup.httpx, "post", return_value=response(content=b"not-json")):
            with self.assertRaises(RuntimeError):
                setup.start_setup_session("prof", setup.DEFAULT_LOGIN_URL, 1800, "k")
        with patch.object(setup.httpx, "post", return_value=response(["unexpected"])):
            with self.assertRaises(RuntimeError):
                setup.start_setup_session("prof", setup.DEFAULT_LOGIN_URL, 1800, "k")


if __name__ == "__main__":
    unittest.main()
