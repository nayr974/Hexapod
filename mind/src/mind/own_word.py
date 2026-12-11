"""BRIEF 957: ITS OWN REPLY IS NOT GROUND FOR A RECORD.

personality.md sections 4 and 7; decision 402. Ryan, 12-11: an invented
memory is "fine character so long as it's not stored as record of fact".

The instance (12-11 08:20Z, reply t61682): asked "Do you dream?", the robot
said "it comes out as a diary I don't trust afterwards ... I got a bit of one
last night about the shelf." By 16:00Z that line had come to rest as the inner
life's gist ("The shelf made it into last night's diary ..."), two moments
("... got the honest answer, diary included") and thirteen curiosities ("What
does the diary say about tonight?"). No row of anything that happened held a
diary or a dream: only its own spoken line did.

THE RULE IS A CLOSED FIELD, NOT A READING OF THE WORDS (planning's rework of
957; decision 371 rules out a hand-kept word list). Every gated write says
what it RESTS ON, one of four (`RESTS`), with its ref:

* `happened`: something that happened. It stands only on a ref that
  `selfhood.resolve` takes as LIVED evidence (test_789's ground: an act, a
  lived ledger row, a moment marked outside the inner life) and whose kind is
  not `spoken` -- its own reply is something it said.
* `he_said`: something he said. It stands only on a ref that resolves to a
  turn of HIS, read from the row (his role, his channels, not talked past;
  not marked overheard or denied by `turn_marks`).
* `i_said`: something it said out loud. ALONE it is no record: refused.
* `guess`: its guess. Stored MARKED as a guess (`GUESS_MARK` on the words,
  `rests_on: guess` on the row) and read as one wherever it is read, never as
  fact: decision 402's character, not a record.

CODE DECIDES (`judge`): a missing or unknown field, a ref that does not
resolve, or one of the wrong kind falls to REFUSED, never to stored. A refusal
writes one `own_word.refused` row naming the site, the field, the ref and why
(`gate`). The reply itself is untouched: what it says aloud is character.

Where its own reply is READ as a source it is labelled as something it SAID
(`SAID_WHO`, `SAID_NOTE`).

`mind` imports nothing (`mind/pyproject.toml`): the store is duck-typed.
Never raises: a read that fails grounds nothing.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any

from .common import append_ledger, is_his_words, iso, truncate

log = logging.getLogger(__name__)

WRITER = "mind.own_word"
LEDGER_SOURCE = "route"
REFUSED_EVENT = "own_word.refused"

#: THE CLOSED FIELD.
HAPPENED = "happened"
HE_SAID = "he_said"
I_SAID = "i_said"
GUESS = "guess"
RESTS: tuple[str, ...] = (HAPPENED, HE_SAID, I_SAID, GUESS)
#: The field's name on a tool's schema and on a stored row, and its ref's.
FIELD = "rests_on"
REF_FIELD = "rests_ref"
#: A ref is a few rows named (`turn 12`, `ledger 88`, `tool 4`).
REF_CHARS = 80

#: What `judge` decides.
STORED = "stored"
STORED_GUESS = "stored_as_guess"
REFUSED = "refused"

#: Why a write was refused (on its row and its site's drop).
WHY_NO_FIELD = "no_rests_on"
WHY_I_SAID = "i_said_alone"
WHY_NO_REF = "no_ref"
WHY_UNRESOLVED = "ref_unresolved"
WHY_SPOKEN = "happened_on_its_own_reply"
WHY_NOT_LIVED = "happened_not_lived"
WHY_NOT_HIS = "he_said_not_his_turn"

#: A guess, as stored and read.
GUESS_MARK = "(my guess)"

#: The robot's own reply, where a reader is shown it (the inner life's
#: grounding and conversation blocks): something it SAID.
SAID_WHO = "you said (out loud)"
SAID_NOTE = ("A line of yours here is what you SAID, not a record of what "
             "happened: a dream, a diary, a memory or something you did that it "
             "tells of is not true because you said it, and is never kept as fact.")
#: The kind `selfhood.resolve` gives its own reply said aloud.
SPOKEN = "spoken"
CLAIM_CHARS = 200

#: THE FIELD ON A TOOL'S SCHEMA (`mark_moment`, `note_curiosity`,
#: `remember_fact` about itself): both properties bounded.
SCHEMA_PROPERTIES: dict[str, Any] = {
    FIELD: {
        "type": "string", "enum": list(RESTS),
        "description": (
            "What this rests on, one of four: 'happened' (something that happened: give "
            "its row in rests_ref, e.g. 'tool 12' or 'ledger 88'), 'he_said' (something "
            "he said: give his turn, e.g. 'turn 61681'), 'i_said' (only something you "
            "said out loud: that is never kept as a record), 'guess' (your guess: kept, "
            "marked as a guess)."),
    },
    REF_FIELD: {
        "type": "string", "maxLength": REF_CHARS,
        "description": "The row it rests on, for 'happened' or 'he_said': 'turn 61681', "
                       "'tool 12', 'ledger 88'.",
    },
}

#: THE FIELD ON AN INNER-LIFE LINE: a closing tag, `[rests: happened ledger
#: 88]`, `[rests: he_said turn 12]`, `[rests: i_said]`, `[rests: guess]`.
TAG_RE = re.compile(r"\s*\[\s*rests?(?:[\s_]+on)?\s*:?\s*([^\]]*)\]\s*$", re.I)
#: The field's own spellings at the head of a tag, longest first.
_HEADS = re.compile(r"^(something[\s_]+that[\s_]+happened|happened|he[\s_]+said|"
                    r"i[\s_]+said|my[\s_]+guess|guess)\b\s*[|,;:]?\s*", re.I)
TAG_HELP = ("Every NOTE, REFLECT, REMEMBER, WONDER, SELF and THOUGHT line ends with what "
            "it rests on, in brackets: [rests: happened <row>] for something that "
            "happened (a row of it: tool 12, ledger 88), [rests: he_said turn <id>] for "
            "something he said, [rests: i_said] when only your own words hold it (that "
            "is never kept), or [rests: guess] for your guess (kept, marked as one).")


def field(value: Any) -> str | None:
    """The closed field's value, or None for anything outside it. Spacing,
    case and a leading 'my'/'something' are the field's own spellings
    ('he said', 'my guess'); nothing else is read. PURE."""
    text = re.sub(r"[\s-]+", "_", str(value or "").strip().lower())
    for head in ("something_that_", "my_", "something_"):
        if text.startswith(head) and text[len(head):] in RESTS:
            text = text[len(head):]
    return text if text in RESTS else None


def split_tag(line: Any) -> tuple[str, dict[str, str] | None]:
    """`(the line without its closing tag, {"on": field or raw, "ref": ...})`,
    or `(line, None)` when it carries no tag. PURE."""
    text = str(line or "")
    m = TAG_RE.search(text)
    if not m:
        return text, None
    inner = m.group(1).strip()
    head = _HEADS.match(inner)
    if head is None:
        #: Not one of the four: kept as written, so `judge` refuses it.
        return text[:m.start()].rstrip(), {"on": inner.lower()[:REF_CHARS], "ref": ""}
    on = field(head.group(1))
    return text[:m.start()].rstrip(), {"on": on or head.group(1).lower(),
                                       "ref": inner[head.end():].strip()[:REF_CHARS]}


def as_refs(cites: Any) -> list[str]:
    """Refs in `selfhood.resolve`'s `table:id` shape, from ref text
    (`turn 12`, `tool 4`, `ledger:88`) or 738's cite dicts. PURE."""
    from .selfhood import parse_refs

    out: list[str] = []
    items: Iterable[Any] = cites if isinstance(cites, list | tuple | set) else [cites]
    for item in items:
        if isinstance(item, Mapping):
            table = str(item.get("table") or "")
            table = {"turn": "turns", "tool": "tool_calls"}.get(table, table)
            if table in ("turns", "tool_calls", "ledger") and str(item.get("id") or "").isdigit():
                out.append(f"{table}:{int(item['id'])}")
        elif item is not None:
            out += parse_refs(str(item))
    return list(dict.fromkeys(out))


