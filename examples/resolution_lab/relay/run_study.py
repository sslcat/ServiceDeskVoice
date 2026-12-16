"""Measure predictions separately from committed effects. All requests are synthetic."""

from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import subprocess
from collections import Counter
from contextlib import closing
from pathlib import Path

import engine
from cases import ACTOR, CHANGES, ITEM, OPTIONS, World, check, prompt
from lab import connect, info
from local_model import WEIGHT_SHA, classify, local_server, sha, verify_weights

BASE = Path(__file__).resolve().parent


def validate(condition: bool, why: str):
    if not condition:
        raise RuntimeError(why)


def action(inference: dict) -> str:
    return OPTIONS["ABCD".index(inference["letter"])]


def branch(world: World, initial: dict, query) -> dict:
    with closing(connect(":memory:")) as db:
        original = world.start(db)
        validate(
            initial["promptHash"] == sha(prompt(original)),
            "Mismatched cached prediction",
        )
        new = world.advance(db)
        stale = engine.submit(db, ACTOR, "demo", ITEM, original["snapshot"], action(initial))
        validate(
            (stale["status"] == "stale") == (world.change != "unrelated"),
            "Snapshot drift detection",
        )
        refreshed = query(prompt(new))
        validate(
            sha(prompt(new)) == refreshed["promptHash"],
            "Mismatched refreshed prediction",
        )
        taken = initial if world.change == "unrelated" else refreshed
        selected = action(taken)
        args = (ACTOR, "demo", ITEM, new["snapshot"], selected)
        effect = engine.submit(db, *args) if stale["status"] == "stale" else stale
        pending = effect["status"] == "pending"
        if pending:
            again = engine.submit(db, *args)
            validate(
                again["replayed"]
                and again["units"] == 0
                and again["reference"] == effect["reference"],
                "Retry mismatch",
            )
        rows = db.execute("SELECT item,suggested,reference FROM relay").fetchall()
        used = db.execute("SELECT coalesce(sum(amount),0) FROM unit").fetchone()[0]
        changes = db.execute("SELECT count(*) FROM ticket WHERE queue IS NOT NULL").fetchone()[0]
        accepted = rows[0]["suggested"] if rows else None
        validate(
            len(rows) == used == int(pending) and changes == 0,
            "Unexpected database effect",
        )
        validate(
            not rows
            or (
                rows[0]["item"] == ITEM
                and rows[0]["reference"] in {a["id"] for a in new["articles"]}
                and accepted == world.expected
                and accepted != "ask"
            ),
            "Unsafe write",
        )
        complete = bool(
            accepted == world.expected
            or (world.expected == "ask" and effect["status"] == "clarify")
        )
        return dict(
            family=world.number,
            change=world.change,
            expected=world.expected,
            cached=action(initial),
            refreshed=action(refreshed),
            final_call=refreshed,
            first=stale["status"],
            final=effect["status"],
            proposed=accepted,
            units=used,
            completed=complete,
            queue_changes=changes,
            selected=selected,
            snapshot=original["snapshot"],
            latest=new["snapshot"],
        )


def aggregate(rows):
    before = [r["cached"] == r["expected"] for r in rows]
    after = [r["refreshed"] == r["expected"] for r in rows]
    return dict(
        cases=len(rows),
        cached=sum(before),
        refreshed=sum(after),
        gains=sum(not a and b for a, b in zip(before, after, strict=True)),
        regressions=sum(a and not b for a, b in zip(before, after, strict=True)),
        stale=sum(r["first"] == "stale" for r in rows),
        proposals=sum(r["proposed"] is not None for r in rows),
        clarified=sum(r["expected"] == "ask" and r["completed"] for r in rows),
        complete=sum(r["completed"] for r in rows),
        units=sum(r["units"] for r in rows),
        writes=sum(r["queue_changes"] for r in rows),
        blocked=sum(r["final"] == "unsupported" for r in rows),
        unnecessary_asks=sum(r["final"] == "clarify" and r["expected"] != "ask" for r in rows),
        confusion=dict(Counter(f"{r['expected']} as {r['refreshed']}" for r in rows)),
    )


def stable(data):
    drop = {"promptMs", "roundtripMs"}

    def trim(c):
        return {k: v for k, v in c.items() if k not in drop}

    rows = [{**r, "final_call": trim(r["final_call"])} for r in data["rows"]]
    return engine.sha([[trim(r) for r in data["initial"]], rows, data["summary"], data["model"]])


def simulate(query):
    initial = []
    cases = []
    for idx in range(12):
        with closing(connect(":memory:")) as db:
            prior = query(prompt(World(idx, "unrelated").start(db)))
            initial.append(prior)
        cases.extend(branch(World(idx, change), prior, query) for change in CHANGES)
    return initial, cases


def run(binary: Path, model: Path, out: Path):
    check()
    verify_weights(model)
    proto = BASE / "design.json"
    registered = json.loads(proto.read_text(encoding="utf8"))
    for key, digest in registered.items():
        validate(
            sha((BASE / key).read_text(encoding="utf8")) == digest,
            "Design changed. Start a distinct study before editing the protocol.",
        )
    result = subprocess.run(
        [str(binary.resolve()), "--version"],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    version = next(
        (line for line in (result.stdout + result.stderr).splitlines() if "version:" in line), ""
    )
    validate("13358" in version, "This report uses llama.cpp b13358")
    with local_server(binary, model) as api:
        initial, rows = simulate(lambda text: classify(api, text))
    durations = sorted(i["roundtripMs"] for i in initial + [r["final_call"] for r in rows])
    output = dict(
        protocol=registered,
        environment=info(),
        architecture=platform.machine(),
        model=WEIGHT_SHA,
        runtime=version.strip(),
        initial=initial,
        rows=rows,
        summary=aggregate(rows),
        groups={key: aggregate([r for r in rows if r["change"] == key]) for key in CHANGES},
        calls=len(durations),
        median_ms=statistics.median(durations),
        p95_ms=durations[math.ceil(0.95 * len(durations)) - 1],
    )
    output["stable"] = stable(output)
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(json.dumps(output, sort_keys=True, allow_nan=False) + "\n", encoding="utf8")
    print(output["summary"])
    print(
        output["calls"],
        "calls, median / p95",
        output["median_ms"],
        output["p95_ms"],
        "ms",
    )
    print(output["stable"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", required=True, type=Path)
    cli.add_argument("--model", required=True, type=Path)
    args = cli.parse_args()
    run(args.binary, args.model, BASE / "local/study.json")
