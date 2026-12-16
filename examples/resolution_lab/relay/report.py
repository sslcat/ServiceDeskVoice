"""Re-run the policy from every recorded prediction. Render only validated results."""

import json
import math
import statistics
from collections import Counter
from contextlib import closing
from pathlib import Path

from cases import CHANGES, World, prompt
from lab import connect
from local_model import WEIGHT_SHA, sha
from position_check import menus, original
from run_study import BASE, aggregate, simulate, stable, validate


def readfile(p: Path):
    return json.loads(p.read_text(encoding="utf8"))


def check_study(data):
    validate(
        data["model"] == WEIGHT_SHA and stable(data) == data["stable"], "Digest or model changed"
    )
    validate(data["protocol"] == readfile(BASE / "design.json"), "Different study design")
    for f, h in data["protocol"].items():
        validate(sha((BASE / f).read_text(encoding="utf8")) == h, "Protocol file drift")
    validate(len(data["initial"]) == 12 and len(data["rows"]) == 48, "Expected 48 branches")
    calls = []
    for i, first in enumerate(data["initial"]):
        calls += [first] + [r["final_call"] for r in data["rows"][i * 4 : i * 4 + 4]]
    times = sorted(r["roundtripMs"] for r in calls)
    validate(
        len(times) == data["calls"] == 60 and all(math.isfinite(t) and t > 0 for t in times),
        "Timing count",
    )
    validate(
        statistics.median(times) == data["median_ms"] and times[56] == data["p95_ms"],
        "Timing mismatch",
    )
    seq = iter(calls)

    def replay(text):
        reply = next(seq)
        validate(sha(text) == reply["promptHash"], "Prompt or response order changed")
        return reply

    inputs, rows = simulate(replay)
    validate(inputs == data["initial"] and rows == data["rows"], "State replay mismatch")
    validate(aggregate(rows) == data["summary"], "Summary mismatch")
    validate(
        {g: aggregate([r for r in rows if r["change"] == g]) for g in CHANGES} == data["groups"],
        "Group mismatch",
    )
    return rows


def check_position(data, control):
    validate(
        control["study"] == data["stable"] and control["menus"] == menus,
        "Controls from another run",
    )
    cases = control["rows"]
    expected = [(n, k, t) for n in (0, 4, 8) for k in ("unrelated", "ambiguous") for t in menus]
    validate([(r["family"], r["kind"], r["tag"]) for r in cases] == expected, "Wrong case set")
    for row in cases:
        w = World(row["family"], row["kind"])
        with closing(connect(":memory:")) as db:
            w.start(db)
            menu = menus[row["tag"]]
            sample = prompt(w.advance(db)).replace(original, menu)
        letter = row["result"]["letter"]
        table = {a.split()[0]: a.split()[1] for a in menu.splitlines()}
        validate(
            sha(sample) == row["result"]["promptHash"]
            and row["expected"] == w.expected
            and row["answer"] == table[letter]
            and row["first"] == (letter == menu[0]),
            "Control row mismatch",
        )
    validate([r["expected"] for r in control["controls"]] == list("ABCD"), "Missing copy probe")
    for row in control["controls"]:
        sample = f"<|im_start|>user\nOutput just the letter {row['expected']}.<|im_end|>\n<|im_start|>assistant\n"
        validate(sha(sample) == row["result"]["promptHash"], "Invalid copy probe")
    return dict(
        letterA=sum(r["result"]["letter"] == "A" for r in cases),
        last=sum(r["result"]["letter"] == "A" and r["tag"] == "shift_rows" for r in cases),
        copied=sum(r["expected"] == r["result"]["letter"] for r in control["controls"]),
    )


def main():
    data = readfile(BASE / "results/study.json")
    rows = check_study(data)
    diagnostic = check_position(data, readfile(BASE / "results/position.json"))
    items = []
    for row in rows:
        world = World(row["family"], row["change"])
        with closing(connect(":memory:")) as db:
            old = world.start(db)
            new = world.advance(db)
        items.append({**row, "old": old, "new": new})
    rendered = json.dumps(
        dict(summary=data["summary"], items=items, control=diagnostic, model=data["model"]),
        ensure_ascii=True,
    ).replace("<", "\\u003c")
    page = (BASE / "report.html").read_text(encoding="utf8")
    path = BASE / "local/report.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text(page.replace("__DATA__", rendered), encoding="utf8")
    print("Verified", len(rows), "SQLite replays,", Counter(r["final"] for r in rows), diagnostic)
    print("Open local/report.html")


if __name__ == "__main__":
    main()
