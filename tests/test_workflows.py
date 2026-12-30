"""Offline regressions for preparation, confirmation, and returned search data."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


PROFILE = "https://prodoctorov.ru/vrach/123-example/"
PHONE = "+79991234567"


def booking_result(**changes):
    result = {
        "status": "ready",
        "doctor": "Анна Иванова",
        "clinic": "Тестовая клиника",
        "date": "2027-01-05",
        "time": "09:30",
        "address": "Тестовая улица, 1",
        "price": "2500 RUB",
        "patient_name": "Иван Петров",
        # A faulty browser response must not control the local phone mask.
        "patient_phone_masked": PHONE,
        "terms": "Оплата на приёме; отмена бесплатная.",
    }
    result.update(changes)
    return result


def cancellation_result(**changes):
    result = {
        "status": "ready",
        "doctor": "Анна Иванова",
        "date": "2027-01-05",
        "time": "09:30",
        "clinic": "Тестовая клиника",
        "terms": "Бесплатная отмена.",
        "match_count": 1,
        "appointment_id": "APPT-123",
    }
    result.update(changes)
    return result


def payment_result(**changes):
    result = {
        "status": "ready",
        "merchant": "Тестовая клиника",
        "amount": "2500",
        "currency": "RUB",
        "description": "Приём терапевта",
        "method": "Сохранённая карта",
    }
    result.update(changes)
    return result


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        server.PENDING.clear()

    def tearDown(self):
        server.PENDING.clear()

    def prepare(self, action, result=None, **booking_arguments):
        factories = {
            "booking": booking_result,
            "cancellation": cancellation_result,
            "payment": payment_result,
        }
        result = factories[action]() if result is None else copy.deepcopy(result)
        with patch.object(server, "run", return_value=result):
            if action == "booking":
                arguments = {
                    "profile_url": PROFILE,
                    "slot_date": "2027-01-05",
                    "slot_time": "09:30",
                    "patient_name": "Иван Петров",
                    "patient_phone": PHONE,
                }
                arguments.update(booking_arguments)
                return server.prepare_booking(**arguments)
            if action == "cancellation":
                return server.prepare_cancellation("Запись APPT-123 на 5 января")
            return server.prepare_payment(
                "https://payments.example.com/pay/123", "2500", "Приём терапевта"
            )

    def confirm(self, action, prepared):
        return getattr(server, "confirm_" + action)(
            prepared["confirmation_token"], prepared["confirmation_phrase"]
        )

    def assert_rejected(self, result, status="not_ready"):
        self.assertEqual(result["status"], status)
        self.assertNotIn("confirmation_token", result)
        self.assertFalse(server.PENDING)

    def test_booking_normalizes_slot_and_name_and_masks_phone_locally(self):
        prepared = self.prepare(
            "booking",
            booking_result(patient_name="  ИВАН   ПЕТРОВ  "),
            slot_date="05.01.2027",
            slot_time="9:30",
        )
        self.assertEqual(prepared["status"], "awaiting_user_confirmation")
        self.assertEqual(len(server.PENDING), 1)
        mask = prepared["summary"]["patient_phone_masked"]
        self.assertIsInstance(mask, str)
        self.assertNotEqual(mask, PHONE)
        self.assertLessEqual(sum(character.isdigit() for character in mask), 4)
        self.assertTrue(mask.strip())

    def test_booking_rejects_missing_empty_and_wrong_type_details(self):
        fields = (
            "doctor", "clinic", "date", "time", "address", "price",
            "patient_name", "terms",
        )
        for field in fields:
            for value in (None, "  ", 123):
                with self.subTest(field=field, value=value):
                    result = booking_result(**{field: value})
                    if value is None:
                        result.pop(field)
                    self.assert_rejected(self.prepare("booking", result))

    def test_booking_rejects_changed_slot_or_patient(self):
        for changes in (
            {"date": "2027-01-06"},
            {"time": "10:30"},
            {"patient_name": "Другой Пациент"},
            {"date": "2027-02-30"},
            {"time": "29:90"},
        ):
            with self.subTest(changes=changes):
                self.assert_rejected(self.prepare("booking", booking_result(**changes)))

    def test_cancellation_preserves_exact_appointment_identifier(self):
        prepared = self.prepare("cancellation")
        self.assertEqual(prepared["status"], "awaiting_user_confirmation")
        self.assertEqual(prepared["summary"]["appointment_id"], "APPT-123")

    def test_cancellation_requires_complete_unique_match(self):
        for field in ("doctor", "date", "time", "clinic", "terms"):
            with self.subTest(missing=field):
                result = cancellation_result()
                result.pop(field)
                self.assert_rejected(self.prepare("cancellation", result))
        for count in (None, 0, 2, True, "1"):
            with self.subTest(match_count=count):
                self.assert_rejected(self.prepare(
                    "cancellation", cancellation_result(match_count=count)
                ))

    def test_payment_requires_complete_details_and_matching_purpose(self):
        for field in ("merchant", "amount", "currency", "description", "method"):
            for value in (None, "  ", 123):
                with self.subTest(field=field, value=value):
                    result = payment_result(**{field: value})
                    if value is None:
                        result.pop(field)
                    self.assert_rejected(self.prepare("payment", result))
        self.assert_rejected(self.prepare(
            "payment", payment_result(description="Другая услуга")
        ))

    def test_payment_normalizes_purpose_but_rejects_changed_amount(self):
        prepared = self.prepare(
            "payment", payment_result(description="  ПРИЁМ   ТЕРАПЕВТА  ")
        )
        self.assertEqual(prepared["status"], "awaiting_user_confirmation")
        server.PENDING.clear()
        self.assert_rejected(
            self.prepare("payment", payment_result(amount="2501")),
            status="amount_mismatch",
        )

    def test_all_actions_require_site_confirmation_evidence(self):
        evidence = {
            "status": "confirmed", "site_confirmed": True,
            "confirmation": "Сайт подтвердил операцию", "reference": "REF-123",
        }
        for action in ("booking", "cancellation", "payment"):
            with self.subTest(action=action):
                prepared = self.prepare(action)
                with patch.object(server, "run", return_value=copy.deepcopy(evidence)):
                    result = self.confirm(action, prepared)
                self.assertEqual(result["status"], "confirmed")
                self.assertEqual(result["action"], action)
                self.assertNotIn(prepared["confirmation_token"], server.PENDING)

    def test_missing_or_contradictory_final_evidence_is_unconfirmed(self):
        evidence = {
            "status": "confirmed", "site_confirmed": True,
            "confirmation": "Сайт подтвердил операцию", "reference": "REF-123",
        }
        bad_results = (
            {},
            {**evidence, "site_confirmed": "true"},
            {**evidence, "site_confirmed": False},
            {**evidence, "confirmation": "  "},
            {**evidence, "confirmation": {"status": "confirmed"}},
            {**evidence, "reference": ["REF-123"]},
            {**evidence, "status": "completed"},
        )
        for action in ("booking", "cancellation", "payment"):
            for remote_result in bad_results:
                with self.subTest(action=action, result=remote_result):
                    prepared = self.prepare(action)
                    with patch.object(server, "run", return_value=copy.deepcopy(remote_result)):
                        result = self.confirm(action, prepared)
                    self.assertEqual(result["status"], "unconfirmed")
                    self.assertEqual(result["result"]["status"], "unconfirmed")
                    self.assertIs(result["result"]["site_confirmed"], False)
                    for key in ("confirmation", "reference"):
                        if key in result["result"]:
                            self.assertIsInstance(result["result"][key], str)
                    self.assertNotIn(prepared["confirmation_token"], server.PENDING)

    def test_booking_and_payment_need_reference_but_cancellation_does_not(self):
        evidence = {
            "status": "confirmed", "site_confirmed": True,
            "confirmation": "Сайт подтвердил операцию", "reference": "",
        }
        for action in ("booking", "cancellation", "payment"):
            with self.subTest(action=action):
                prepared = self.prepare(action)
                with patch.object(server, "run", return_value=copy.deepcopy(evidence)):
                    result = self.confirm(action, prepared)
                expected = "confirmed" if action == "cancellation" else "unconfirmed"
                self.assertEqual(result["status"], expected)

    def test_stopped_outcomes_are_preserved_only_without_site_confirmation(self):
        for status in ("not_completed", "changed", "blocked"):
            for confirmed in (False, True):
                with self.subTest(status=status, site_confirmed=confirmed):
                    prepared = self.prepare("booking")
                    evidence = {
                        "status": status, "site_confirmed": confirmed,
                        "confirmation": "Условия изменились", "reference": "",
                    }
                    with patch.object(server, "run", return_value=evidence):
                        result = self.confirm("booking", prepared)
                    self.assertEqual(result["status"], "unconfirmed" if confirmed else status)

    def test_timeout_consumes_token_and_retry_cannot_repeat_remote_action(self):
        for action in ("booking", "cancellation", "payment"):
            with self.subTest(action=action):
                prepared = self.prepare(action)
                with patch.object(server, "run", side_effect=RuntimeError("TinyFish: таймаут")) as remote:
                    try:
                        result = self.confirm(action, prepared)
                    except RuntimeError:
                        pass
                    else:
                        self.assertEqual(result["status"], "unconfirmed")
                    self.assertNotIn(prepared["confirmation_token"], server.PENDING)
                    with self.assertRaises(ValueError):
                        self.confirm(action, prepared)
                    self.assertEqual(remote.call_count, 1)

    def test_staging_prunes_abandoned_expired_patient_payloads(self):
        with patch.object(server.time, "monotonic", return_value=1000):
            expired = server.stage("booking", {"phone": PHONE}, {"doctor": "Example"})
        with patch.object(server.time, "monotonic", return_value=1000 + server.TTL + 1):
            current = server.stage("payment", {}, {})
        self.assertNotIn(expired["confirmation_token"], server.PENDING)
        self.assertIn(current["confirmation_token"], server.PENDING)
        self.assertEqual(len(server.PENDING), 1)

    def test_consuming_prunes_other_expired_tokens(self):
        with patch.object(server.time, "monotonic", return_value=1000):
            expired = server.stage("booking", {"phone": PHONE}, {})
        with patch.object(server.time, "monotonic", return_value=1000 + server.TTL - 1):
            current = server.stage("payment", {}, {})
        with patch.object(server.time, "monotonic", return_value=1000 + server.TTL + 1):
            server.consume(current["confirmation_token"], "payment", current["confirmation_phrase"])
        self.assertNotIn(expired["confirmation_token"], server.PENDING)
        self.assertFalse(server.PENDING)

    def test_pending_storage_is_bounded(self):
        with patch.object(server.time, "monotonic", return_value=1000):
            for _ in range(128):
                server.stage("booking", {}, {})
            try:
                server.stage("booking", {}, {})
            except (RuntimeError, ValueError):
                pass
        self.assertLessEqual(len(server.PENDING), 128)

    def test_search_rejects_malformed_collection_or_boolean(self):
        responses = [
            {"doctors": value, "blocked": False, "search_notes": ""}
            for value in (None, {}, "doctors")
        ] + [
            {"doctors": [], "blocked": value, "search_notes": ""}
            for value in ("false", 0, 1, None)
        ]
        for response in responses:
            with self.subTest(response=response):
                with patch.object(server, "run", return_value=response):
                    with self.assertRaises((ValueError, RuntimeError)):
                        server.search_doctors("Терапевт")

    def test_search_never_returns_missing_names_or_foreign_profile_urls(self):
        invalid_doctors = [
            {"profile_url": PROFILE},
            {"name": None, "profile_url": PROFILE},
            {"name": "  ", "profile_url": PROFILE},
            {"name": "Example", "profile_url": "https://example.com/doctor"},
        ]
        response = {"doctors": invalid_doctors, "blocked": False, "search_notes": ""}
        with patch.object(server, "run", return_value=response):
            try:
                result = server.search_doctors("Терапевт")
            except (ValueError, RuntimeError):
                return
        self.assertEqual(result["doctors"], [])
        self.assertEqual(result["count"], 0)

    def test_search_enforces_configured_limit_and_preserves_boolean(self):
        response = {
            "doctors": [
                {"name": "Врач " + str(index), "profile_url": f"https://prodoctorov.ru/vrach/{index}/"}
                for index in range(5)
            ],
            "blocked": False,
            "search_notes": "Проверено",
        }
        with patch.object(server, "MAX_DOCTORS", 2), patch.object(server, "run", return_value=response):
            result = server.search_doctors("Терапевт")
        self.assertEqual(len(result["doctors"]), 2)
        self.assertEqual(result["count"], 2)
        self.assertIs(result["blocked"], False)


if __name__ == "__main__":
    unittest.main()
