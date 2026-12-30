"""Behavior tests using the real MCP SDK and an isolated browser boundary."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server

PROFILE_URL = "https://prodoctorov.ru/vrach/123-example/"
BOOKING_ARGS = (PROFILE_URL, "2027-01-15", "10:00", "Тестовый Пациент", "+79000000000")


def booking_result():
    return {
        "doctor": "Тестовый Врач",
        "clinic": "Тестовая клиника",
        "date": "2027-01-15",
        "time": "10:00",
        "address": "Тестовый адрес",
        "price": "2000 ₽",
        "patient_name": "Тестовый Пациент",
        "patient_phone_masked": "+7*******000",
        "terms": "Оплата после приёма",
        "status": "ready",
    }


class InputTests(unittest.TestCase):
    def test_doctor_url_allowlist(self):
        for url in (PROFILE_URL, "https://spb.prodoctorov.ru/vrach/1/"):
            with self.subTest(url=url):
                self.assertEqual(server.doctor_url(url), url)

    def test_doctor_url_rejects_external_or_ambiguous_urls(self):
        for url in (
            "http://prodoctorov.ru/", "https://prodoctorov.ru.evil.test/",
            "https://evil.test/", "https://x@prodoctorov.ru/",
            "https://prodoctorov.ru:444/", "https://prodoctorov.ru:invalid/",
            "https://prodoctorov.ru/#fragment", "https://prodoctorov.ru/\nother",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                server.doctor_url(url)

    def test_text_rejects_empty_or_oversized_values(self):
        for value in ("", "   ", None, 7, "x" * 501):
            with self.subTest(value=value), self.assertRaises(ValueError):
                server.text(value, "query")

    def test_payment_url_rejected_before_browser_run(self):
        for url in ("http://example.com/pay", "https://user:pass@example.com/pay", "https://example.com:444/pay"):
            with self.subTest(url=url), patch.object(server, "run") as run:
                with self.assertRaises(ValueError):
                    server.prepare_payment(url, "1000 ₽", "Тестовый приём")
                run.assert_not_called()


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        server.PENDING.clear()

    def tearDown(self):
        server.PENDING.clear()

    def test_exact_phrase_required_and_token_single_use(self):
        prepared = server.stage("booking", {"slot": "10:00"}, {"price": "2000 ₽"})
        token = prepared["confirmation_token"]
        with self.assertRaises(ValueError):
            server.consume(token, "booking", "да")
        self.assertIn(token, server.PENDING)
        consumed = server.consume(token, "booking", prepared["confirmation_phrase"])
        self.assertEqual(consumed["payload"]["slot"], "10:00")
        with self.assertRaises(ValueError):
            server.consume(token, "booking", prepared["confirmation_phrase"])

    def test_action_bound_token_is_not_consumed_by_wrong_tool(self):
        prepared = server.stage("payment", {}, {"amount": "1000"})
        token = prepared["confirmation_token"]
        with self.assertRaises(ValueError):
            server.consume(token, "booking", prepared["confirmation_phrase"])
        self.assertIn(token, server.PENDING)

    def test_expired_token_is_removed(self):
        prepared = server.stage("booking", {}, {})
        token = prepared["confirmation_token"]
        server.PENDING[token]["expires"] = 0
        with self.assertRaises(ValueError):
            server.consume(token, "booking", prepared["confirmation_phrase"])
        self.assertNotIn(token, server.PENDING)

    def test_staging_prunes_expired_patient_data(self):
        old = server.stage("booking", {"name": "Тестовый Пациент"}, {})
        server.PENDING[old["confirmation_token"]]["expires"] = 0
        new = server.stage("booking", {}, {})
        self.assertNotIn(old["confirmation_token"], server.PENDING)
        self.assertIn(new["confirmation_token"], server.PENDING)

    def test_staged_approval_is_a_snapshot(self):
        payload = {"slot": "10:00", "nested": {"name": "Тестовый Пациент"}}
        summary = {"price": "2000 ₽", "nested": {"clinic": "Клиника А"}}
        expected_payload, expected_summary = deepcopy(payload), deepcopy(summary)
        prepared = server.stage("booking", payload, summary)
        payload["nested"]["name"] = "Изменённое имя"
        summary["price"] = "9000 ₽"
        prepared["summary"]["nested"]["clinic"] = "Клиника Б"
        item = server.consume(prepared["confirmation_token"], "booking", prepared["confirmation_phrase"])
        self.assertEqual(item["payload"], expected_payload)
        self.assertEqual(item["summary"], expected_summary)

    def test_concurrent_confirmation_has_exactly_one_winner(self):
        prepared = server.stage("booking", {}, {})
        start = threading.Barrier(8)

        def consume_once():
            start.wait(timeout=5)
            try:
                server.consume(prepared["confirmation_token"], "booking", prepared["confirmation_phrase"])
            except ValueError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: consume_once(), range(8)))
        self.assertEqual(sum(results), 1)
        self.assertNotIn(prepared["confirmation_token"], server.PENDING)

    def test_uncertain_remote_outcome_cannot_replay_booking(self):
        prepared = server.stage("booking", {
            "url": PROFILE_URL, "date": "2027-01-15", "time": "10:00",
            "name": "Тестовый Пациент", "phone": "+79000000000",
        }, booking_result())
        with patch.object(server, "run", side_effect=RuntimeError("timeout")) as run:
            with self.assertRaises(RuntimeError):
                server.confirm_booking(prepared["confirmation_token"], prepared["confirmation_phrase"])
            with self.assertRaises(ValueError):
                server.confirm_booking(prepared["confirmation_token"], prepared["confirmation_phrase"])
        self.assertEqual(run.call_count, 1)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        server.PENDING.clear()

    def tearDown(self):
        server.PENDING.clear()

    def test_valid_booking_is_only_staged(self):
        with patch.object(server, "run", return_value=booking_result()) as run:
            result = server.prepare_booking(*BOOKING_ARGS)
        self.assertEqual(result["status"], "awaiting_user_confirmation")
        self.assertEqual(run.call_count, 1)
        self.assertIn(result["confirmation_token"], server.PENDING)
        self.assertNotIn(BOOKING_ARGS[-1], str(result))

    def test_browser_cannot_supply_unmasked_phone_to_summary(self):
        observed = booking_result()
        observed["patient_phone_masked"] = BOOKING_ARGS[-1]
        with patch.object(server, "run", return_value=observed):
            result = server.prepare_booking(*BOOKING_ARGS)
        self.assertEqual(result["status"], "awaiting_user_confirmation")
        self.assertNotIn(BOOKING_ARGS[-1], str(result))

    def test_ready_missing_critical_information_never_gets_token(self):
        for field in ("doctor", "clinic", "address", "price", "date", "time", "terms"):
            for value in (None, "", "   "):
                with self.subTest(field=field, value=value):
                    result = booking_result()
                    result[field] = value
                    with patch.object(server, "run", return_value=result):
                        prepared = server.prepare_booking(*BOOKING_ARGS)
                    self.assertEqual(prepared["status"], "not_ready")
                    self.assertNotIn("confirmation_token", prepared)
                    self.assertFalse(server.PENDING)

    def test_ready_different_slot_never_gets_token(self):
        for field, value in (("date", "2027-01-16"), ("time", "11:00")):
            with self.subTest(field=field):
                result = booking_result()
                result[field] = value
                with patch.object(server, "run", return_value=result):
                    prepared = server.prepare_booking(*BOOKING_ARGS)
                self.assertEqual(prepared["status"], "not_ready")
                self.assertFalse(server.PENDING)

    def test_not_ready_browser_response_does_not_stage_action(self):
        with patch.object(server, "run", return_value={"status": "blocked", "reason": "CAPTCHA"}):
            result = server.prepare_booking(*BOOKING_ARGS)
        self.assertEqual(result["status"], "not_ready")
        self.assertFalse(server.PENDING)

    def test_invalid_dates_and_times_rejected_before_network(self):
        for date, time in (("tomorrow", "10:00"), ("2027-02-30", "10:00"), ("2027-01-15", "25:00"), ("2027-01-15", "10:75")):
            with self.subTest(date=date, time=time), patch.object(server, "run") as run:
                with self.assertRaises(ValueError):
                    server.prepare_booking(PROFILE_URL, date, time, *BOOKING_ARGS[3:])
                run.assert_not_called()

    def test_cancellation_not_ready_does_not_stage_action(self):
        with patch.object(server, "run", return_value={"status": "not_found"}):
            result = server.prepare_cancellation("Тестовая запись")
        self.assertEqual(result["status"], "not_ready")
        self.assertFalse(server.PENDING)


class RuntimeTests(unittest.TestCase):
    def test_status_is_local_and_does_not_expose_api_key(self):
        with patch.object(server, "KEY", "private-test-key"), patch.object(server.httpx, "post") as post:
            result = server.get_status()
        self.assertIsInstance(result, dict)
        self.assertNotIn("private-test-key", str(result))
        post.assert_not_called()

    def test_missing_api_key_fails_before_network(self):
        with patch.object(server, "KEY", ""), patch.object(server.httpx, "post") as post:
            with self.assertRaises(RuntimeError):
                server.run(server.BASE, "test")
        post.assert_not_called()

    def test_signed_in_requires_profile_before_network(self):
        with patch.object(server, "KEY", "test"), patch.dict(os.environ, {"TINYFISH_PROFILE_ID": ""}), patch.object(server.httpx, "post") as post:
            with self.assertRaises(RuntimeError):
                server.run(server.BASE, "test", signed_in=True)
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