def _his_turn(store: Any, ref: str) -> bool:
    table, _, num = ref.partition(":")
    if table != "turns" or not num.isdigit():
        return False
    try:
        rows = store.query("turns", where={"id": int(num)}, limit=1)
    except Exception:  # noqa: BLE001 - an unreadable row is not his
        return False
    if not rows or not is_his_words(rows[0]):
        return False
    try:
        from . import turn_marks

        return not turn_marks.resolves_nothing(store, rows[0])
    except Exception:  # noqa: BLE001 - a mark that cannot be read leaves his turn his
        return True


def judge(store: Any, rests_on: Any, ref: Any = "") -> dict[str, Any]:
    """WHAT CODE MAKES OF THE FIELD: `{"outcome", "why", "rests_on", "ref"}`.
    `stored` on a ground that holds, `stored_as_guess` for a guess, `refused`
    otherwise -- never stored on a ref that does not resolve or is of the
    wrong kind. Reads the store only for `happened` and `he_said`."""
    on = field(rests_on)
    raw = str(ref or "").strip()[:REF_CHARS]
    out = {"rests_on": on or str(rests_on or ""), "ref": raw}
    if on is None:
        return {**out, "outcome": REFUSED, "why": WHY_NO_FIELD}
    if on == GUESS:
        return {**out, "outcome": STORED_GUESS, "why": ""}
    if on == I_SAID:
        return {**out, "outcome": REFUSED, "why": WHY_I_SAID}
    refs = as_refs(raw)
    if not refs:
        return {**out, "outcome": REFUSED, "why": WHY_NO_REF}
    if on == HE_SAID:
        for one in refs:
            if _his_turn(store, one):
                return {**out, "ref": one, "outcome": STORED, "why": ""}
        return {**out, "outcome": REFUSED, "why": WHY_NOT_HIS}
    from .selfhood import resolve

    why = WHY_UNRESOLVED
    for one in refs:
        try:
            got = resolve(store, one)
        except Exception:  # noqa: BLE001 - a ref that cannot be read grounds nothing
            log.warning("own_word: %s could not be resolved", one, exc_info=True)
            got = None
        if got is None:
            #: A row that exists and is no lived evidence is the wrong kind.
            why = WHY_NOT_LIVED if _exists(store, one) and why == WHY_UNRESOLVED else why
            continue
        if got.get("kind") == SPOKEN:
            why = WHY_SPOKEN
            continue
        return {**out, "ref": one, "outcome": STORED, "why": ""}
    return {**out, "outcome": REFUSED, "why": why}


