import ast
import unittest
from pathlib import Path


class StaticContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path("server.py").read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_server_parses(self):
        self.assertIsNotNone(self.tree)

    def test_six_mcp_tools_exist(self):
        names = {
            node.name for node in ast.walk(self.tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        expected = {
            "search_doctors", "inspect_doctor", "check_availability",
            "prepare_booking", "check_existing_appointments", "cancel_appointment",
        }
        self.assertTrue(expected.issubset(names))

    def test_api_key_is_read_from_environment(self):
        self.assertIn('os.getenv("TINYFISH_API_KEY"', self.source)
        self.assertNotIn("sk-", self.source)

    def test_cancellation_has_confirmation_gate(self):
        self.assertIn("if not confirm_cancellation:", self.source)
        self.assertIn('"status": "confirmation_required"', self.source)

    def test_booking_is_not_auto_submitted(self):
        self.assertIn("Не отправляй форму", self.source)
        self.assertIn("def prepare_booking(", self.source)

    def test_profile_urls_are_restricted(self):
        self.assertIn('host == "prodoctorov.ru" or host.endswith(".prodoctorov.ru")', self.source)


if __name__ == "__main__":
    unittest.main()
