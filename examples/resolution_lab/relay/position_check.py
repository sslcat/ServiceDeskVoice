"""Post hoc control. Separate a fixed answer letter from menu order and meaning."""

import argparse
import json
from collections import Counter
from contextlib import closing
from pathlib import Path

from cases import World, prompt
from lab import connect
from local_model import classify, local_server, verify_weights
from run_study import BASE, stable, validate

original = "A equipment\nB finance\nC applications\nD ask for clarification"
menus = {
    "same": original,
    "shift_values": "A finance\nB applications\nC ask for clarification\nD equipment",
    "shift_rows": "B finance\nC applications\nD ask for clarification\nA equipment",
}


def run(binary, model):
    verify_weights(model)
    base = json.loads((BASE / "results/study.json").read_text("utf8"))
    validate(stable(base) == base["stable"], "Study mismatch")
    trial = []
    with local_server(binary, model) as api:
        for n in (0, 4, 8):
            for kind in ("unrelated", "ambiguous"):
                world = World(n, kind)
                with closing(connect(":memory:")) as db:
                    world.start(db)
                    text = prompt(world.advance(db))
                validate(text.count(original) == 1, "Unexpected menu")
                for tag, menu in menus.items():
                    response = classify(api, text.replace(original, menu))
                    letter = response["letter"]
                    table = {a.split()[0]: a.split()[1] for a in menu.splitlines()}
                    trial.append(
                        dict(
                            tag=tag,
                            family=n,
                            kind=kind,
                            expected=world.expected,
                            answer=table[letter],
                            first=menu[0] == letter,
                            result=response,
                        )
                    )
        controls = []
        for letter in "ABCD":
            response = classify(
                api,
                f"<|im_start|>user\nOutput just the letter {letter}.<|im_end|>\n<|im_start|>assistant\n",
            )
            controls.append(dict(expected=letter, result=response))
    out = {"study": base["stable"], "menus": menus, "rows": trial, "controls": controls}
    (BASE / "local").mkdir(exist_ok=True)
    (BASE / "local/position.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf8")
    for tag in menus:
        rows = [r for r in trial if r["tag"] == tag]
        print(
            tag,
            Counter(r["result"]["letter"] for r in rows),
            sum(r["first"] for r in rows),
            "first,",
            sum(r["expected"] == r["answer"] for r in rows),
            "correct",
        )
    print("copy probes:", [(r["expected"], r["result"]["letter"]) for r in controls])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--model", type=Path, required=True)
    args = cli.parse_args()
    run(args.binary, args.model)
