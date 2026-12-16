"""One drink, one turn. Every proposed item must be read back to a customer."""
from dataclasses import dataclass
import re

# Names are shared across locations. Store offers, IDs and stock vary.
@dataclass(frozen=True)
class Offer:
    sku: str
    modifiers: tuple[str, ...]
    active: bool = True


@dataclass(frozen=True)
class Menu:
    revision: str
    items: dict[str, Offer]


TEA = ("no ice", "light ice", "no sugar")
COFFEE = ("oat milk", "no sugar")
MENUS = {
    "harbor": Menu("h7", {
        "apple tea": Offer("H01", TEA), "peach tea": Offer("H02", TEA),
        "cold brew": Offer("H03", COFFEE), "lime soda": Offer("H04", ("no ice",)),
        "hot cocoa": Offer("H05", ("oat milk",), False),
    }),
    "grove": Menu("g3", {
        "hot cocoa": Offer("G11", ("oat milk",)), "apple tea": Offer("G12", ("no ice",)),
        "cold brew": Offer("G13", COFFEE, False), "lemon soda": Offer("G14", ("no ice",)),
        "mint tea": Offer("G15", TEA),
    }),
}
QUANTITY = {"one": 1, "two": 2, "three": 3}
SIZES = {"large", "small", "medium"}
DIGITS = {"1": "one", "2": "two", "3": "three"}


def tokens(text):
    return [DIGITS.get(t, t) for t in re.findall(r"[a-z]+|[0-9]+", text.lower())]


def context(menu):
    """One fixed prior per location, independent of the held-out phrase."""
    items = sorted(name for name, offer in menu.items.items() if offer.active)
    options = sorted({m for offer in menu.items.values() if offer.active for m in offer.modifiers})
    return "Drinks: " + ", ".join(items) + ". Options: " + ", ".join(options) + "."


@dataclass(frozen=True)
class Decision:
    line: str | None
    reason: str


def line_for(words, menu):
    if len(words) < 4 or words[0] not in QUANTITY or words[1] not in SIZES:
        return Decision(None, "missing or ambiguous quantity or size")
    item = " ".join(words[2:4])
    offer = menu.items.get(item)
    if offer is None or not offer.active:
        return Decision(None, "unlisted or unavailable")
    tail = words[4:]
    if tail and tail[0] == "with":
        if len(tail) == 1:
            return Decision(None, "incomplete modifier")
        tail = tail[1:]
    option = " ".join(tail)
    if option and option not in offer.modifiers:
        return Decision(None, "unsupported or incomplete modifier")
    line = f"{offer.sku}/{QUANTITY[words[0]]}/{words[1]}/{option or 'standard'}"
    return Decision(line, "read back")


def propose(text, site, revision):
    """Reject stale menus. Accept a complete replacement only after 'actually'."""
    menu = MENUS.get(site)
    if not menu or revision != menu.revision:
        return Decision(None, "refresh menu")
    words = tokens(text)
    if len(words) > 32 or any(t in words for t in ("cancel", "stop", "never", "instead")):
        return Decision(None, "cancel or ambiguous change")
    if words[:3] == ["can", "i", "get"]:
        words = words[3:]
    if words[-1:] == ["please"]:
        words.pop()
    if "actually" not in words:
        return line_for(words, menu)
    idx = words.index("actually")
    original = line_for(words[:idx], menu)
    revised = line_for(words[idx+1:], menu)
    if not original.line or not revised.line:
        return Decision(None, "change needs clarification")
    return Decision(revised.line, "read back replacement")