def ground_of(store: Any, refs: Any) -> tuple[str, str]:
    """THE FIELD A CODE-MADE WRITE SETS from the rows it holds (loom's beats,
    a taste's receipts, a stamped scene row): `happened` on the first that
    `judge` takes as lived, else `he_said` on the first turn of his, else
    `guess` -- never `i_said` and never a reading of the words. Its own
    replies alone make a guess: kept marked, never a record."""
    for on in (HAPPENED, HE_SAID):
        for one in as_refs(refs):
            if judge(store, on, one)["outcome"] == STORED:
                return on, one
    return GUESS, ""


def _exists(store: Any, ref: str) -> bool:
    table, _, num = ref.partition(":")
    try:
        return bool(store.query(table, where={"id": int(num)}, limit=1))
    except Exception:  # noqa: BLE001
        return False


def refuse(store: Any, *, site: str, text: Any, verdict: Mapping[str, Any],
           now: float | None = None, writer: str = WRITER) -> int | None:
    """THE REFUSAL, COUNTED ON A ROW: the site, the claim's first words, the
    field, the ref and why. Never raises."""
    import time

    at = time.time() if now is None else float(now)
    try:
        return append_ledger(store, LEDGER_SOURCE, {
            "event": REFUSED_EVENT, "site": str(site), "why": str(verdict.get("why") or ""),
            FIELD: str(verdict.get("rests_on") or ""), REF_FIELD: str(verdict.get("ref") or ""),
            "claim": truncate(" ".join(str(text or "").split()), CLAIM_CHARS),
            "at": round(at, 3), "ts": iso(at)}, writer=writer)
    except Exception:  # noqa: BLE001 - accounting never costs the refusal
        log.warning("own_word: the refusal row was not written", exc_info=True)
        return None


def gate(store: Any, *, site: str, text: Any, rests_on: Any, ref: Any = "",
         now: float | None = None, writer: str = WRITER) -> dict[str, Any]:
    """The one call a gated site makes: `judge`, and the refusal's row when
    it refuses. The site stores on `stored`, stores MARKED (`marked`) on
    `stored_as_guess`, and writes nothing on `refused`."""
    verdict = judge(store, rests_on, ref)
    if verdict["outcome"] == REFUSED:
        refuse(store, site=site, text=text, verdict=verdict, now=now, writer=writer)
    return verdict


def gate_tag(store: Any, *, site: str, text: Any, tag: Mapping[str, Any] | None,
             now: float | None = None, writer: str = WRITER) -> dict[str, Any]:
    """`gate` for an inner-life line's tag (`split_tag`): no tag is no field."""
    tag = tag or {}
    return gate(store, site=site, text=text, rests_on=tag.get("on"), ref=tag.get("ref", ""),
                now=now, writer=writer)


def marked(text: Any) -> str:
    """A guess's words as stored and read: `GUESS_MARK` first, once. PURE."""
    words = str(text or "").strip()
    return words if words.startswith(GUESS_MARK) else f"{GUESS_MARK} {words}".strip()


def is_guess(text_or_row: Any) -> bool:
    """Is this stored text (or row payload) a guess? PURE."""
    if isinstance(text_or_row, Mapping):
        return str(text_or_row.get(FIELD) or "") == GUESS
    return str(text_or_row or "").strip().startswith(GUESS_MARK)


def stored_text(text: Any, verdict: Mapping[str, Any]) -> str:
    """The words a site stores for a verdict that is not refused. PURE."""
    return marked(text) if verdict.get("outcome") == STORED_GUESS else str(text or "")


def row_fields(verdict: Mapping[str, Any]) -> dict[str, str]:
    """The field and its ref, for the stored row. PURE."""
    return {FIELD: str(verdict.get("rests_on") or ""), REF_FIELD: str(verdict.get("ref") or "")}


__all__ = [
    "FIELD", "GUESS", "GUESS_MARK", "HAPPENED", "HE_SAID", "I_SAID", "LEDGER_SOURCE",
    "REFUSED", "REFUSED_EVENT", "REF_CHARS", "REF_FIELD", "RESTS", "SAID_NOTE", "SAID_WHO",
    "SCHEMA_PROPERTIES", "SPOKEN", "STORED", "STORED_GUESS", "TAG_HELP", "WHY_I_SAID",
    "WHY_NOT_HIS", "WHY_NO_FIELD", "WHY_SPOKEN", "WHY_UNRESOLVED", "WRITER", "as_refs",
    "field", "gate", "gate_tag", "ground_of", "is_guess", "judge", "marked", "refuse", "row_fields",
    "split_tag", "stored_text",
]
