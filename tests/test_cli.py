"""Exercise the public CLI from outside the checkout."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def run_cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "cli.py"), *args],
                                capture_output=True, text=True, cwd=ROOT.parent, timeout=10)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout if success else result.stderr

    def test_quick_start(self):
        demo = json.loads(self.run_cli("--json"))
        self.assertEqual([r["action"] for r in demo.values()], ["ANSWER", "ABSTAIN", "REVISE"])
        self.assertIn("1/3 supported", self.run_cli())
        self.assertIn("buildnext-2026", self.run_cli("--list"))
        self.assertIn("[E01 · Registration]", self.run_cli("--policy", "buildnext-2026", "--show"))

    def test_two_utf8_files(self):
        ref = "# Delivery\r\n- Delivery costs ₹400."
        with tempfile.TemporaryDirectory() as folder:
            policy, answer = Path(folder) / "rules.md", Path(folder) / "reply.txt"
            policy.write_bytes(ref.encode("utf-8-sig"))
            answer.write_bytes("Delivery costs ₹500.".encode())
            result = json.loads(self.run_cli("--file", policy, "--answer-file", answer, "--json"))
        row = result["claims"][0]
        self.assertEqual(row["verdict"], "CONTRADICTED")
        quote = row["evidence"][0]
        self.assertEqual(ref[quote["start"]:quote["end"]], quote["quote"])

    def test_eligibility_and_replay(self):
        output = self.run_cli("--policy", "buildnext-2026", "--facts",
                              '{"age": 21, "student": true, "team_size": 3}')
        self.assertEqual(output.count("?"), 1)
        self.assertIn("E07", output)
        data = json.loads(self.run_cli("--luna", "--json"))
        self.assertEqual(data["revised"]["grounded_percent"], 100)
        self.assertEqual(data["eligibility"]["action"], "CLARIFY")

    def test_explain_invalid_input(self):
        self.assertIn("Choose", self.run_cli("--answer", "Test", success=False))
        self.assertIn("Facts", self.run_cli("--policy", "buildnext-2026", "--facts", "[]", success=False))
        self.assertIn("Unknown", self.run_cli("--policy", "bad-id", "--answer", "X", success=False))
