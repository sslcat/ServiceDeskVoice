import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from mcp import Client, StdioServerParameters

from desk import connect, diagnose, fetch_ticket, initialise, propose, review, search
from fixtures import PROFILES


ROOT = Path(__file__).resolve().parent
FERN = PROFILES["fern"]
KEL = PROFILES["kel"]


class DeskTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "fixture.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        initialise(self.db)

    def test_context_is_tenant_scoped_even_when_ids_collide(self):
        self.assertEqual(fetch_ticket(self.db, FERN, "T-10")["device"], "L-72")
        self.assertEqual(fetch_ticket(self.db, KEL, "T-10")["device"], "L-10")
        self.assertEqual(search(self.db, KEL, "headset")[0]["id"], "K-11")
        self.assertEqual(search(self.db, FERN, "headset")[0]["id"], "K-01")

    def test_unknown_and_other_agents_ticket_are_indistinguishable(self):
        for ticket in ("T-12", "T-999"):
            with self.assertRaisesRegex(LookupError, "^Ticket unavailable to this operator$"):
                fetch_ticket(self.db, FERN, ticket)

    def test_punctuation_and_operators_do_not_expand_scope(self):
        self.assertEqual(search(self.db, FERN, '" * + ()'), [])
        self.assertEqual(search(self.db, FERN, "headset OR regional"), search(self.db, FERN, "headset"))

    def test_limits_and_blank_queries_are_rejected(self):
        for question, limit in [("", 1), ("x" * 251, 1), ("receipt", 0), ("receipt", 6)]:
            with self.assertRaises(ValueError):
                search(self.db, FERN, question, limit)

    def test_unsupported_and_conflicting_queries_abstain(self):
        result = propose(self.db, FERN, "T-13", "unknown", 1)
        self.assertEqual(result["state"], "needs_context")
        self.db.execute("UPDATE ticket SET issue='headset expense' WHERE id='T-13'")
        self.assertIsNone(diagnose(self.db, FERN, "T-13")["recommendation"])
        self.assertTrue(propose(self.db, FERN, "T-13", "unknown", 1)["replay"])
        self.assertEqual(review(self.db, FERN, "unknown", True), "needs_context")
        self.assertEqual(self.db.execute("SELECT count(*) FROM audit").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM request WHERE state='pending'").fetchone()[0], 0)

    def test_one_proposal_one_review_after_reopen(self):
        self.assertFalse(propose(self.db, FERN, "T-10", "h1", 1)["replay"])
        self.assertIsNone(fetch_ticket(self.db, FERN, "T-10")["queue"])
        with closing(connect(self.path)) as second:
            self.assertTrue(propose(second, FERN, "T-10", "h1", 1)["replay"])
            self.assertEqual(review(second, FERN, "h1", True), "routed")
            self.assertEqual(review(second, FERN, "h1", False), "routed")
        self.assertEqual(fetch_ticket(self.db, FERN, "T-10")["version"], 2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM audit").fetchone()[0], 2)

    def test_decline_is_terminal(self):
        propose(self.db, FERN, "T-11", "h2", 1)
        self.assertEqual(review(self.db, FERN, "h2", False), "declined")
        self.assertEqual(review(self.db, FERN, "h2", True), "declined")
        self.assertIsNone(fetch_ticket(self.db, FERN, "T-11")["queue"])

    def test_invalid_or_changed_input_rejected(self):
        with self.assertRaises(ValueError):
            propose(self.db, FERN, "T-10", "", 1)
        with self.assertRaises(ValueError):
            propose(self.db, FERN, "T-10", "old", 0)
        propose(self.db, FERN, "T-10", "abc", 1)
        with self.assertRaisesRegex(ValueError, "different request"):
            propose(self.db, FERN, "T-11", "abc", 1)

    def test_review_rechecks_version_and_assignment(self):
        for ticket in ("T-10", "T-11"):
            propose(self.db, FERN, ticket, ticket, 1)
        self.db.execute("UPDATE ticket SET version=2 WHERE id='T-10'")
        self.db.execute("UPDATE ticket SET agent='jules' WHERE id='T-11'")
        for ticket in ("T-10", "T-11"):
            self.assertEqual(review(self.db, FERN, ticket, True), "stale")
        self.assertEqual(self.db.execute("SELECT count(*) FROM ticket WHERE queue IS NOT NULL").fetchone()[0], 0)

    def test_duplicate_delivery_from_separate_connections(self):
        def submit(_):
            with closing(connect(self.path)) as db:
                return propose(db, FERN, "T-10", "race", 1)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(12)))
        self.assertEqual(sum(not result["replay"] for result in results), 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM audit").fetchone()[0], 1)

    def test_rollback_on_interrupted_audit(self):
        self.db.execute("CREATE TRIGGER stop_log BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'stop'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            propose(self.db, FERN, "T-10", "interrupt", 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM request").fetchone()[0], 0)

    def test_node_http_to_mcp_stdio_to_reviewer(self):
        data = subprocess.check_output(["node", str(ROOT / "handoff.mjs")], timeout=12)
        turn = json.loads(data)
        self.assertEqual(turn["intent"], "handoff")
        asyncio.run(self.exercise_mcp(turn["event"]))
        self.assertEqual(review(self.db, FERN, turn["event"], True), "routed")
        self.assertEqual(fetch_ticket(self.db, FERN, "T-10")["queue"], "equipment")

    async def exercise_mcp(self, event):
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "server.py"), "--database", str(self.path), "--profile", "fern"],
        )
        async with Client(params, read_timeout_seconds=10) as client:
            tools = await client.list_tools()
            self.assertEqual({t.name for t in tools.tools}, {"inspect_ticket", "find_guidance", "propose_routing"})
            self.assertTrue(all(t.output_schema for t in tools.tools))
            wrong = await client.call_tool("inspect_ticket", {"ticket_id": "T-12"})
            self.assertTrue(wrong.is_error)
            query = await client.call_tool("find_guidance", {"question": "headset"})
            self.assertEqual(query.structured_content["articles"][0]["id"], "K-01")
            observation = await client.call_tool("inspect_ticket", {"ticket_id": "T-10"})
            self.assertEqual(observation.structured_content["ticket"]["device"], "L-72")
            request = {"ticket_id": "T-10", "event": event, "version": 1}
            proposal = await client.call_tool("propose_routing", request)
            self.assertEqual(proposal.structured_content["state"], "pending")
            duplicate = await client.call_tool("propose_routing", request)
            self.assertTrue(duplicate.structured_content["replay"])


if __name__ == "__main__":
    unittest.main()
