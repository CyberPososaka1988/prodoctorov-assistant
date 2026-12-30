import asyncio
import importlib
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)); server=importlib.import_module("server")

class Tests(unittest.TestCase):
    def setUp(self):
        server.PENDING.clear()

    def tearDown(self):
        server.PENDING.clear()

    def test_tools_registered(self):
        self.assertIsInstance(server.mcp, FastMCP)
        registered = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
        expected = {
            "search_doctors", "inspect_doctor", "check_availability",
            "check_existing_appointments", "prepare_booking", "confirm_booking",
            "prepare_cancellation", "confirm_cancellation", "prepare_payment",
            "confirm_payment", "cancel_appointment",
        }
        self.assertTrue(expected.issubset(registered), expected - registered)
    def test_doctor_url_allowlist(self):
        self.assertEqual(server.doctor_url("https://prodoctorov.ru/vrach/1/"),"https://prodoctorov.ru/vrach/1/")
        self.assertEqual(server.doctor_url("https://spb.prodoctorov.ru/vrach/1/"),"https://spb.prodoctorov.ru/vrach/1/")
        for u in ("http://prodoctorov.ru/","https://prodoctorov.ru.evil.test/","https://evil.test/","https://x@prodoctorov.ru/","https://prodoctorov.ru:444/"):
            with self.assertRaises(ValueError): server.doctor_url(u)
    def test_confirmation_exact_one_time_and_expiry(self):
        item=server.stage("booking",{"slot":"10:00"},{"price":"2000 ₽"}); token=item["confirmation_token"]
        with self.assertRaisesRegex(ValueError,"не совпадает"): server.consume(token,"booking","да")
        self.assertEqual(server.consume(token,"booking",item["confirmation_phrase"])["payload"]["slot"],"10:00")
        with self.assertRaisesRegex(ValueError,"не найден"): server.consume(token,"booking",item["confirmation_phrase"])
        expired=server.stage("payment",{},{}); server.PENDING[expired["confirmation_token"]]["expires"]=0
        with self.assertRaisesRegex(ValueError,"истёк"): server.consume(expired["confirmation_token"],"payment",expired["confirmation_phrase"])
    def test_confirmation_action_binding(self):
        item=server.stage("payment",{}, {})
        with self.assertRaisesRegex(ValueError,"не найден"): server.consume(item["confirmation_token"],"booking",item["confirmation_phrase"])
    def test_signed_in_requires_profile_before_network(self):
        old_key=server.KEY; old_profile=os.environ.pop("TINYFISH_PROFILE_ID",None)
        try:
            server.KEY="test"
            with patch.object(server.httpx,"post") as post:
                with self.assertRaisesRegex(RuntimeError,"TINYFISH_PROFILE_ID"): server.run(server.BASE,"test",signed_in=True)
                post.assert_not_called()
        finally:
            server.KEY=old_key
            if old_profile is not None: os.environ["TINYFISH_PROFILE_ID"]=old_profile
    def test_payment_url_requires_https(self):
        with self.assertRaises(ValueError): server.prepare_payment("http://example.com/pay","1000 ₽","visit")
    def test_input_limits(self):
        with self.assertRaises(ValueError): server.text("x"*501,"query")
    def test_remote_error_body_not_exposed(self):
        class Response:
            status_code=400; is_error=True; content=b"private patient data"
        old=server.KEY
        try:
            server.KEY="test"
            with patch.object(server.httpx,"post",return_value=Response()):
                with self.assertRaises(RuntimeError) as e: server.run(server.BASE,"test")
            self.assertNotIn("private patient data",str(e.exception))
        finally: server.KEY=old

if __name__=="__main__": unittest.main()
