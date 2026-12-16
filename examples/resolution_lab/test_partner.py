import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from partner import ROOT, TOOLS, exercise, plan_from, rehearse, validate_tools


class PartnerChecks(unittest.TestCase):
    def setUp(self):
        self.raw = (ROOT / "partner.json").read_text(encoding="utf8")
        self.rows = json.loads(self.raw)

    def test_mapping(self):
        self.assertEqual(["fern", "kel"], [r["profile"] for r in plan_from(self.raw)])

    def test_reject_repeated_identity(self):
        with self.assertRaises(ValueError):
            plan_from(json.dumps([self.rows[0]] * 2))

    def test_reject_unknown_or_unbounded_values(self):
        for field, value in (("profile", "fake"), ("queue", "q"*31), ("device", None),
                             ("article", "bad path"), ("decision", "perhaps"), ("command", "echo")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                plan_from(json.dumps([dict(self.rows[0], **{field: value}), self.rows[1]]))

    def test_reject_wrong_shape(self):
        for raw in ("false", "{}", "[]", "[1,2]", "[{},{}]"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                plan_from(raw)

    def test_reject_new_tool_or_identity_argument(self):
        tools = [SimpleNamespace(name=n, input_schema={"properties": dict.fromkeys(keys)})
                 for n, keys in TOOLS.items()]
        validate_tools(tools)
        with self.assertRaises(RuntimeError):
            validate_tools(tools + [SimpleNamespace(name="approve", input_schema={"properties": {}})])
        tools[0].input_schema["properties"]["operator"] = {}
        with self.assertRaises(RuntimeError):
            validate_tools(tools)

    def test_nonempty_path_is_never_used(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "sample"
            path.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                asyncio.run(rehearse(path, self.raw))
            self.assertEqual(path.read_bytes(), b"existing")

    def test_live_rehearsal_collision_replay_and_decline(self):
        result = asyncio.run(exercise(self.raw))
        self.assertEqual((result["status"], result["proposals"], result["audits"]), ("passed", 2, 4))
        self.assertTrue(all(c["replayed"] and c["unassigned_read_denied"] for c in result["checks"]))
        self.assertEqual([c["persisted_queue"] for c in result["checks"]], ["equipment", None])

    def test_live_mapping_drift_stops_both_tenants(self):
        raw = (ROOT / "partner_mismatch.json").read_text(encoding="utf8")
        result = asyncio.run(exercise(raw))
        self.assertEqual((result["status"], result["proposals"], result["audits"]), ("blocked", 0, 0))
        self.assertEqual([[], ["queue"]], [c["mismatches"] for c in result["checks"]])

    def test_render_keeps_external_text_inert(self):
        from partner_report import render
        sample = json.loads((ROOT / "reports/partner_pass.json").read_text(encoding="utf8"))
        sample["checks"][0]["observed"]["queue"] = "<b>sandbox</b>"
        page = render([sample])
        self.assertIn("&lt;b&gt;sandbox&lt;/b&gt;", page)
        self.assertNotIn("<b>sandbox</b>", page)
