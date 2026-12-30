"""Critical workflow tests with fictional data and a fully mocked browser."""

from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import sys
import traceback
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


BOOKING = {
    "doctor": "Тестовый Врач", "clinic": "Тестовая клиника",
    "date": "2027-01-15", "time": "10:00", "address": "Тестовый адрес",
    "price": "2000 ₽", "patient_name": "Тестовый Пациент",
    "patient_phone_masked": "+7*******000", "terms": "Оплата после приёма", "status": "ready",
}
CANCELLATION = {
    "appointment_id": "appointment-test-1", "doctor": "Тестовый Врач",
    "clinic": "Тестовая клиника", "date": "2027-01-15", "time": "10:00",
    "terms": "Отмена без комиссии", "status": "ready",
}
PAYMENT = {
    "merchant": "Тестовая клиника", "amount": "2000", "currency": "RUB",
    "description": "Тестовый приём", "method": "Сохранённый способ", "status": "ready",
}


def prepare(action):
    if action == "booking":
        with patch.object(server, "run", return_value=deepcopy(BOOKING)):
            return server.prepare_booking("https://prodoctorov.ru/vrach/123/", "2027-01-15", "10:00", "Тестовый Пациент", "+79000000000")
    if action == "cancellation":
        with patch.object(server, "run", return_value=deepcopy(CANCELLATION)):
            return server.prepare_cancellation("appointment-test-1")
    with patch.object(server, "run", return_value=deepcopy(PAYMENT)):
        return server.prepare_payment("https://payments.example.com/receipt", "2 000,00 ₽", "Тестовый приём")


def finish(action, prepared, observed):
    confirm = getattr(server, "confirm_" + action)
    with patch.object(server, "run", return_value=observed):
        return confirm(prepared["confirmation_token"], prepared["confirmation_phrase"])


def completed(action, summary):
    identifier = "transaction_id" if action == "payment" else "appointment_id"
    return {
        "status": "completed", "site_confirmed": True,
        "confirmation_text": "Тестовое подтверждение сайта",
        identifier: summary.get(identifier, "new-test-id"), "details": deepcopy(summary),
    }


