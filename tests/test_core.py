import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from groundcheck import (check_grounding, evaluate_conditions,
                         get_policy, list_policies, find_evidence)
from groundcheck.rules import YES, NO, UNKNOWN
from experimental.website import extract_policy_from_url

ROOT = Path(__file__).resolve().parents[1]
EVENT = dict(policy_id="buildnext-2026", version="1.2")


def check(answer, **kwargs):
    return check_grounding(answer, **EVENT, **kwargs)


def verdict(answer):
    return check(answer)["claims"][0]["verdict"]


class GroundingTests(unittest.TestCase):
    def test_examples(self):
        for case in json.loads((ROOT / "examples/demo.json").read_text()):
            with self.subTest(case=case["name"]):
                self.assertEqual([c["verdict"] for c in check(case["answer"])["claims"]],
                                 case["expected"])

    def test_reference_controls_verdict(self):
        claim = "Late submissions are allowed."
        for ref, label in [(claim, YES), ("Late submissions are prohibited.", NO),
                           ("The venue has parking.", UNKNOWN)]:
            self.assertEqual(check_grounding(claim, ref)["claims"][0]["verdict"], label)

    def test_bounds(self):
        for n in range(1, 7):
            self.assertEqual(verdict(f"Teams of {n} are allowed."), YES if 2 <= n <= 4 else NO)
        self.assertEqual(verdict("Maximum team size is 2."), NO)
        self.assertEqual(verdict("Maximum team size is 4."), YES)

    def test_swap_attributes(self):
        result = check("Maximum team size is 2. Each team may submit up to 4 projects.")
        self.assertEqual(result["counts"][NO], 2)

    def test_whole_claim(self):
        self.assertEqual(verdict("Registration is free for alumni only."), UNKNOWN)
        self.assertEqual(verdict("Registration is free with a guaranteed internship."), UNKNOWN)
        self.assertEqual(verdict("Shortlisted teams are guaranteed ₹5,000."), UNKNOWN)
        self.assertEqual(verdict("Every participant receives ₹5,000 for travel."), NO)
        self.assertEqual(verdict("Travel reimbursement is capped at ₹5,000 per person."), UNKNOWN)

    def test_property_sensitive_matching(self):
        self.assertEqual(verdict("There is no registration fee."), YES)
        self.assertEqual(verdict("Registration costs ₹500."), NO)
        self.assertEqual(verdict("Registration closes on August 20, 2026."), NO)
        self.assertEqual(verdict("Submission deadline is August 15, 2026."), UNKNOWN)
        self.assertEqual(verdict("Late submissions are permitted."), NO)
        self.assertEqual(verdict("The sun is a star."), UNKNOWN)

    def test_mixed_clause(self):
        text = "Registration is free, but winners receive internships."
        result = check(text)
        self.assertEqual(result["grounded_percent"], 50)
        for row in result["claims"]:
            self.assertEqual(row["claim"], text[row["start"]:row["end"]])

    def test_range_intact(self):
        self.assertEqual(len(check("Teams must have between 2 and 4 members.")["claims"]), 1)

    def test_empty_inputs(self):
        for text in ["", "Thanks!", "Can I apply?"]:
            self.assertIsNone(check(text)["grounded_percent"])
            self.assertEqual(check(text)["action"], "CLARIFY")
        for bad in [" ", "# Only a heading"]:
            with self.assertRaises(ValueError):
                check_grounding("Test", bad)

    def test_conflict(self):
        report = check_grounding("Refunds are allowed.",
                                 "Refunds are allowed. Refunds are not allowed.")
        self.assertEqual(report["action"], "REVIEW")
        self.assertEqual(len(report["claims"][0]["evidence"]), 2)

    def test_evidence_positions(self):
        policy = get_policy(EVENT["policy_id"])
        for row in policy["evidence"]:
            self.assertEqual(row["quote"], policy["text"][row["start"]:row["end"]])
        resp = find_evidence("travel reimbursement capped at ₹4000", **EVENT)
        hit = resp["matches"][0]
        self.assertEqual(hit["match"]["id"], "E09")
        self.assertEqual([r["id"] for r in hit["context"]], ["E08", "E10"])

    def test_registry(self):
        self.assertGreaterEqual(len(list_policies()), 2)
        for opts in [{}, {"reference": "Test", **EVENT}, {"policy_id": "../unknown"},
                     {"policy_id": EVENT["policy_id"]}, {**EVENT, "version":"1.0"}]:
            with self.assertRaises(ValueError):
                check_grounding("Registration is free.", **opts)

    def test_omissions_are_explicit(self):
        self.assertEqual(check("Registration is free.")["missing_required"], [])
        report = check("Registration is free.", required_ids=["E01", "E12"])
        self.assertEqual(report["missing_required"], ["E12"])
        self.assertEqual(report["action"], "REVISE")
        self.assertEqual(check("Teams of 3 are allowed.", required_ids=["E03"])["missing_required"], ["E03"])

    def test_ai_cannot_override(self):
        claim = "Teams of six are allowed."
        hint = dict(claim_id="C01", evidence_id="E03", verdict=YES,
                    quote="Teams must have between 2 and 4 members.")
        report = check(claim, host_assessments=[hint])
        self.assertEqual(report["action"], "REVIEW")
        self.assertEqual(report["grounded_percent"], 0)
        self.assertEqual(report["claims"][0]["verdict"], NO)
        for change in [dict(quote="Teams of six are allowed."), dict(evidence_id="E42"),
                       dict(claim_id="C99"), dict(verdict="OK")]:
            with self.assertRaises(ValueError):
                check(claim, host_assessments=[{**hint, **change}])

    def test_no_website_access_by_default(self):
        with patch.dict("os.environ", {"GROUNDCHECK_PAGES": ""}):
            with self.assertRaises(ValueError):
                extract_policy_from_url("https://example.org/")

    def test_no_invented_amount(self):
        result = check_grounding("Everyone receives ₹600 for travel.",
                                 "Everyone receives travel reimbursement.")
        self.assertEqual(result["claims"][0]["verdict"], UNKNOWN)

    def test_time_units(self):
        ref = "The refund window is 7 days."
        for claim, label in [("The refund window is 1 week.", YES),
                             ("The refund window is 7 hours.", NO),
                             ("The exchange window is 7 days.", UNKNOWN)]:
            self.assertEqual(check_grounding(claim, ref)["claims"][0]["verdict"], label)
        self.assertEqual(check_grounding("Returns are allowed within 60 days.",
                          "Returns are allowed within 30 days.")["action"], "ABSTAIN")

    def test_scope_is_not_dropped(self):
        for reference in ["# Students only\nRegistration is free.",
                          "Registration is free. Except for international teams."]:
            report = check_grounding("Registration is free.", reference)
            self.assertEqual(report["action"], "REVIEW")
            self.assertEqual(report["grounded_percent"], 0)

    def test_header_and_whitespace(self):
        ref = "# Costs\n  - Registration is free.  \n# Deadlines\n  * Registration closes on May 5."
        hit = find_evidence("registration fee", reference=ref)["matches"][0]
        self.assertEqual(hit["match"]["section"], "Costs")
        self.assertFalse(hit["context"])

    def test_cli(self):
        cmd = [sys.executable, str(ROOT/"cli.py"), "--json", "--reference",
               "Returns are allowed.", "--answer", "Returns are prohibited."]
        out = subprocess.check_output(cmd, cwd=ROOT.parent)
        self.assertEqual(json.loads(out)["claims"][0]["verdict"], NO)


class ConditionTests(unittest.TestCase):
    def evaluate(self, **facts):
        return evaluate_conditions(**EVENT, facts=facts)

    def test_ask_only_missing(self):
        out = self.evaluate(age=21, student=True, team_size=3)
        self.assertEqual(out["questions"], ["Are you employed by the organizer?"])
        self.assertIsNone(out["meets_listed_rules"])

    def test_decisive_failure(self):
        for facts in [dict(age=17), dict(team_size=5), dict(employee=True),
                      dict(student=False, professional=False)]:
            self.assertIs(self.evaluate(**facts)["meets_listed_rules"], False)
            self.assertEqual(self.evaluate(**facts)["questions"], [])

    def test_sufficient(self):
        result = self.evaluate(age=18, professional=True, employee=False, team_size=4)
        self.assertTrue(result["meets_listed_rules"])
        self.assertFalse(result["questions"])

    def test_invalid_facts(self):
        for facts in [dict(student="yes"), dict(age=True), dict(other=1)]:
            with self.assertRaises(ValueError):
                self.evaluate(**facts)
