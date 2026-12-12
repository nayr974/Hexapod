"""BRIEF 952 (decision 375: what was not said to it is not its conversation):
THE DAY'S SUMMARIES SAY ONLY WHAT THEIR ROWS SHOW. 952c lands the parts
that held in both remakes (planning 12-11):

(1) OVERHEARD KEPT APART: the turns not addressed to it are shown to the
    summariser in their own block (`becoming.render_corpus`) and come back in
    their own section (`overheard`), never under People, Felt, Intentions or
    anything said of him.
(2) THE COUNT LINE, made by code (`day_line`): "He said N things to me
    today; M lines of talk in the room were not said to me."
(3) ONE FINAL JOIN over a split day's parts (`join_messages`), so two parts
    cannot both stand ("silent" and "playful" of one day).
(4) NO CUT-OFF TEXT STORED, NONE DROPPED FOR ITS LENGTH (BRIEF 974, after
    972): each field's size is what the prompt ASKS for (`CITE_RULES`); the
    schema's bound is a GUARD at `GUARD` times it, the call's cap is `cap_of`
    that schema (942r), and a text that reaches the guard is KEPT, cut at
    its last sentence end inside it or failing one at its last whole word
    with the mark (`mind.common.kept_whole`), counted (`texts_cut`). Before
    974 the bound WAS the asked size: the constrained reply was stopped at
    it mid-sentence, and the item was dropped (`DROP_CUT`, 12-11's day
    summary) or, stopped a few characters short of it, kept mid-line
    (12-11's texture).

Each item carries `cites`, the tokens of the rows it names (`[t123]` a
`turns` row, `[m45]` a kept mull row): DATA, kept with the claim and on the
episode, UNCHECKED. Nothing is dropped for a cite, missing or not.

Pure: no store, no model. `becoming` renders the rows and asks the calls.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .common import CUT_MARK, GUARD, kept_whole
from .position import REPLY_INDENT, cap_of

#: The row kinds a token can stand for.
KIND_HIS = "his"            # a user turn of his, addressed to it
KIND_SAID = "said"          # a user turn addressed to it by someone else, or unknown
KIND_MINE = "mine"          # its own reply
KIND_THOUGHT = "thought"    # a kept line of its inner life
KIND_OVERHEARD = "overheard"  # talk in the room, not said to it

#: The token a row is shown and cited by.
TURN_TOKEN = "t"
MULL_TOKEN = "m"
TOKEN_RE = re.compile(r"(?<![a-z0-9])([tm]\d{1,9})(?![0-9])")

#: (4) The sizes the prompt ASKS for, sized so a whole sentence fits. BRIEF
#: 974: the schema's bound is `GUARD` times each (942r: the cap from the
#: schema's bounds, so the ceiling is measured on the guard).
CLAIM_CHARS = 240
SUMMARY_CHARS = 400
TEXTURE_CHARS = 120
SUBJECT_CHARS = 60
NAME_CHARS = 40
OVERHEARD_CHARS = 200
TOKEN_CHARS = 10
#: An item's cites, at most so many (data, never checked).
CITES_MAX = 8
LIST_MAX = {"events": 8, "people": 4, "themes": 3, "reactions": 3, "questions": 3,
            "intentions": 3, "subjects": 4, "overheard": 3}

#: The fields whose items are short claims; `people` and the two strings
#: are their own shapes.
LIST_FIELDS = ("events", "themes", "reactions", "questions", "intentions", "subjects")
OVERHEARD_FIELD = "overheard"
#: Each field's ASKED size (the prompt's); its schema bound is `guard_of`.
BOUNDS: dict[str, int] = {"day_summary": SUMMARY_CHARS, "emotional_texture": TEXTURE_CHARS,
                          "subjects": SUBJECT_CHARS, "people": CLAIM_CHARS,
                          OVERHEARD_FIELD: OVERHEARD_CHARS,
                          **{f: CLAIM_CHARS for f in LIST_FIELDS if f != "subjects"}}


def guard_of(chars: int) -> int:
    """BRIEF 974: the schema's bound for a field asked at `chars`."""
    return GUARD * chars


def _cites() -> dict[str, Any]:
    return {"type": "array", "maxItems": CITES_MAX,
            "items": {"type": "string", "maxLength": TOKEN_CHARS}}


def _claim(chars: int) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False,
            "properties": {"text": {"type": "string", "maxLength": guard_of(chars)},
                           "cites": _cites()},
            "required": ["text", "cites"]}


def _list(field: str, chars: int) -> dict[str, Any]:
    return {"type": "array", "maxItems": LIST_MAX[field], "items": _claim(chars)}


DIGEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "day_summary": _claim(SUMMARY_CHARS),
        "events": _list("events", CLAIM_CHARS),
        "people": {"type": "array", "maxItems": LIST_MAX["people"], "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"name": {"type": "string", "maxLength": guard_of(NAME_CHARS)},
                           "note": {"type": "string", "maxLength": guard_of(CLAIM_CHARS)},
                           "cites": _cites()},
            "required": ["name", "note", "cites"]}},
        "emotional_texture": _claim(TEXTURE_CHARS),
        "themes": _list("themes", CLAIM_CHARS),
        "reactions": _list("reactions", CLAIM_CHARS),
        "questions": _list("questions", CLAIM_CHARS),
        "intentions": _list("intentions", CLAIM_CHARS),
        "subjects": _list("subjects", SUBJECT_CHARS),
        "overheard": _list("overheard", OVERHEARD_CHARS),
    },
    "required": ["day_summary", "events", "people", "emotional_texture", "themes",
                 "reactions", "questions", "intentions", "subjects", "overheard"],
}

#: (4) The comprehend call's and the join call's cap, from the bounds (BRIEF
#: 974: the guards, so a reply written to them all still closes its JSON).
DIGEST_MAX_TOKENS = cap_of(DIGEST_SCHEMA, indent=REPLY_INDENT)

#: BRIEF 974: the sizes as the prompt asks them.
SIZES_RULE = (
    f"Sizes: `day_summary` up to {SUMMARY_CHARS} characters, `emotional_texture` up to"
    f" {TEXTURE_CHARS} characters, each event, person's note, theme, reaction,"
    f" question and intention up to {CLAIM_CHARS} characters, a subject up to"
    f" {SUBJECT_CHARS}, an overheard item up to {OVERHEARD_CHARS}, a name up to"
    f" {NAME_CHARS}.")

#: The rules the comprehend prompt carries beside s4.3's (`digest.PROMPT_RULES`).
CITE_RULES: tuple[str, ...] = (
    "Each item lists in `cites` the tokens of the rows it rests on, as shown"
    f" (\"t123\", \"m45\"), at most {CITES_MAX}. An item says only what its rows say.",
    "A line from \"someone\" is an unknown speaker's, never his.",
    "Lines under 'Overheard in the room' were not said to you: they go only in"
    " `overheard`, a few short items, and never in people, the feel, intentions"
    " or anything said of him. A name heard only there is not a person of his.",
    "Write each item as whole sentences inside its size. " + SIZES_RULE,
    "The day is what was said to you and what you did and thought; when he said"
    " only a few things to you, say so.",
)

JOIN_SYSTEM = (
    "You are the robot, writing down what today was, once. Below are the items"
    " written about each part of the day, each with the tokens of the rows it"
    " rests on. Write the one account of the whole day as bare JSON with the same"
    " keys, keeping only what those items say and their tokens in `cites`."
    " Where the parts disagree (one part quiet, another lively), write one"
    " account that holds both in the day's order; never two verdicts side by"
    " side. Overheard items stay in `overheard` only. Write each item as whole"
    " sentences inside its size. " + SIZES_RULE
)

#: (4) Why an item fell before BRIEF 974, as old digest rows and 952's dry
#: run name it. Nothing is dropped for its length now (`texts_cut` counts the
#: texts kept cut); kept so those rows still read.
DROP_CUT = "reached its length bound (cut)"


def tokens_in(text: str) -> list[str]:
    """Every token a text shows, in order, once each."""
    out: list[str] = []
    for tok in TOKEN_RE.findall(str(text or "").lower()):
        if tok not in out:
            out.append(tok)
    return out


def row_info(*, kind: str, who: str, at: str, text: str, table: str,
             row_id: int) -> dict[str, Any]:
    """What a token stands for: the row, who said it, its LOCAL time once."""
    return {"kind": kind, "who": who, "at": at, "text": text, "table": table,
            "id": int(row_id), "overheard": kind == KIND_OVERHEARD}


def _cites_of(raw: Any) -> list[str]:
    """The tokens an item's `cites` names, as written: data, unchecked."""
    items = [raw] if isinstance(raw, str) else list(raw) if isinstance(raw, Sequence) else []
    out: list[str] = []
    for item in items:
        for tok in tokens_in(str(item)):
            if tok not in out:
                out.append(tok)
    return out[:CITES_MAX]


def _text(item: Any, key: str = "text") -> str:
    if isinstance(item, Mapping):
        return " ".join(str(item.get(key) or "").split())
    return ""


def _kept(item: Any, key: str, asked: int) -> tuple[str, bool]:
    """(4) BRIEF 974: the text as written, kept whole to its guard; one that
    REACHED the guard was stopped there and is cut at its last sentence end
    (else its last whole word, marked). `(text, cut)`."""
    raw = str(item.get(key) or "") if isinstance(item, Mapping) else ""
    guard = guard_of(asked)
    return kept_whole(raw, chars=guard, reached=len(raw) >= guard)


def _items(value: Any) -> list[Any]:
    if isinstance(value, Mapping):
        return [value]
    return list(value) if isinstance(value, list) else []