class CriticalWorkflowTests(unittest.TestCase):
    def setUp(self):
        server.PENDING.clear()

    def tearDown(self):
        server.PENDING.clear()

    def test_confirmed_result_requires_matching_site_evidence(self):
        for action in ("booking", "cancellation", "payment"):
            with self.subTest(action=action):
                prepared = prepare(action)
                observed = completed(action, prepared["summary"])
                self.assertEqual(finish(action, prepared, observed)["status"], "completed")

    def test_unconfirmed_evidence_never_reports_completion(self):
        for action in ("booking", "cancellation", "payment"):
            identifier = "transaction_id" if action == "payment" else "appointment_id"
            for field, value in (("status", "not_completed"), ("site_confirmed", False), ("site_confirmed", "true"), ("confirmation_text", "   "), (identifier, ""), ("details", {})):
                with self.subTest(action=action, field=field, value=value):
                    prepared = prepare(action)
                    observed = completed(action, prepared["summary"])
                    observed[field] = value
                    self.assertNotEqual(finish(action, prepared, observed)["status"], "completed")

    def test_changed_approved_details_never_report_completion(self):
        for action, field, changed in (("booking", "price", "9000 ₽"), ("cancellation", "terms", "Комиссия 1000 ₽"), ("payment", "merchant", "Другой получатель")):
            with self.subTest(action=action):
                prepared = prepare(action)
                observed = completed(action, prepared["summary"])
                observed["details"][field] = changed
                self.assertEqual(finish(action, prepared, observed)["status"], "unconfirmed")

    def test_booking_for_different_patient_is_not_confirmed(self):
        prepared = prepare("booking")
        observed = completed("booking", prepared["summary"])
        observed["details"]["patient_name"] = "Другой Пациент"
        self.assertEqual(finish("booking", prepared, observed)["status"], "unconfirmed")

    def test_cancellation_top_level_identifier_must_match_approved_record(self):
        prepared = prepare("cancellation")
        observed = completed("cancellation", prepared["summary"])
        observed["appointment_id"] = "another-appointment"
        self.assertEqual(finish("cancellation", prepared, observed)["status"], "unconfirmed")

    def test_cancellation_requires_unique_identifier_clinic_and_terms(self):
        for field in ("appointment_id", "clinic", "terms"):
            for value in ("", "   ", None):
                with self.subTest(field=field, value=value):
                    result = deepcopy(CANCELLATION)
                    result[field] = value
                    with patch.object(server, "run", return_value=result):
                        prepared = server.prepare_cancellation("Тестовая запись")
                    self.assertEqual(prepared["status"], "not_ready")
                    self.assertFalse(server.PENDING)

    def test_payment_amount_uses_decimal_normalization(self):
        self.assertEqual(server.money("2\u00a0000,10 ₽"), Decimal("2000.10"))
        prepared = prepare("payment")
        self.assertEqual(prepared["summary"]["amount"], "2000.00")
        self.assertEqual(prepared["summary"]["currency"], "RUB")

    def test_payment_amount_currency_and_purpose_mismatches_never_stage(self):
        for field, value in (("amount", "2001"), ("currency", "USD"), ("description", "Другое назначение")):
            with self.subTest(field=field):
                result = deepcopy(PAYMENT)
                result[field] = value
                with patch.object(server, "run", return_value=result):
                    prepared = server.prepare_payment("https://payments.example.com/receipt", "2000 ₽", "Тестовый приём")
                self.assertNotIn("confirmation_token", prepared)
                self.assertNotEqual(prepared["status"], "awaiting_user_confirmation")
                self.assertFalse(server.PENDING)

    def test_payment_final_amount_is_normalized_before_comparison(self):
        prepared = prepare("payment")
        observed = completed("payment", prepared["summary"])
        observed["details"]["amount"] = "2 000,00 ₽"
        self.assertEqual(finish("payment", prepared, observed)["status"], "completed")


class StructuredOutputTests(unittest.TestCase):
    def test_validation_traceback_does_not_expose_result_values(self):
        private_marker = "SENSITIVE_RESULT_MARKER_DO_NOT_LOG"
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"]}
        try:
            server._validate_result({"count": private_marker}, schema)
        except RuntimeError as exc:
            formatted = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        else:
            self.fail("Malformed sensitive result was accepted")
        self.assertNotIn(private_marker, formatted)

    def test_all_output_schemas_use_supported_tinyfish_keywords(self):
        allowed = {"type", "properties", "required", "items", "enum", "format", "minItems", "maxItems", "minimum", "maximum", "anyOf", "nullable", "propertyOrdering"}
        schemas = {name: value for name, value in vars(server).items() if name.endswith("_SCHEMA") and isinstance(value, dict)}
        schemas.update({
            "FINAL_BOOKING": server.final_schema(server.BOOKING_FIELDS, "appointment_id"),
            "FINAL_CANCELLATION": server.final_schema(server.CANCELLATION_FIELDS, "appointment_id"),
            "FINAL_PAYMENT": server.final_schema(server.PAYMENT_FIELDS, "transaction_id"),
        })

        def inspect_schema(schema, path):
            self.assertFalse(set(schema) - allowed, f"Unsupported output keyword at {path}: {set(schema) - allowed}")
            for key, value in schema.get("properties", {}).items():
                inspect_schema(value, f"{path}.properties.{key}")
            if "items" in schema:
                inspect_schema(schema["items"], path + ".items")
            for index, branch in enumerate(schema.get("anyOf", [])):
                inspect_schema(branch, f"{path}.anyOf[{index}]")

        for name, schema in schemas.items():
            with self.subTest(schema=name):
                inspect_schema(schema, name)


if __name__ == "__main__":
    unittest.main()
