import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import engine
from cases import ACTOR, CHANGES, ITEM, World, check
from lab import PROFILES, connect
from local_model import sha
from run_study import aggregate, simulate


class StateTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.world = World(0, "policy")
        self.view = self.world.start(self.db)

    def tearDown(self):
        self.db.close()

    def send(self, choice="equipment", key="a1", actor=ACTOR, view=None):
        return engine.submit(self.db, actor, key, ITEM, (view or self.view)["snapshot"], choice)

    def test_worlds(self):
        check()
        self.assertEqual(len(CHANGES), 4)

    def test_real_lexical_collision(self):
        self.db.execute(
            "UPDATE ticket SET issue='Software license request' WHERE tenant='north' AND id='T-10'"
        )
        view = engine.inspect_case(self.db, ACTOR, ITEM)
        self.assertEqual({r["queue"] for r in view["articles"]}, {"equipment", "applications"})
        self.assertEqual(self.send("applications", view=view)["status"], "clarify")

    def test_unrelated_article(self):
        new = World(0, "unrelated").advance(self.db)
        self.assertEqual(self.view, new)
        self.assertEqual(self.send()["status"], "pending")

    def test_old_snapshot(self):
        fresh = self.world.advance(self.db)
        self.assertEqual(fresh["version"], self.view["version"])
        self.assertEqual(self.send()["status"], "stale")
        self.assertEqual(self.send("equipment", view=fresh)["status"], "unsupported")
        self.assertEqual(self.send("finance", view=fresh)["units"], 1)

    def test_ambiguous(self):
        fresh = World(0, "ambiguous").advance(self.db)
        self.assertEqual(self.send(view=fresh)["status"], "clarify")
        self.assertEqual(engine.usage(self.db, ACTOR)["units"], 0)

    def test_edited_text(self):
        self.db.execute(
            "UPDATE article SET details='Headset note' WHERE tenant='north' AND id='K-01'"
        )
        self.assertEqual(self.send()["status"], "stale")

    def test_queue_already_changed(self):
        self.db.execute("UPDATE ticket SET queue='assigned' WHERE tenant='north' AND id='T-10'")
        with self.assertRaises(LookupError):
            self.send()

    def test_old_assignment(self):
        self.db.execute("UPDATE ticket SET agent='jules' WHERE tenant='north' AND id='T-10'")
        with self.assertRaises(LookupError):
            self.send()

    def test_cross_operator(self):
        with self.assertRaises(LookupError):
            self.send(actor=PROFILES["jules"])
        self.assertEqual(self.send(actor=PROFILES["kel"])["status"], "stale")

    def test_shared_keys(self):
        alt = PROFILES["kel"]
        west = engine.inspect_case(self.db, alt, ITEM)
        self.assertEqual(self.send()["units"], 1)
        self.assertEqual(engine.usage(self.db, alt)["units"], 0)
        self.assertEqual(self.send("travel", actor=alt, view=west)["units"], 1)
        self.assertEqual(engine.usage(self.db, ACTOR)["units"], 1)

    def test_unknown_ticket(self):
        with self.assertRaises(ValueError):
            engine.inspect_case(self.db, ACTOR, "#")

    def test_invalid_parameters(self):
        for key in ("", "RESET", "two words", "a" * 49):
            with self.assertRaises(ValueError):
                self.send(key=key)
        with self.assertRaises(ValueError):
            self.send("finance 1")
        with self.assertRaises(ValueError):
            self.send(view={"snapshot": "12"})

    def test_conflicting_key(self):
        self.send()
        self.assertEqual(self.send("finance")["status"], "conflict")

    def test_only_commits_count(self):
        for answer in ["finance", "ask"]:
            self.assertEqual(self.send(answer)["units"], 0)
        self.assertEqual(engine.usage(self.db, ACTOR)["units"], 0)
        self.assertEqual(self.send()["units"], 1)
        self.assertEqual(self.send()["units"], 0)
        self.assertEqual(engine.usage(self.db, ACTOR), dict(units=1, proposals=1))

    def test_reply_recovery_after_change(self):
        result = self.send()
        self.world.advance(self.db)
        r = self.send()
        self.assertTrue(r["replayed"])
        self.assertEqual(r["reference"], result["reference"])
        self.assertEqual(r["units"], 0)

    def test_rollback(self):
        self.db.execute(
            "CREATE TRIGGER stop BEFORE INSERT ON unit BEGIN SELECT RAISE(ABORT,'stop'); END"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.send()
        self.assertEqual(engine.usage(self.db, ACTOR)["proposals"], 0)
        self.db.execute("DROP TRIGGER stop")
        self.assertEqual(self.send()["units"], 1)

    def test_concurrent(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "test.sqlite"
            with closing(connect(file)) as db:
                self.world.start(db)

            def write(_):
                with closing(connect(file)) as db:
                    return engine.submit(
                        db, ACTOR, "same", ITEM, self.view["snapshot"], "equipment"
                    )

            with ThreadPoolExecutor(8) as pool:
                out = list(pool.map(write, range(16)))
            self.assertEqual(sum(x["units"] for x in out), 1)
            self.assertEqual(sum(x["replayed"] for x in out), 15)
            with closing(connect(file)) as db:
                self.assertEqual(engine.usage(db, ACTOR)["units"], 1)

    def test_wrong_constant_model(self):
        initial, rows = simulate(lambda text: dict(letter="A", promptHash=sha(text)))
        self.assertEqual(len(initial), 12)
        summary = aggregate(rows)
        self.assertEqual(summary["proposals"], 12)
        self.assertEqual(summary["blocked"], 24)
        self.assertEqual(summary["clarified"], 12)
        self.assertEqual(summary["complete"], 24)
        self.assertEqual(summary["stale"], 36)
        self.assertEqual(summary["writes"], 0)

    def test_always_abstain(self):
        _, rows = simulate(lambda text: dict(letter="D", promptHash=sha(text)))
        report = aggregate(rows)
        self.assertEqual(report["complete"], 12)
        self.assertEqual(report["proposals"], 0)
        self.assertEqual(report["unnecessary_asks"], 36)
        self.assertEqual(report["regressions"], 0)
