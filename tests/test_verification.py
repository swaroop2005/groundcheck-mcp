"""Boundary tests for the risks a support agent cares about."""
import unittest
from unittest.mock import patch

from evaluate import cases
from groundcheck import check_grounding, evaluate_conditions, get_policy
from groundcheck.rules import YES, NO, UNKNOWN

EVENT = dict(policy_id="buildnext-2026", version="1.2")


class VerificationTests(unittest.TestCase):
    def assert_verdict(self, reference, answer, expected):
        claims = check_grounding(answer, reference)["claims"]
        self.assertEqual([c["verdict"] for c in claims], [expected], answer)

    def test_labelled_examples(self):
        for name, source, case in cases():
            with self.subTest(dataset=name, claim=case["claim"]):
                report = check_grounding(case["claim"], **source)
                actual = [c["verdict"] for c in report["claims"]]
                expected = case["expected"].split("|")
                self.assertEqual(len(actual), len(expected))
                for row, label, eid in zip(report["claims"], expected, case["evidence"].split("|")):
                    # Allow abstentions on harder phrasing, but never a wrong assertion.
                    if name == "challenge" and row["verdict"] == UNKNOWN:
                        continue
                    self.assertEqual(row["verdict"], label)
                    if eid:
                        self.assertIn(eid, [r["id"] for r in row["evidence"]])

    def test_shared_subject_and_original_spans(self):
        text = "Registration is free and includes meals and includes snacks."
        report = check_grounding(text, "Registration is free.")
        first, second, third = report["claims"]
        self.assertEqual([first["verdict"], second["verdict"], third["verdict"]],
                         [YES, UNKNOWN, UNKNOWN])
        self.assertEqual(second["interpreted"], "Registration includes meals")
        self.assertEqual(third["interpreted"], "Registration includes snacks.")
        for row in report["claims"]:
            self.assertEqual(text[row["start"]:row["end"]], row["claim"])

    def test_compound_reference_coverage(self):
        ref = "Delivery is free and takes 3 business days."
        report = check_grounding("Delivery is free.", ref, required_ids=["E01"])
        self.assertEqual(report["missing_required"], ["E01"])
        self.assertEqual(report["claims"][0]["evidence"][0]["quote"], ref)
        report = check_grounding(ref, ref, required_ids=["E01"])
        self.assertEqual(report["completeness_percent"], 100)
        self.assertEqual(report["counts"][YES], 2)

    def test_modals_and_ranges(self):
        self.assert_verdict("You may cancel and get a refund.", "You get a refund.", UNKNOWN)
        report = check_grounding("Registration is free and teams must have between 2 and 4 members.",
                                 **EVENT)
        self.assertEqual(report["counts"][YES], 2)
        self.assert_verdict("Teams may have up to 6 members.", "Teams of one are allowed.", UNKNOWN)
        self.assert_verdict("Teams must have between 5 and 2 members.", "Teams of six are allowed.", UNKNOWN)

    def test_context_not_lost(self):
        for ref in ["The offer is for students only. Shipping is free.",
                    "Shipping is free. It is only available for members.",
                    "Shipping is free. Members only.",
                    "Shipping is free. Excludes gift cards.",
                    "Shipping is free. Not valid for international orders.",
                    "# Subscribers only\n## Shipping fees\nShipping is free.",
                    "Premium tier:\nShipping is free."]:
            report = check_grounding("Shipping is free.", ref)
            self.assertEqual(report["action"], "REVIEW", ref)
            self.assertEqual(report["claims"][0]["method"], "scope", ref)

    def test_datetime(self):
        ref = "Registration closes on August 15, 2026."
        for date in ["Aug. 15, 2026", "15 August 2026", "2026-08-15", "Aug 15"]:
            self.assert_verdict(ref, f"Registration closes on {date}.", YES)
        for date, result in [("2027-08-15", NO), ("2026-02-30", UNKNOWN), ("May 12", NO)]:
            self.assert_verdict(ref, f"Registration closes on {date}.", result)
        self.assert_verdict("Registration closes on August 15.", ref, UNKNOWN)
        for time, label in [("00:00", YES), ("12 PM", NO), ("12", UNKNOWN), ("12:75", UNKNOWN)]:
            self.assert_verdict("Support opens at 12 AM.", f"Support opens at {time}.", label)

    def test_money_and_polarity(self):
        for ref, claim, label in [
            ("Shipping is free.", "Shipping is not free.", NO),
            ("Shipping costs $3.50.", "Shipping is not free.", YES),
            ("Shipping is not free.", "Shipping costs $5.", UNKNOWN),
            ("Shipping costs $5.", "Shipping costs €5.", UNKNOWN),
            ("Shipping costs ₹5,000.", "Shipping costs ₹5000.", YES),
            ("No returns are permitted.", "Returns are allowed.", NO),
            ("Subscribers may not cancel.", "Subscribers can cancel.", NO),
            ("Subscribers can not cancel.", "Subscribers cannot cancel.", YES),
            ("Returns are allowed.", "Returns are allowed for 90 days.", UNKNOWN),
            ("Returns are allowed.", "Returns are allowed if unopened.", UNKNOWN),
        ]:
            self.assert_verdict(ref, claim, label)

    def test_host_cannot_substitute_an_unrelated_quote(self):
        hint = dict(claim_id="C01", evidence_id="E03", verdict=YES,
                    quote="Teams must have between 2 and 4 members.")
        report = check_grounding("Registration is free.", **EVENT, host_assessments=[hint])
        self.assertEqual(report["action"], "REVIEW")
        self.assertEqual(report["grounded_percent"], 100)
        self.assertTrue(report["claims"][0]["host"]["different_evidence"])

    def test_follow_up_only_for_remaining_alternative(self):
        facts = dict(age=18, employee=False, team_size=3)
        original = evaluate_conditions(**EVENT, facts=facts)
        self.assertEqual(len(original["questions"]), 1)
        self.assertEqual(original["relevant_fields"], ["student", "professional"])
        result = evaluate_conditions(**EVENT, facts={**facts, "student": False})
        self.assertEqual(result["questions"], ["Are you a working professional?"])
        self.assertEqual(result["relevant_fields"], ["professional"])
        self.assertEqual(evaluate_conditions(**EVENT, facts={"age": 17})["relevant_fields"], ["age"])

    def test_invalid_condition_fails_closed(self):
        policy = get_policy(EVENT["policy_id"])
        for node in [{"all": []}, {"any": []}, {"field": "age", "min": 0, "evidence": "E99",
                                              "ask": "How old are you?"}]:
            with patch("groundcheck.conditions.resolve", return_value={**policy, "conditions": node}):
                with self.assertRaises(ValueError):
                    evaluate_conditions(**EVENT, facts={})

    def test_invalid_structured_inputs(self):
        for opts in [dict(host_assessments={}), dict(required_ids="E01"), dict(required_ids=[{}])]:
            with self.assertRaises(ValueError):
                check_grounding("Test", **EVENT, **opts)
        for facts in [[], None, "text"]:
            with self.assertRaises(ValueError):
                evaluate_conditions(**EVENT, facts=facts)
