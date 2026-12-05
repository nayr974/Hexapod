"""BRIEF 825: A DOUBT ABOUT WHAT WAS HEARD IS A REPAIR OF THE LIVE EXCHANGE,
NEVER A QUESTION KEPT FOR LATER. personality.md 3.4 (what it may bring up;
803's fragment rule, of which this is the second of the family).

Ryan, on the remark of 2026-12-05T20:53:21Z (turn 53223: "Ryan, I think I
heard you mention some names earlier that came out garbled, "Tom Deluxe" and
"Dave Nick" or maybe Dave Nichols. Did you actually say those, or was that my
ears making things up?"): "another example of something that is just asking
to clarify transcription, not an interesting question, and only potentially
useful in the moment after any confusion but I think this is from some random
overheard conversation yesterday". The line was a topic raised from a
curiosity's DETAIL (route 6896779/6896780, 11-20 23:53:56Z) whose source cited
turns 36869 and 36872-36875: room speech, every one `overheard`.

Two refusals, decided structurally, at every site 803 refuses at:

(a) `OVERHEARD_ONLY` -- NOTHING WHOSE ONLY GROUNDS ARE TURNS NOT ADDRESSED TO
    IT MINTS A QUESTION TO HIM. The addressing verdict is the turn row's own
    `source`: `overheard` is speech not addressed to the robot, `voice` and
    `web` are his (`common.HIS_SOURCES`). A ground whose turns of the room
    (role `user`) hold at least one overheard turn and no turn of his, and
    that holds nothing read or seen besides (`read_or_seen`: a URL, a found
    web call, the camera's line), is refused, whatever the question is
    about. One addressed turn beside an overheard one keeps it.

(b) `HEARING_DOUBT` -- AN ITEM WHOSE ASK IS ABOUT THE TRANSCRIPT ITSELF
    (whether he said a word or a name, what a garbled stretch was). The
    minting call says so in a field of its schema (`note_curiosity`'s
    `about_my_hearing`, the inner life's WONDER line `HEARING`), and
    `doubts_hearing` is the code's backstop on the grounds: the words quote a
    stretch a turn of the ground holds (or the turn a quoted stretch came
    from) AND say their subject is the hearing of it.

Each refusal is one `fragment.refused` row (803's event) naming the site,
the reason and the turns. The in-the-moment repair -- the reply asking "sorry,
what was that name?" in the same exchange -- is no minting site and is
untouched.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any

from . import fragment
from .common import append_ledger, is_his_words, is_superseded, iso

log = logging.getLogger("mind.hearing")

WRITER = "mind.hearing"
#: 803's refusal row and lane: one event for the family, the reason says which.
LEDGER_SOURCE = fragment.LEDGER_SOURCE
REFUSED_EVENT = fragment.REFUSED_EVENT
REASON_FIELD = "reason"
#: The two reasons this brief names.
HEARING_DOUBT = "hearing_doubt"
OVERHEARD_ONLY = "overheard_only"
REASONS: tuple[str, ...] = (HEARING_DOUBT, OVERHEARD_ONLY)
#: The addressing verdict on a turn's row that is speech not addressed to it.
OVERHEARD_SOURCE = "overheard"
#: The schema field a minting call declares a hearing doubt in
#: (`note_curiosity`), and the inner life's WONDER slot word for it.
DECLARED_FIELD = "about_my_hearing"
WONDER_WORD = "HEARING"

#: A turn list a source spells after "turn(s)": `turns 36869, 36872-36875`.
#: A range is read whole up to `RANGE_MAX` ids; a longer one is not a ground
#: list but a span of the record, and only its ends are read.
_TURN_LIST = re.compile(
    r"\bturns?[\s:#]*((?:\d+(?:\s*[-–]\s*\d+)?)(?:\s*(?:,|and|&)\s*\d+(?:\s*[-–]\s*\d+)?)*)",
    re.IGNORECASE)
_PIECE = re.compile(r"(\d+)(?:\s*[-–]\s*(\d+))?")
RANGE_MAX = 20

#: Quoted words: straight or curly double quotes, one word or more.
_QUOTED = re.compile(r"[\"“]([^\"“”]{2,80})[\"”]")
_WORD = re.compile(r"[A-Za-z0-9']+")

#: THE WORDS SAY THEIR SUBJECT IS THE HEARING. Not the decision alone: a cue
#: refuses only beside a quoted stretch that a ground turn holds (`doubts_hearing`).
_HEARING_CUE = re.compile(
    r"\b(?:garbl\w*|mangl\w*|mis-?hear\w*|mis-?heard|mis-?transcri\w*"
    r"|transcri(?:ber|bed|bing|ption)\w*"
    r"|my\s+ears|ears\s+(?:making|playing|play|made)"
    r"|(?:hear|heard|caught)\s+(?:\w+\s+){0,2}(?:right|wrong|correctly|properly)"
    r"|(?:did|do)\s+(?:you|he)\s+(?:actually\s+|really\s+|just\s+)?(?:say|said|mention)"
    r"|(?:you|he)\s+(?:actually|really)\s+(?:say|said|mention\w*)"
    r"|(?:came|come|coming)\s+(?:through|out|in)\s+(?:\w+\s+)?(?:garbled|mangled|wrong|wrongly)"
    r"|input\s+channel|speech\s+recogni\w*|mic(?:rophone)?\s+(?:heard|caught|picked)"
    r"|what\s+(?:was|were)\s+(?:that|those)\s+(?:word|name)s?"
    r"|sounded\s+like\s+(?:you|he)\s+said)",
    re.IGNORECASE)


def _norm(text: Any) -> str:
    return " ".join(w.casefold().strip("'") for w in _WORD.findall(str(text or "")))


def turn_ids(refs: Any) -> list[int]:
    """Every turn id a ground carries, first-seen order: 803's spellings
    (`fragment.ground_turns`) and a list after "turns" (`turns 36869,
    36872-36875`, a range read whole up to `RANGE_MAX`). Pure."""
    out = list(fragment.ground_turns(refs))

    def add(n: int) -> None:
        if n > 0 and n not in out:
            out.append(n)

    def walk(ref: Any) -> None:
        if isinstance(ref, str):
            for m in _TURN_LIST.finditer(ref):
                for piece in _PIECE.finditer(m.group(1)):
                    lo = int(piece.group(1))
                    hi = int(piece.group(2)) if piece.group(2) else lo
                    if hi < lo:
                        lo, hi = hi, lo
                    if hi - lo >= RANGE_MAX:
                        add(lo)
                        add(hi)
                        continue
                    for n in range(lo, hi + 1):
                        add(n)
        elif isinstance(ref, Mapping):
            for field in ("ref", "source"):
                walk(ref.get(field))
        elif isinstance(ref, Iterable) and not isinstance(ref, (bytes, bytearray)):
            for r in ref:
                walk(r)
        elif ref is not None and not isinstance(ref, (int, float, bool)):
            #: a `telling.Ground`: its ref and its source.
            walk(getattr(ref, "ref", None))
            walk(getattr(ref, "source", None))

    walk(refs)
    return out


def quoted(text: Any) -> list[str]:
    """The stretches the words quote, first-seen order. Pure."""
    out: list[str] = []
    for m in _QUOTED.finditer(str(text or "")):
        phrase = " ".join(m.group(1).split()).strip(" ,.;:!?")
        if _norm(phrase) and phrase not in out:
            out.append(phrase)
    return out


def _turn(store: Any, ident: int) -> dict[str, Any] | None:
    try:
        rows = store.query("turns", where={"id": int(ident)}, limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is no ground
        return None
    return dict(rows[0]) if rows else None


def quoted_turns(store: Any, text: Any) -> list[int]:
    """The turns the quoted stretches came from (733's `telling.phrase_turn`:
    the oldest of his or of the room's that holds the stretch whole). Never
    raises."""
    from . import telling

    out: list[int] = []
    for phrase in quoted(text):
        try:
            g = telling.phrase_turn(store, phrase)
        except Exception:  # noqa: BLE001
            g = None
        ident = fragment.ground_turns(g.ref) if g is not None else []
        for n in ident:
            if n not in out:
                out.append(n)
    return out


def _room_rows(store: Any, ids: Iterable[int]) -> list[dict[str, Any]]:
    """The ground's turns of the room (role `user`, not superseded): his and
    what it overheard. The robot's own rows and its inner life's are no
    ground here."""
    out: list[dict[str, Any]] = []
    for ident in ids:
        row = _turn(store, ident)
        if row and row.get("role") == "user" and not is_superseded(row) and (
                is_his_words(row) or str(row.get("source") or "") == OVERHEARD_SOURCE):
            out.append(row)
    return out


#: WHAT ELSE A GROUND MAY HOLD THAT IS NOT TALK: something read (a URL, a web
#: call found on the point) or seen (the camera's account). 741 (4)'s
#: `telling.overheard_only` reads a question the same way: overheard and
#: nothing read, nothing seen. Its own thought and recall are no rescue.
_READ_OR_SEEN = re.compile(
    r"https?://|\bwww\.|\b[\w-]+\.(?:com|org|net|io|gov|edu|ca|co\.uk)\b"
    r"|\bcamera\b|\bview[\s:#]*\d+", re.IGNORECASE)
_RESCUING_STANDINGS = frozenset({"found", "seen"})


def read_or_seen(refs: Any) -> bool:
    """Does the ground hold something read or seen beside its talk? A URL or
    a camera line in a source string, a cite or `telling.Ground` in the
    `found` or `seen` standing, a scene cite. Pure."""
    def walk(ref: Any) -> bool:
        if ref is None or isinstance(ref, (bool, int, float)):
            return False
        if isinstance(ref, str):
            return bool(_READ_OR_SEEN.search(ref))
        if isinstance(ref, Mapping):
            if str(ref.get("standing") or "") in _RESCUING_STANDINGS \
                    or ref.get("kind") == "scene":
                return True
            return walk(ref.get("source"))
        if isinstance(ref, Iterable) and not isinstance(ref, (bytes, bytearray)):
            return any(walk(r) for r in ref)
        if str(getattr(ref, "standing", "") or "") in _RESCUING_STANDINGS:
            return True
        return walk(getattr(ref, "source", None))

    return walk(refs)


def overheard_only(store: Any, ids: Iterable[int]) -> list[int]:
    """(a): the overheard turns among `ids` when the ground holds overheard
    turns and NO turn addressed to it (his words, by the turn row's own
    verdict); [] otherwise. Never raises."""
    try:
        rows = _room_rows(store, ids)
    except Exception:  # noqa: BLE001 - a ground that cannot be read is not refused
        return []
    if not rows or any(is_his_words(r) for r in rows):
        return []
    return [int(r["id"]) for r in rows]


def asks_about_hearing(text: Any, held: Iterable[Any]) -> bool:
    """(b)'s backstop, pure: a hearing cue (`_HEARING_CUE`) AND a quoted
    stretch that one of the `held` texts (the ground turns' words) holds
    whole."""
    words = str(text or "")
    if not _HEARING_CUE.search(words):
        return False
    stretches = [s for s in (_norm(p) for p in quoted(words)) if s]
    have = [_norm(h) for h in held]
    return any(f" {s} " in f" {h} " for s in stretches for h in have)


def evidence(text: Any) -> dict[str, list[str]]:
    """What the backstop read in these words: the hearing cues and the
    quoted stretches (a dry run's row shows them). Pure."""
    words = " ".join(str(t or "") for t in (text if isinstance(text, (list, tuple))
                                             else [text]))
    return {"cues": [m.group(0) for m in _HEARING_CUE.finditer(words)][:3],
            "quotes": quoted(words)[:3]}


def doubts_hearing(store: Any, text: Any, ids: Iterable[int] = ()) -> bool:
    """(b)'s backstop: do these words ask about the hearing of a stretch the
    ground holds? A hearing cue (`_HEARING_CUE`) AND a quoted stretch that a
    ground turn holds whole, or that a turn of his or of the room holds
    (`quoted_turns`). Never raises."""
    words = str(text or "")
    if not _HEARING_CUE.search(words) or not quoted(words):
        return False
    try:
        if asks_about_hearing(words, [r.get("text") for r in _room_rows(store, ids)]):
            return True
        return bool(quoted_turns(store, words))
    except Exception:  # noqa: BLE001
        return False


def judge(store: Any, *, text: Any = "", refs: Any = (),
          declared: bool = False) -> tuple[str, list[int]] | None:
    """The reason this mint is refused, with the turns it rests on, or None.
    `text` is what the item would ask or say; `refs` its grounds in any of
    `turn_ids`' spellings; `declared` the minting call's own field. Never
    raises."""
    try:
        words = " ".join(str(t or "") for t in (text if isinstance(text, (list, tuple))
                                                 else [text]))
        ids = turn_ids(refs)
        for n in quoted_turns(store, words):
            if n not in ids:
                ids.append(n)
        if declared:
            return HEARING_DOUBT, ids
        if doubts_hearing(store, words, ids):
            return HEARING_DOUBT, ids
        heard = overheard_only(store, ids)
        if heard and not read_or_seen(refs):
            return OVERHEARD_ONLY, heard
    except Exception:  # noqa: BLE001 - a mint that cannot be judged is not refused
        log.warning("hearing: the mint was not judged", exc_info=True)
    return None


def refuse(store: Any, *, site: str, reason: str, turns: Iterable[int] = (),
           now: float | None = None, key: str = "", writer: str = WRITER) -> int | None:
    """One `fragment.refused` row naming the site, the reason and the turns
    (never the words). Never raises."""
    import time

    at = time.time() if now is None else float(now)
    ids = [int(t) for t in turns]
    try:
        return append_ledger(store, LEDGER_SOURCE, {
            "event": REFUSED_EVENT, "site": str(site), REASON_FIELD: str(reason),
            "turn_ids": ids, **({"turn_id": ids[0]} if ids else {}),
            **({"key": str(key)} if key else {}),
            "at": round(at, 3), "ts": iso(at)}, writer=writer)
    except Exception:  # noqa: BLE001 - accounting never costs the refusal
        log.warning("hearing: the refusal row was not written", exc_info=True)
        return None


def refused_on(store: Any, *, site: str, text: Any = "", refs: Any = (),
               declared: bool = False, now: float | None = None, key: str = "",
               writer: str = WRITER, write: bool = True) -> tuple[str, list[int]] | None:
    """`judge`, and the refusal's row when it refuses (`write`): the one call a
    minting site makes. None when the mint stands. Never raises."""
    found = judge(store, text=text, refs=refs, declared=declared)
    if found is not None and write:
        refuse(store, site=site, reason=found[0], turns=found[1], now=now, key=key,
               writer=writer)
    return found


__all__ = [
    "DECLARED_FIELD", "HEARING_DOUBT", "OVERHEARD_ONLY", "OVERHEARD_SOURCE", "REASONS",
    "REASON_FIELD", "REFUSED_EVENT", "WONDER_WORD", "asks_about_hearing", "doubts_hearing",
    "evidence", "judge", "overheard_only", "quoted", "quoted_turns", "read_or_seen",
    "refuse", "refused_on", "turn_ids",
]
