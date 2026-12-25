"""Exercise the real stdio transport when the optional SDK is present."""
import json
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

from groundcheck import check_grounding

if find_spec("mcp"):
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(find_spec("mcp"), "Optional MCP SDK unavailable")
class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_luna_replay(self):
        data = json.loads((ROOT / "examples/luna.json").read_text(encoding="utf-8"))
        target = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")])
        async with Client(target, read_timeout_seconds=10) as client:
            async def call(tool, **params):
                response = await client.call_tool(tool, params)
                self.assertFalse(response.is_error, response.content)
                return response.structured_content

            tools = {t.name: t for t in (await client.list_tools()).tools}
            self.assertEqual(set(tools), {"get_policy", "check_grounding", "find_evidence",
                                          "evaluate_conditions", "list_policies"})
            for tool in tools.values():
                self.assertTrue(tool.annotations.read_only_hint)
                self.assertFalse(tool.annotations.open_world_hint)
            direct = dict(answer="Refunds are prohibited.", reference="Refunds are allowed.")
            self.assertEqual(await call("check_grounding", **direct), check_grounding(**direct))
            events = (await call("list_policies"))["result"]
            self.assertIn(data["policy_id"], [p["id"] for p in events])
            policy = await call("get_policy", policy_id=data["policy_id"])
            source = dict(policy_id=policy["id"], version=policy["version"])
            self.assertEqual(policy["version"], data["version"])
            result = await call("find_evidence", query="maximum team size members", **source)
            self.assertEqual(result["matches"][0]["match"]["id"], "E03")
            report = await call("check_grounding", **source, answer=data["case"],
                                host_assessments=data["suggestions"])
            self.assertEqual(report["action"], "REVISE")
            self.assertFalse(any(r["host"]["disagrees"] for r in report["claims"]))

            # Deliberately misread a real quotation. Never edit the recorded response.
            wrong = {**data["suggestions"][1], "verdict": "SUPPORTED"}
            challenged = await call("check_grounding", **source, answer=data["case"],
                                    host_assessments=[wrong])
            self.assertEqual(challenged["action"], "REVIEW")
            self.assertTrue(challenged["claims"][1]["host"]["disagrees"])
            self.assertEqual(challenged["claims"][1]["verdict"], "CONTRADICTED")
            self.assertEqual(challenged["counts"], report["counts"])
            self.assertEqual(challenged["grounded_percent"], report["grounded_percent"])

            for key, action, count, supported in [("draft", "ABSTAIN", 4, 3),
                                                   ("revised", "ANSWER", 5, 5)]:
                report = await call("check_grounding", **source, answer=data[key])
                self.assertEqual(report["action"], action)
                self.assertEqual(len(report["claims"]), count)
                self.assertEqual(report["counts"]["SUPPORTED"], supported)
            result = await call("evaluate_conditions", **source, facts=data["eligibility"]["facts"])
            self.assertEqual(result["questions"], ["Are you employed by the organizer?"])
            relay = data["relay"]
            result = await call("evaluate_conditions", **relay["arguments"])
            self.assertIsNone(result["meets_listed_rules"])
            self.assertEqual(result["questions"], [relay["reply"]])
            error = await client.call_tool("check_grounding",
                                           {**source, "answer": "Test", "version": "old"})
            self.assertTrue(error.is_error)
            self.assertIn("version changed", error.content[0].text)
