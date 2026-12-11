"""BRIEF 952 (decision 375: what was not said to it is not its conversation):
THE DAY'S SUMMARIES SAY ONLY WHAT THEIR ROWS SHOW.

The comprehend digest is written as CLAIMS, each citing the tokens of the
rows it rests on (`[t123]` a `turns` row, `[m45]` a kept mull row of the
inner life); this module is the check, in code, of every reply:

(a) a cite counts only when the call WAS GIVEN that token; a claim left with
    no cite is dropped. A claim about HIM (his name or he/him/his in it, every
    `subjects` item, a person entry naming him) must cite at least one turn
    of his ADDRESSED to the robot, else it is dropped. A person entry stands
    only on a turn of his, or on that person's own words to it.
(b) OVERHEARD talk is its own short section (`overheard`), citing overheard
    rows only. A cite of an overheard row anywhere else is struck, so a name
    heard only in the room is never made a person of his, and nothing he did
    not say to it is told as said or as his.
(c) a day asked in parts is joined by ONE final call over the parts' cited
    claims (`join_messages`), checked the same way, so two parts cannot both
    stand ("silent" and "playful" of one day).

Pure: no store, no model. `becoming` renders the rows and asks the calls.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import HIS_NAME, slug, truncate
from .position import REPLY_INDENT, cap_of

#: The row kinds a token can stand for.
KIND_HIS = "his"            # a user turn of his, addressed to it
KIND_SAID = "said"          # a user turn addressed to it by someone else, or unknown
KIND_MINE = "mine"          # its own reply
KIND_THOUGHT = "thought"    # a kept line of its inner life
KIND_OVERHEARD = "overheard"  # talk in the room, not said to it
ADDRESSED = frozenset({KIND_HIS, KIND_SAID, KIND_MINE, KIND_THOUGHT})

#: The token a row is shown and cited by.
TURN_TOKEN = "t"
MULL_TOKEN = "m"
TOKEN_RE = re.compile(r"(?<![a-z0-9])([tm]\d{1,9})(?![0-9])")

#: The bounds (942r: every structured cap from its schema's bounds).
CLAIM_CHARS = 160
SUMMARY_CHARS = 320
TEXTURE_CHARS = 60
SUBJECT_CHARS = 40
NAME_CHARS = 40
OVERHEARD_CHARS = 140
TOKEN_CHARS = 10
CITES_MAX = 3
SUBJECTS_MAX = 3
LIST_MAX = {"events": 8, "people": 4, "themes": 3, "reactions": 3, "questions": 3,
            "intentions": 3, "subjects": 4, "overheard": 3}

#: The fields whose items are short claims; `people` and the two strings
#: are their own shapes.
LIST_FIELDS = ("events", "themes", "reactions", "questions", "intentions", "subjects")
#: Every item here is about him by its meaning (471: things in HIS turns).
HIS_FIELDS = frozenset({"subjects"})
OVERHEARD_FIELD = "overheard"


def _cites() -> dict[str, Any]:
    return {"type": "array", "maxItems": CITES_MAX,
            "items": {"type": "string", "maxLength": TOKEN_CHARS}}


def _claim(chars: int) -> dict[str, Any]:
    #: Planning (952, decision 371): who a claim is about is the call's own
    #: answer (`subjects`, from the people it was shown), never a word list.
    return {"type": "object", "additionalProperties": False,
            "properties": {"text": {"type": "string", "maxLength": chars},
                           "cites": _cites(),
                           "subjects": {"type": "array", "maxItems": SUBJECTS_MAX,
                                        "items": {"type": "string",
                                                  "maxLength": NAME_CHARS}}},
            "required": ["text", "cites", "subjects"]}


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
            "properties": {"name": {"type": "string", "maxLength": NAME_CHARS},
                           "note": {"type": "string", "maxLength": CLAIM_CHARS},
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

#: BRIEF 952: the comprehend call's and the join call's cap, from the bounds.
DIGEST_MAX_TOKENS = cap_of(DIGEST_SCHEMA, indent=REPLY_INDENT)

#: The rules the comprehend prompt carries beside s4.3's (`digest.PROMPT_RULES`).
CITE_RULES: tuple[str, ...] = (
    "Every item cites in `cites` the tokens of the rows it rests on, as shown"
    f" (\"t123\", \"m45\"), at most {CITES_MAX}. An item with no shown token is thrown"
    " away. Yesterday, the roster and the story carry no tokens: they are never"
    " a source.",
    "Each item names in `subjects` who it is about, from 'People in these rows'"
    " (empty when it is about no one). Write only what the cited rows say."
    " Anything about him (what he said, did, wants or feels) cites a line of his"
    " said to you; a line of someone else, or of someone not named, is never his.",
    "Lines under 'Overheard in the room' were not said to you: they go only in"
    " `overheard`, a few short items citing them, and never in people, the"
    " feel, intentions or anything said of him. A name heard only there is not"
    " a person of his.",
    "The day is what was said to you and what you did and thought; when he said"
    " only a few things to you, say so.",
)

JOIN_SYSTEM = (
    "You are the robot, writing down what today was, once. Below are the items"
    " written about each part of the day, each with the tokens of the rows it"
    " rests on. Write the one account of the whole day as bare JSON with the same"
    " keys. Every item cites tokens shown below and nothing else; keep only what"
    " those items say. Where the parts disagree (one part quiet, another lively),"
    " write one account that holds both in the day's order; never two verdicts"
    " side by side. Overheard items stay in `overheard` only."
)

#: Why a claim fell, as the dry run lists it.
DROP_UNCITED = "uncited"
DROP_NOT_SHOWN = "cite not shown"
DROP_OVERHEARD = "overheard only, outside the overheard section"
DROP_NOT_HIS = "about him without his turn"
DROP_NO_GROUND = "person without ground"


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


def about_him(subjects: Iterable[Any], text: str = "", his_name: str = HIS_NAME) -> bool:
    """Is a claim about him: the call's own answer (`subjects` names him),
    with his name in the text as the one backstop. Never a pronoun list
    (decision 371): "he" in a claim about Alec is Alec."""
    him = slug(his_name)
    if any(slug(s) == him for s in subjects or ()):
        return True
    return f" {him} " in f" {slug(text)} "


def _cited(raw: Any, given: Iterable[str]) -> list[str]:
    allowed = set(given)
    items = [raw] if isinstance(raw, str) else list(raw or ()) if isinstance(
        raw, Sequence) else []
    out: list[str] = []
    for item in items:
        for tok in tokens_in(str(item)):
            if tok in allowed and tok not in out:
                out.append(tok)
    return out


def _raw_cites(raw: Any) -> list[str]:
    """The cites as the model wrote them, verbatim."""
    if isinstance(raw, str):
        return [raw]
    return [str(c) for c in raw] if isinstance(raw, Sequence) else []


def _subjects(item: Any) -> list[str]:
    value = item.get("subjects") if isinstance(item, Mapping) else None
    return [str(s) for s in value] if isinstance(value, list) else []


def _text(item: Any, key: str = "text") -> str:
    if isinstance(item, Mapping):
        return " ".join(str(item.get(key) or "").split())
    return ""


def _items(value: Any) -> list[Any]:
    if isinstance(value, Mapping):
        return [value]
    return list(value) if isinstance(value, list) else []


class Checker:
    """One reply checked against the rows its call was given."""

    def __init__(self, given: Iterable[str], rows: Mapping[str, Mapping[str, Any]],
                 his_name: str = HIS_NAME) -> None:
        self.given = [t for t in given if t in rows]
        self.rows = rows
        self.his_name = his_name
        self.dropped: dict[str, int] = {}
        #: Each dropped claim, verbatim, with its reason (the dry run lists them).
        self.dropped_claims: list[dict[str, Any]] = []

    def _drop(self, why: str, field: str, text: str, raw: Any, name: str) -> None:
        self.dropped[why] = self.dropped.get(why, 0) + 1
        item: dict[str, Any] = {"field": field, "text": text, "reason": why,
                                "cites_given": _raw_cites(raw)}
        if name:
            item["name"] = name
        self.dropped_claims.append(item)

    def _kind(self, tok: str) -> str:
        return str((self.rows.get(tok) or {}).get("kind") or "")

    def claim(self, field: str, text: str, raw: Any, *, name: str = "",
              subjects: Iterable[Any] = ()) -> list[str] | None:
        """The claim's cites when it stands, else None (counted by why)."""
        if not text:
            return None

        def drop(why: str) -> None:
            self._drop(why, field, text, raw, name)

        named = _raw_cites(raw)
        cites = _cited(raw, self.given)
        if not cites:
            drop(DROP_NOT_SHOWN if any(tokens_in(c) for c in named) else DROP_UNCITED)
            return None
        if field == OVERHEARD_FIELD:
            cites = [t for t in cites if self._kind(t) == KIND_OVERHEARD]
            if not cites:
                drop(DROP_NOT_SHOWN)
                return None
            return cites
        cites = [t for t in cites if self._kind(t) in ADDRESSED]
        if not cites:
            drop(DROP_OVERHEARD)
            return None
        his = [t for t in cites if self._kind(t) == KIND_HIS]
        if field == "people":
            own = [t for t in cites if self._kind(t) == KIND_SAID
                   and slug((self.rows.get(t) or {}).get("who")) == slug(name)]
            if about_him([name, *subjects], "", self.his_name) and not his:
                drop(DROP_NOT_HIS)
                return None
            if not his and not own:
                drop(DROP_NO_GROUND)
                return None
            return cites
        if (field in HIS_FIELDS or about_him(subjects, text, self.his_name)) and not his:
            drop(DROP_NOT_HIS)
            return None
        return cites

    def check(self, reply: Mapping[str, Any]) -> dict[str, Any]:
        """`reply` (the schema's shape) as the digest's plain fields plus
        `claims` (each `{field, text, cites}`) and `overheard`, every rule
        applied; `dropped` counts what fell and why."""
        reply = reply if isinstance(reply, Mapping) else {}
        out: dict[str, Any] = {"claims": [], "overheard": []}
        for field, chars in (("day_summary", SUMMARY_CHARS),
                             ("emotional_texture", TEXTURE_CHARS)):
            item = reply.get(field)
            text = truncate(_text(item), chars)
            about = _subjects(item)
            cites = self.claim(field, text, (item or {}).get("cites")
                               if isinstance(item, Mapping) else None, subjects=about)
            out[field] = text if cites else ""
            if cites:
                out["claims"].append({"field": field, "text": text, "cites": cites,
                                      **({"subjects": about} if about else {})})
        for field in LIST_FIELDS:
            kept: list[str] = []
            for item in _items(reply.get(field))[:LIST_MAX[field]]:
                text = truncate(_text(item), SUBJECT_CHARS if field == "subjects"
                                else CLAIM_CHARS)
                about = _subjects(item)
                cites = self.claim(field, text, item.get("cites")
                                   if isinstance(item, Mapping) else None, subjects=about)
                if cites and text not in kept:
                    kept.append(text)
                    out["claims"].append({"field": field, "text": text, "cites": cites,
                                          **({"subjects": about} if about else {})})
            out[field] = kept
        people: list[dict[str, str]] = []
        for item in _items(reply.get("people"))[:LIST_MAX["people"]]:
            name = truncate(_text(item, "name"), NAME_CHARS)
            note = truncate(_text(item, "note"), CLAIM_CHARS)
            if not name:
                continue
            cites = self.claim("people", note or name, item.get("cites"), name=name)
            if cites:
                people.append({"name": name, "note": note})
                out["claims"].append({"field": "people", "name": name, "text": note or name,
                                      "cites": cites})
        out["people"] = people
        for item in _items(reply.get(OVERHEARD_FIELD))[:LIST_MAX[OVERHEARD_FIELD]]:
            text = truncate(_text(item), OVERHEARD_CHARS)
            cites = self.claim(OVERHEARD_FIELD, text, item.get("cites")
                               if isinstance(item, Mapping) else None)
            if cites:
                out["overheard"].append({"text": text, "cites": cites})
        out["dropped"] = dict(self.dropped)
        out["dropped_claims"] = list(self.dropped_claims)
        return out


