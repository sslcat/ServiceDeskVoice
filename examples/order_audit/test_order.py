import copy
import json
from pathlib import Path
import unittest
import numpy as np

from cases import CASES
from menu import MENUS, context, propose, tokens
from score import distance, score, totals
from speech import perturb, rms
from verify import validate


class ParserTests(unittest.TestCase):
    def test_manual_oracle(self):
        for c in CASES:
            with self.subTest(text=c.text,site=c.site):
                self.assertEqual(c.expected, propose(c.text,c.site,c.revision).line)

    def test_store_boundary(self):
        d = [propose("1 small apple tea",s,v) for s,v in (("grove","g3"),("harbor","h7"))]
        self.assertNotEqual(d[0].line, d[1].line)
        self.assertEqual(d[0].line, "G12/1/small/standard")

    def test_stale(self):
        for s, v in (("grove","g4"),("else","h7")):
            self.assertEqual(propose("one small apple tea",s,v).reason, "refresh menu")

    def test_dont_default_unknown(self):
        for t in ("", "coffee", "one apple tea","small apple tea","four large apple tea",
                  "one small apple tea with", "one small apple tea with no", "one small apple tea extra"):
            self.assertIsNone(propose(t,"harbor","h7").line,t)

    def test_complete_change_only(self):
        for tail in ("actually", "actually two", "instead two small apple tea",
                     "actually two large peach tea actually one small apple tea"):
            self.assertIsNone(propose("one small apple tea "+tail,"harbor","h7").line)

    def test_reject_cancel_and_multi(self):
        for tail in ("cancel", "and two small apple tea","stop","never mind"):
            self.assertIsNone(propose("two medium apple tea "+tail,"grove","g3").line)

    def test_distinct_priors(self):
        a, b = map(context, MENUS.values())
        self.assertIn("cold brew",a)
        self.assertNotIn("cold brew",b)
        self.assertNotIn("hot cocoa",a)
        self.assertIn("hot cocoa",b)


class MetricTests(unittest.TestCase):
    def test_edit_cost(self):
        self.assertEqual(distance([],["a"]),1)
        self.assertEqual(distance(["b"],[]),1)
        self.assertEqual(distance("a b c".split(),"x c y".split()),3)
        self.assertEqual(distance(tokens("ONE small."),tokens("1 small!")),0)

    def test_missed(self):
        self.assertEqual(score(CASES[0],"apple tea")["outcome"], "missed")

    def test_harmful_substitution(self):
        self.assertEqual(score(CASES[0],"Two small apple tea")["outcome"], "wrong")

    def test_missed_cancel(self):
        self.assertEqual(score(CASES[20],"One small apple tea.")["outcome"], "wrong")

    def test_micro_average(self):
        a = dict(outcome="missed", expected="x", words=2, edits=3)
        b = dict(outcome="wrong", expected=None, words=8, edits=1)
        self.assertEqual(totals([a,b])["wer"], 0.4)
        self.assertEqual(totals([a,b])["unsafe_holds"],1)
        with self.assertRaises(ValueError):
            totals([])

    def test_snr(self):
        x = np.linspace(-.9,.9,24000)
        for snr in (12,3):
            clip,gain = perturb(x,snr,21)
            self.assertAlmostEqual(20*np.log10(rms(x)/rms(clip/gain - x)),snr,places=4)
            self.assertLessEqual(max(abs(clip)),.981)
            np.testing.assert_array_equal(clip,perturb(x,snr,21)[0])

    def test_invalid_audio(self):
        for x in (np.zeros(200),np.empty(0),np.array([1.,np.nan]),np.zeros((4,5))):
            with self.assertRaises(ValueError):
                perturb(x,3,1)


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parent / "results/run.json"
        if not path.exists():
            path = Path(__file__).resolve().parent / "local/run.json"
        cls.fixture = json.loads(path.read_text(encoding="utf-8"))

    def test_record(self):
        self.assertEqual(sum(validate(self.fixture).values()),144)

    def test_dropped_pair(self):
        with self.assertRaisesRegex(ValueError,"incomplete"):
            validate(dict(self.fixture, rows=self.fixture["rows"][1:]))

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate"):
            validate(dict(self.fixture, rows=self.fixture["rows"]*2))

    def test_tamper(self):
        for k,v in (("pcm","f"*64),("edits",-1),("proposed","fake"),("voice","wrong")):
            corrupted = copy.deepcopy(self.fixture)
            corrupted["rows"][0][k] = v
            with self.assertRaises(ValueError):
                validate(corrupted)


if __name__ == "__main__":
    unittest.main()
