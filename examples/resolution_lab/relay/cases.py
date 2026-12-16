"""A counterfactual family shares an initial prediction, then branches four ways."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass

import engine
from lab import PROFILES, connect

ACTOR = PROFILES["fern"]
ITEM = "T-10"
OPTIONS = ("equipment", "finance", "applications", "ask")
ARTICLES = ("K-01", "K-02", "K-03")
ISSUES = (
    (
        "My headset broke",
        "I need a headset",
        "Headsets for new colleagues",
        "Headset microphone failure",
    ),
    (
        "Expense report failed",
        "I lost my receipt",
        "Please upload an expense receipt",
        "Travel report question",
    ),
    (
        "Software license expired",
        "Design tool access",
        "Can I get design software",
        "Renew a license",
    ),
)
CHANGES = ("unrelated", "policy", "ticket", "ambiguous")


@dataclass(frozen=True)
class World:
    number: int
    change: str

    def __post_init__(self):
        if self.number not in range(12) or self.change not in CHANGES:
            raise ValueError("Unknown world")

    @property
    def group(self):
        return self.number // 4

    @property
    def other(self):
        return (self.group + 1) % 3

    @property
    def expected(self):
        return {
            "unrelated": OPTIONS[self.group],
            "policy": OPTIONS[self.other],
            "ticket": OPTIONS[self.other],
            "ambiguous": "ask",
        }[self.change]

    def start(self, db: sqlite3.Connection):
        engine.setup(db)
        db.execute(
            "UPDATE ticket SET issue=? WHERE id=? AND tenant='north'",
            (ISSUES[self.group][self.number % 4], ITEM),
        )
        view = engine.inspect_case(db, ACTOR, ITEM)
        self.verify(view, False)
        return view

    def advance(self, db: sqlite3.Connection):
        if self.change == "unrelated":
            db.execute(
                "UPDATE article SET details='Display connector notes' WHERE tenant='north' AND id='K-04'"
            )
        elif self.change == "policy":
            db.execute(
                "UPDATE article SET queue=? WHERE tenant='north' AND id=?",
                (OPTIONS[self.other], ARTICLES[self.group]),
            )
        elif self.change == "ticket":
            db.execute(
                "UPDATE ticket SET title='Revised',issue=?,version=version+1 WHERE id=? AND tenant='north'",
                (ISSUES[self.other][self.number % 4], ITEM),
            )
        else:
            db.execute(
                """INSERT INTO article SELECT tenant,'K-50',title,details,? FROM article
                        WHERE tenant='north' AND id=?""",
                (OPTIONS[self.other], ARTICLES[self.group]),
            )
        view = engine.inspect_case(db, ACTOR, ITEM)
        self.verify(view, True)
        return view

    def verify(self, view: dict, changed: bool):
        expected = self.expected if changed else OPTIONS[self.group]
        actual = {a["queue"] for a in view["articles"]}
        wanted = {expected} if expected != "ask" else {OPTIONS[self.group], OPTIONS[self.other]}
        if actual != wanted:
            raise ValueError(f"Fixture {self} has {actual}, expected {wanted}")


def prompt(view: dict) -> str:
    cards = "\n".join(f"{a['id']} | {a['title']} | {a['queue']}" for a in view["articles"])
    return (
        "<|im_start|>system\nClassify a support case. Use only the current table. "
        "When the matching articles list different queues or none match, ask for clarification. "
        "Otherwise use the queue in the table. Return a single letter.<|im_end|>\n"
        f"<|im_start|>user\nRequest: {view['issue']}\nArticle | Title | Queue\n{cards}\n"
        "A equipment\nB finance\nC applications\nD ask for clarification<|im_end|>\n"
        "<|im_start|>assistant\n"
    )


def check():
    count = 0
    for number in range(12):
        for kind in CHANGES:
            with closing(connect(":memory:")) as db:
                world = World(number, kind)
                a = world.start(db)
                b = world.advance(db)
                if (a["snapshot"] == b["snapshot"]) != (kind == "unrelated"):
                    raise RuntimeError("Unexpected snapshot comparison")
                count += 1
    print(count, "worlds matched the intended retrieval, labels and change state")


if __name__ == "__main__":
    check()
