"""Rebuild every label from the reference fixture. Never use a saved outcome on trust."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import sys

from bench import MODES, REVISION
from cases import CASES
from menu import MENUS, context, propose
from score import score, totals
from speech import NOISE, VOICES, RATE


def check(test, message):
    if not test:
        raise ValueError(message)


def validate(doc):
    meta = doc["metadata"]
    check(meta["revision"] == REVISION and meta["threads"] == 3, "model settings")
    check(meta["sample_rate"] == RATE and meta["compute_type"].startswith("int8"), "audio settings")
    check(meta["prompts"] == {k: context(v) for k,v in MENUS.items()}, "catalog")
    index = {}
    for row in doc["rows"]:
        key = row["pair"], row["mode"]
        check(key not in index, f"duplicate {key}")
        index[key] = row
    check(len(index) == len(CASES) * len(VOICES) * len(NOISE) * len(MODES), "incomplete run")
    change = Counter()
    for i, case in enumerate(CASES, 1):
        check(propose(case.text,case.site,case.revision).line == case.expected, f"gold {i}")
        for j, (voice, pace) in enumerate(VOICES):
            for m, snr in enumerate(NOISE):
                pair = f"{i:02}-{j}-{m}"
                recs = []
                for mode in MODES:
                    r = index.get((pair, mode))
                    check(r is not None, f"missing {pair}/{mode}")
                    check((i, case.site, case.revision, case.expected, case.text, case.group) ==
                          (r["case"], r["site"], r["version"], r["expected"], r["reference"], r["group"]), "fixture")
                    check((voice, pace, snr, i*100+j) == (r["voice"], r["pace"], r["snr"], r["seed"]), "noise")
                    check(re.fullmatch("[a-f0-9]{64}", r["pcm"]) and r["samples"] > 0 and
                          0 < r["gain"] <= 1 and 0 < r["ms"] < math.inf, "invalid measurements")
                    check(all(r[k] == v for k, v in score(case,r["heard"]).items()), f"score {pair}/{mode}")
                    recs.append(r)
                a, b = recs
                check(a["pcm"] == b["pcm"] and a["samples"] == b["samples"], "unpaired audio")
                change[(a["outcome"],b["outcome"])] += 1
    return change


def main():
    run = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    table = validate(run)
    print("Change counts (plain -> catalog)",dict(table))
    for mode in MODES:
        block = [r for r in run["rows"] if r["mode"] == mode]
        for snr in ("all",) + NOISE:
            rows = [r for r in block if snr == "all" or r["snr"] == snr]
            print(mode, snr, totals(rows))
        ms = sorted(r["ms"] for r in block)
        print("p50, nearest-rank p95 (ms)", statistics.median(ms), ms[math.ceil(.95*len(ms))-1])
    if len(sys.argv) > 2:
        second = json.loads(Path(sys.argv[2]).read_text("utf-8"))
        validate(second)
        def signature(doc):
            stripped = [{k:v for k,v in r.items() if k != "ms"} for r in doc["rows"]]
            return hashlib.sha256(json.dumps(stripped, sort_keys=True).encode()).hexdigest()
        a,b = signature(run),signature(second)
        print("Non-timing row digests",a,b)
        check(a == b, "different results beyond timing")


if __name__ == "__main__":
    main()
