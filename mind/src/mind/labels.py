"""One normaliser for what the camera names and what a thought watches for.

BRIEF 449 RULING (8): a plain string compare fired for almost nothing -- of 764
model-written trigger classes in 438's state rows, 17 equal any detector label.
So ONE normaliser is applied to BOTH sides of a match (`mind.pursuit`): the
console's rule (`brain/console/perception_views.py:_normalise_ref`: casefold,
every non-alphanumeric run to `_`), perception's alias table
(`perception/detect_objects.py:ALIASES`), a plural fold through
`residents.stem`, and `route.CLASS_SYNONYMS` re-keyed to the post-alias
spellings. `mind` imports neither `brain` nor `perception`, so the rule and the
table are carried here and held equal to both by test 449.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

#: `perception/detect_objects.py:ALIASES`, verbatim (held equal by test 449).
#: BRIEF 702c: THE FALLBACK, NOT THE TABLE. A name resolves through the live
#: table `room_now` carries (`table`), which holds these entries and the
#: detector list's joins; these stand alone only when the room carries none.
ALIASES = {"laptop": "screen", "monitor": "screen", "water_bottle": "bottle"}
#: BRIEF 702c: `room_now.object_aliases` (`brain/row_keys.py:
#: ROOM_OBJECT_ALIASES`, held equal by test 702c): every alias -> its
#: confirmed name, label spelling. `mind` imports neither row_keys.
ROOM_OBJECT_ALIASES = "object_aliases"
#: BRIEF 702f revision (B)(i): `room_now.object_relations` (`brain/row_keys.py:
#: ROOM_OBJECT_RELATIONS`, held equal by test 702f): the detector list's kind
#: relations, `[specific, general]`, label spelling.
ROOM_OBJECT_RELATIONS = "object_relations"
_NON_ALNUM = re.compile(r"[^a-z0-9]+")

#: THE DETECTOR'S VOCABULARY: YOLO-World-v2's 40 classes baked at export,
#: `~/models/hexapod/31/yolo_world_v2s_640.classes.json` on gx10-1 (vocab
#: version 1, read 2026-11-12 with `cat`), less `person` (ignored on ingest,
#: `detect_objects.IGNORED_CLASSES`). Changing it is a rebuild of the graph,
#: not a config line, so a constant is honest; a rebuild re-reads this.
DETECTOR_CLASSES: tuple[str, ...] = (
    "armchair", "desk", "blinds", "lamp", "figurine", "helmet", "model rocket",
    "action figure", "toy airplane", "lamp shade", "lamp base", "lamp arm",
    "lamp head", "lamp joint", "closet", "water bottle", "bottle", "candle",
    "monitor", "bottle cap", "cable", "curtain rod", "pen", "pen holder",
    "bottle opener", "antenna", "vinyl record", "book", "cross", "globe",
    "poster", "microphone", "shelf", "headphones", "mouse", "keyboard",
    "glasses", "microphone stand", "wine glass",
)

#: `route.CLASS_SYNONYMS` (`mind/route.py:140`), the same table; re-keyed below.
_ENDS_ES = ("ss", "x", "ch", "sh")


def token(value: object) -> str:
    """Case and punctuation folded, no alias: the console's `_normalise_token`.
    A person's name is matched on this, so a person called Laptop is no screen."""
    return _NON_ALNUM.sub("_", str(value or "").strip().lower()).strip("_")


def fold(word: str) -> str:
    """The plural fold through `residents.stem`: a word and its plural meet.

    `stem` strips `-ing/-ed/-es/-s` only from words of five letters or more,
    so the fold stems the PLURAL of each spelling: `bottle` and `bottles` are
    both `bottl`, `cup` and `cups` both `cups`, `glass` and `glasses` both
    `glass`."""
    from .residents import stem

    if not word:
        return word
    if word.endswith(_ENDS_ES):
        return stem(word + "es")
    if word.endswith("s"):
        return stem(word)
    return stem(word + "s")


def table(aliases: object = None) -> dict[str, str]:
    """BRIEF 702c: the alias table a name resolves through: the fixed entries
    with the live table (`room_now.object_aliases`) over them, each side in
    `token` spelling. No table, or not a mapping, is the fixed entries alone."""
    out = dict(ALIASES)
    if isinstance(aliases, Mapping):
        for alias, name in aliases.items():
            key, to = token(alias), token(name)
            if key and to:
                out[key] = to
    return out