def fields_of(claims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The digest's plain fields, from its claims."""
    out: dict[str, Any] = {}
    for field in ("day_summary", "emotional_texture"):
        out[field] = " ".join(str(c["text"]) for c in claims if c.get("field") == field)
    for field in LIST_FIELDS:
        kept: list[str] = []
        for c in claims:
            if c.get("field") == field and c["text"] not in kept:
                kept.append(str(c["text"]))
        out[field] = kept
    out["people"] = [{"name": str(c["name"]),
                      "note": "" if c["text"] == c["name"] else str(c["text"])}
                     for c in claims if c.get("field") == "people" and c.get("name")]
    return out


def check(reply: Mapping[str, Any]) -> dict[str, Any]:
    """`reply` (the schema's shape) as the digest's plain fields plus
    `claims` (each `{field, text, cites}`, a person's with `name`) and
    `overheard` (each `{text, cites}`): the overheard section is read ONLY
    from its own field (1). BRIEF 974: nothing is dropped for its length; a
    text that reached its guard is kept cut at a sentence or word end and
    counted in `texts_cut`. `dropped`/`dropped_claims` stay (empty) for the
    shape the digest row and 952's dry run read."""
    reply = reply if isinstance(reply, Mapping) else {}
    claims: list[dict[str, Any]] = []
    overheard: list[dict[str, Any]] = []
    cut = 0

    def kept(item: Any, key: str, asked: int) -> str:
        nonlocal cut
        text, was_cut = _kept(item, key, asked)
        cut += int(was_cut and bool(text))
        return text

    def add(field: str, item: Any) -> None:
        text = kept(item, "text", BOUNDS[field])
        if not text:
            return
        if not any(c["field"] == field and c["text"] == text for c in claims):
            claims.append({"field": field, "text": text, "cites": _cites_of(item.get("cites"))})

    for field in ("day_summary", "emotional_texture"):
        add(field, reply.get(field))
    for field in LIST_FIELDS:
        for item in _items(reply.get(field))[:LIST_MAX[field]]:
            add(field, item)
    for item in _items(reply.get("people"))[:LIST_MAX["people"]]:
        name = kept(item, "name", NAME_CHARS)
        if not name:
            continue
        note = kept(item, "note", CLAIM_CHARS)
        claims.append({"field": "people", "name": name, "text": note or name,
                       "cites": _cites_of(item.get("cites"))})
    for item in _items(reply.get(OVERHEARD_FIELD))[:LIST_MAX[OVERHEARD_FIELD]]:
        text = kept(item, "text", OVERHEARD_CHARS)
        if not text:
            continue
        overheard.append({"text": text, "cites": _cites_of(item.get("cites"))})
    out: dict[str, Any] = fields_of(claims)
    out["claims"] = claims
    out[OVERHEARD_FIELD] = overheard
    out["dropped"] = {}
    out["dropped_claims"] = []
    out["texts_cut"] = cut
    return out


def join_messages(parts: Sequence[Mapping[str, Any]], labels: Sequence[str] = (),
                  persona: str = "") -> list[dict[str, str]]:
    """(3) The one final call: the parts' items, by field, in the day's
    order. Only these items are its sources."""
    body: list[str] = []
    for n, part in enumerate(parts, 1):
        label = labels[n - 1] if n - 1 < len(labels) and labels[n - 1] else f"part {n}"
        body += [f"## Part {n}: {label}"]
        for claim in part.get("claims") or ():
            who = f" {claim['name']}:" if claim.get("name") else ""
            body.append(f"- {claim['field']}:{who} [{', '.join(claim.get('cites') or ())}] "
                        f"{claim['text']}")
        for item in part.get(OVERHEARD_FIELD) or ():
            body.append(f"- overheard: [{', '.join(item.get('cites') or ())}] {item['text']}")
        body.append("")
    system = JOIN_SYSTEM + ("" if not persona else f"\n({persona}: write plainly.)")
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(body)}]


def day_line(rows: Mapping[str, Mapping[str, Any]]) -> dict[str, Any] | None:
    """(2) The day's one counted sentence, from the rows, in code: how many
    lines of his were said to it and how many lines of the room were only
    overheard. Cites his first lines. None when he said nothing to it."""
    his = [t for t, r in rows.items() if r.get("kind") == KIND_HIS]
    heard = sum(1 for r in rows.values() if r.get("kind") == KIND_OVERHEARD)
    if not his:
        return None
    text = f"He said {len(his)} thing{'s' if len(his) != 1 else ''} to me today"
    if heard:
        text += (f"; {heard} line{'s' if heard != 1 else ''} of talk in the room"
                 f" {'were' if heard != 1 else 'was'} not said to me")
    return {"field": "day_summary", "text": text + ".", "cites": his[:CITES_MAX]}


def with_day_line(checked: dict[str, Any],
                  rows: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The counted sentence first in `day_summary`, its claim beside it."""
    line = day_line(rows)
    if line is None:
        return checked
    rest = str(checked.get("day_summary") or "")
    checked["day_summary"] = f"{line['text']} {rest}".strip()
    checked["claims"] = [line, *(checked.get("claims") or ())]
    return checked


__all__ = [
    "BOUNDS", "CITE_RULES", "CUT_MARK", "DIGEST_MAX_TOKENS", "DIGEST_SCHEMA", "DROP_CUT",
    "GUARD", "KIND_HIS", "KIND_MINE", "KIND_OVERHEARD", "KIND_SAID", "KIND_THOUGHT",
    "SIZES_RULE", "check", "day_line", "fields_of", "guard_of", "join_messages", "row_info",
    "tokens_in", "with_day_line",
]