def check(reply: Mapping[str, Any], given: Iterable[str],
          rows: Mapping[str, Mapping[str, Any]], his_name: str = HIS_NAME) -> dict[str, Any]:
    """`Checker(given, rows).check(reply)`."""
    return Checker(given, rows, his_name).check(reply)


def claim_tokens(checked: Mapping[str, Any]) -> list[str]:
    """Every token a checked digest's claims and overheard items cite."""
    out: list[str] = []
    for item in [*(checked.get("claims") or ()), *(checked.get(OVERHEARD_FIELD) or ())]:
        for tok in item.get("cites") or ():
            if tok not in out:
                out.append(tok)
    return out


def join_messages(parts: Sequence[Mapping[str, Any]], labels: Sequence[str] = (),
                  persona: str = "") -> list[dict[str, str]]:
    """(c) The one final call: the parts' cited claims, by field, in the
    day's order. Only these claims are its sources."""
    body: list[str] = []
    for n, part in enumerate(parts, 1):
        label = labels[n - 1] if n - 1 < len(labels) and labels[n - 1] else f"part {n}"
        body += [f"## Part {n}: {label}"]
        for claim in part.get("claims") or ():
            who = f" {claim['name']}:" if claim.get("name") else ""
            about = (f" (about: {', '.join(claim['subjects'])})"
                     if claim.get("subjects") else "")
            body.append(f"- {claim['field']}:{who} [{', '.join(claim['cites'])}] "
                        f"{claim['text']}{about}")
        for item in part.get(OVERHEARD_FIELD) or ():
            body.append(f"- overheard: [{', '.join(item['cites'])}] {item['text']}")
        body.append("")
    system = JOIN_SYSTEM + ("" if not persona else f"\n({persona}: write plainly.)")
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(body)}]


def day_line(rows: Mapping[str, Mapping[str, Any]]) -> dict[str, Any] | None:
    """(b) The day's one counted sentence, from the rows, in code: how many
    lines of his were said to it and how many lines of the room were only
    overheard. Cites his first lines. None when he said nothing to it."""
    his = [t for t, r in rows.items() if r.get("kind") == KIND_HIS]
    heard = sum(1 for r in rows.values() if r.get("kind") == KIND_OVERHEARD)
    if not his:
        return None
    text = f"He said {len(his)} thing{'s' if len(his) != 1 else ''} to me today"
    if heard:
        text += (f"; {heard} line{'s' if heard != 1 else ''} of talk in the room"
                 " were not said to me")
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
    "CITE_RULES", "DIGEST_MAX_TOKENS", "DIGEST_SCHEMA", "KIND_HIS", "KIND_MINE",
    "KIND_OVERHEARD", "KIND_SAID", "KIND_THOUGHT", "Checker", "about_him", "check",
    "claim_tokens", "day_line", "join_messages", "row_info", "tokens_in", "with_day_line",
]