def resolve(value: object, aliases: object = None) -> str:
    """BRIEF 702c: `token`, then followed through `table` to the confirmed
    name; a chain is followed and a cycle stops."""
    name, tab, seen = token(value), table(aliases), set()
    while name in tab and name not in seen:
        seen.add(name)
        name = tab[name]
    return name


def former_names(label: object, *, aliases: object = None,
                 names: Iterable[object] = (),
                 relations: object = None) -> tuple[str, ...]:
    """BRIEF 702c: every name a thing now called `label` may have been held
    under: the label, the thing's own name history (`room_now.objects[].names`)
    and every alias the table resolves to the same confirmed name. The label
    leads; `token` spelling; no repeats.

    BRIEF 702f revision (B)(i): and every name RELATED to one of those by kind
    (`room_now.object_relations`, `[specific, general]` pairs), either way: a
    white mug where a mug was held is not new, nor a mug where a white mug
    was. A relation is one step; it is not followed on."""
    head = token(label)
    if not head:
        return ()
    out = [head]
    for name in names or ():
        got = token(name)
        if got and got not in out:
            out.append(got)
    want = {resolve(n, aliases) for n in out}
    for alias in sorted(table(aliases)):
        if alias not in out and resolve(alias, aliases) in want:
            out.append(alias)
    related: list[str] = []
    pairs = relations if isinstance(relations, (list, tuple)) else ()
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        a, b = (resolve(x, aliases) for x in pair)
        for one, other in ((a, b), (b, a)):
            if one in want and other and other not in out and other not in related:
                related.append(other)
    return tuple(out + related)


def normalise(value: object, aliases: object = None) -> str:
    """BRIEF 449 (8): the ONE spelling a label and a watched class are compared in.
    BRIEF 702c: through the live alias table when one is given (`table`)."""
    base = resolve(value, aliases)
    folded = "_".join(fold(w) for w in base.split("_") if w)
    return _CANONICAL.get(folded, folded)


def _synonym_groups() -> dict[str, str]:
    """`route.CLASS_SYNONYMS` re-keyed to post-alias, folded spellings: every
    member of a group maps to the group's key."""
    from .route import CLASS_SYNONYMS

    def spelt(value: str) -> str:
        base = token(value)
        return "_".join(fold(w) for w in ALIASES.get(base, base).split("_") if w)

    #: A synonym that folds onto a DIFFERENT detector class is left out: the
    #: table's `glass` (a drinking glass) folds onto the detector's `glasses`
    #: (eyewear), and spectacles are not a cup.
    classes = {spelt(c) for c in DETECTOR_CLASSES}
    out: dict[str, str] = {}
    for key, others in CLASS_SYNONYMS.items():
        head = spelt(key)
        for member in (key, *others):
            m = spelt(member)
            if m != head and m in classes:
                continue
            out.setdefault(m, out.get(head, head))
    return out


_CANONICAL: dict[str, str] = {}
_CANONICAL.update(_synonym_groups())


def same(a: object, b: object, aliases: object = None) -> bool:
    """Do two spellings name one thing, both through `normalise` (and the live
    alias table, BRIEF 702c)?"""
    left, right = normalise(a, aliases), normalise(b, aliases)
    return bool(left) and left == right


#: BRIEF 449 RULING (10): the short words `residents.terms_of` admits below
#: its four-letter floor, because the camera can see them (`pen`, and `cup` and
#: `mug` through the synonym table).
def _short_words() -> frozenset[str]:
    from .route import CLASS_SYNONYMS

    words: set[str] = set()
    for name in (*DETECTOR_CLASSES, *CLASS_SYNONYMS,
                 *(w for ws in CLASS_SYNONYMS.values() for w in ws)):
        words |= {w for w in token(name).split("_") if 0 < len(w) < 4}
    return frozenset(words)


SEEABLE_SHORT_WORDS = _short_words()


def seeable(term: object) -> bool:
    """Is this watch term one the detector can report (a class, an alias or a
    synonym of one)?"""
    want = normalise(term)
    return bool(want) and want in _SEEABLE


_SEEABLE = frozenset({normalise(c) for c in DETECTOR_CLASSES}
                     | {normalise(a) for a in ALIASES})

#: BRIEF 449 RULING (11): the line the thought writers (loom, reverie,
#: preoccupation) add to their instructions, naming what the camera can see.
#: BRIEF 613: it said "make at least one watch term" one, which nothing
#: checks (`seeable` has no caller in the writers), so it is said as a
#: preference with no count.
SEEABLE_WATCH_LINE = (
    " When the thought is about the room, prefer watch terms that are "
    "things the camera can see: " + ", ".join(DETECTOR_CLASSES) + "."
)
