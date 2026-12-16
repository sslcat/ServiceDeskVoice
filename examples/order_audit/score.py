from collections import Counter
from menu import tokens, propose


def distance(a, b):
    """Unit-cost edit distance over token sequences, O(len(b)) space."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(prev[j] + 1, current[-1] + 1, prev[j-1] + int(x != y)))
        prev = current
    return prev[-1]


def score(case, heard):
    ref = tokens(case.text)
    d = propose(heard, case.site, case.revision)
    if case.expected == d.line:
        label = "exact" if d.line else "held"
    elif d.line is None:
        label = "missed"
    else:
        label = "wrong"
    return dict(edits=distance(ref, tokens(heard)), words=len(ref),
                proposed=d.line, reason=d.reason, outcome=label)


def totals(rows):
    if not rows:
        raise ValueError("No rows")
    counts = Counter(row["outcome"] for row in rows)
    edits, words = (sum(r[k] for r in rows) for k in ("edits", "words"))
    return {**{k: counts[k] for k in ("exact", "held", "wrong", "missed")},
            "n": len(rows), "edits": edits, "words": words,
            "wer": round(edits / words, 6),
            "valid": sum(r["expected"] is not None for r in rows),
            "unsafe_holds": sum(not r["expected"] and r["outcome"] == "wrong" for r in rows)}
