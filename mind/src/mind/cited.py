"""BRIEF 952 (decision 375: what was not said to it is not its conversation):
THE DAY'S SUMMARIES SAY ONLY WHAT THEIR ROWS SHOW.

The comprehend digest is written as CLAIMS, each citing the tokens of the
rows it rests on (`[t123]` a `turns` row, `[m45]` a kept mull row of the
inner life); this module is the check, in code, of every reply:

(a) a cite counts only when the call WAS GIVEN that token; a claim left with
    no cite is dropped. A claim about HIM must cite at least one turn of his
    ADDRESSED to the robot, else it is dropped. A person entry stands only on
    a turn of his, or on that person's own words to it.
(b) OVERHEARD talk is its own short section (`overheard`), citing overheard
    rows only. A cite of an overheard row anywhere else is struck, so a name
    heard only in the room is never made a person of his, and nothing he did
    not say to it is told as said or as his.
(c) a day asked in parts is joined by ONE final call over the parts' cited
    claims (`join_messages`), checked the same way, so two parts cannot both
    stand ("silent" and "playful" of one day).

952's REWORK (the first bar: 60% supported, 33% distorted, mostly a claim
adding a named fact its cites do not hold):

(1) THE SECOND READ: after the write, each standing claim goes with the full
    text of the rows it cites (speaker, local time, said to it / overheard)
    to a second call (`read_messages`, `READ_SCHEMA`, batched `READ_BATCH` a
    call), whose verdict per claim is "all" (kept), "says_more" (its text is
    replaced by the claim cut back to what the rows state) or "not_there"
    (dropped); `apply_reads`. A claim the read gives no verdict is dropped.
(2) an item cites every row it draws on (`CITES_MAX` 8) and says only what
    they say.
(3) NO CUT-OFF TEXT: a text that reaches its length bound was cut by the
    bound and is dropped, never stored cut (`DROP_CUT`); the bounds are sized
    so a whole sentence fits.
(4) the second read sees each row's speaker; a line from "someone" given to
    him says more.
(5) WHO A CLAIM IS ABOUT is its own field, `about` ("him", "me", a person
    shown in that call, or "nobody"), the writer's answer; the about-him rule
    reads only that field (a person entry's: its name).

Pure: no store, no model. `becoming` renders the rows and asks the calls.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import HIS_NAME, slug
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

#: The bounds (942r: every structured cap from its schema's bounds). 952r
#: (3): sized so a whole sentence fits; a text that reaches its bound is
#: dropped as cut, never stored cut.
CLAIM_CHARS = 240
SUMMARY_CHARS = 400
TEXTURE_CHARS = 120
SUBJECT_CHARS = 60
NAME_CHARS = 40
OVERHEARD_CHARS = 200
TOKEN_CHARS = 10
#: 952r (2): an item cites every row it draws on.
CITES_MAX = 8
LIST_MAX = {"events": 8, "people": 4, "themes": 3, "reactions": 3, "questions": 3,
            "intentions": 3, "subjects": 4, "overheard": 3}

#: The fields whose items are short claims; `people` and the two strings
#: are their own shapes.
LIST_FIELDS = ("events", "themes", "reactions", "questions", "intentions", "subjects")
OVERHEARD_FIELD = "overheard"
#: Each field's length bound: a text that reaches it was cut.
BOUNDS: dict[str, int] = {"day_summary": SUMMARY_CHARS, "emotional_texture": TEXTURE_CHARS,
                          "subjects": SUBJECT_CHARS, "people": CLAIM_CHARS,
                          OVERHEARD_FIELD: OVERHEARD_CHARS,
                          **{f: CLAIM_CHARS for f in LIST_FIELDS if f != "subjects"}}

#: 952r (5): who a claim is about, the writer's own answer.
ABOUT_HIM = "him"
ABOUT_ME = "me"
ABOUT_NOBODY = "nobody"


def _cites() -> dict[str, Any]:
    return {"type": "array", "maxItems": CITES_MAX,
            "items": {"type": "string", "maxLength": TOKEN_CHARS}}


def _claim(chars: int) -> dict[str, Any]:
    #: 952r (5): `about` is one answer of the writer's (him / me / a person
    #: shown / nobody); the about-him rule reads only it.
    return {"type": "object", "additionalProperties": False,
            "properties": {"text": {"type": "string", "maxLength": chars},
                           "cites": _cites(),
                           "about": {"type": "string", "maxLength": NAME_CHARS}},
            "required": ["text", "cites", "about"]}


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
    "Each item is ONE fact. It cites in `cites` EVERY row it draws on, by the"
    f" tokens shown (\"t123\", \"m45\"), at most {CITES_MAX}. An item with no shown"
    " token is thrown away. Yesterday, the roster and the story carry no tokens:"
    " they are never a source.",
    "An item says only what its cited rows say: no name, place, reason, plan or"
    " feeling those rows do not state. Each item is checked against its rows"
    " afterwards, and what they do not state is cut.",
    "Each item says in `about` who it is about: \"him\" (Ryan), \"me\" (you), one"
    " name from 'People in these rows', or \"nobody\". Anything about him (what he"
    " said, did, wants or feels) is about \"him\" and cites a line of his said to"
    " you. A line from \"someone\" is an unknown speaker's, never his.",
    "Lines under 'Overheard in the room' were not said to you: they go only in"
    " `overheard`, a few short items citing them, and never in people, the"
    " feel, intentions or anything said of him. A name heard only there is not"
    " a person of his.",
    "Write each item as a whole sentence well inside its length; an item cut"
    " off at its length is thrown away.",
    "The day is what was said to you and what you did and thought; when he said"
    " only a few things to you, say so.",
)

JOIN_SYSTEM = (
    "You are the robot, writing down what today was, once. Below are the items"
    " written about each part of the day, each with the tokens of the rows it"
    " rests on. Write the one account of the whole day as bare JSON with the same"
    " keys. Every item cites tokens shown below and nothing else; keep only what"
    " those items say, each item one fact citing every row it draws on, and its"
    " `about` as the parts gave it (\"him\", \"me\", a name, or \"nobody\")."
    " Where the parts disagree (one part quiet, another lively), write one"
    " account that holds both in the day's order; never two verdicts side by"
    " side. Overheard items stay in `overheard` only. Write each item as a whole"
    " sentence well inside its length."
)

#: Why a claim fell, as the dry run lists it.
DROP_UNCITED = "uncited"
DROP_NOT_SHOWN = "cite not shown"
DROP_OVERHEARD = "overheard only, outside the overheard section"
DROP_NOT_HIS = "about him without his turn"
DROP_NO_GROUND = "person without ground"
#: 952r (3).
DROP_CUT = "reached its length bound (cut)"
#: 952r (1).
DROP_NOT_THERE = "second read: not in its rows"
DROP_UNREAD = "second read: no verdict"

# ---------------------------------------------------------------- 952r (1)

#: Claims a second-read call is given (the cost held per call).
READ_BATCH = 10
VERDICT_ALL = "all"
VERDICT_MORE = "says_more"
VERDICT_NONE = "not_there"
VERDICTS = (VERDICT_ALL, VERDICT_MORE, VERDICT_NONE)

READ_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"verdicts": {"type": "array", "maxItems": READ_BATCH, "items": {
        "type": "object", "additionalProperties": False,
        "properties": {"n": {"type": "integer", "minimum": 1, "maximum": READ_BATCH},
                       "verdict": {"type": "string", "enum": list(VERDICTS)},
                       "text": {"type": "string", "maxLength": SUMMARY_CHARS}},
        "required": ["n", "verdict", "text"]}}},
    "required": ["verdicts"],
}

#: The second read's first words (a test's double knows the call by them).
READ_HEAD = "You check claims against the rows they cite."


def read_system(his_name: str = HIS_NAME) -> str:
    """The second read's instruction. (4): the speaker label is the row's."""
    return (
        f"{READ_HEAD} Each numbered claim below is shown with the whole text of"
        " every row it cites: when (local time), who spoke, and what the row is"
        " (said to me, my own reply, my own thought said to no one, or overheard"
        " in the room and not said to me). Answer every claim by its number with"
        " one verdict:\n"
        f"- \"{VERDICT_ALL}\": the cited rows state all of it.\n"
        f"- \"{VERDICT_MORE}\": the claim says more than the rows state (a name,"
        " place, reason, plan, feeling or speaker the rows do not hold). Its"
        " `text` is the claim cut back to only what the rows state, one whole"
        " sentence in the claim's own voice; empty if nothing is left.\n"
        f"- \"{VERDICT_NONE}\": the rows do not state it.\n"
        f"Other verdicts leave `text` empty. \"him\" and \"he\" are {his_name}. A row"
        " whose speaker is \"someone\" was said by a speaker not known: a claim"
        f" that gives those words, or what they tell, to {his_name} (or to \"he\")"
        " says more. A row overheard in the room was not said to me: a claim that"
        " tells it as said to me, or as his, says more. Judge only by the rows"
        " shown under each claim; nothing else is a source."
    )


_WHAT = {KIND_HIS: "said to me", KIND_SAID: "said to me", KIND_MINE: "my own reply",
         KIND_THOUGHT: "my own thought, said to no one",
         KIND_OVERHEARD: "overheard in the room, not said to me"}


def read_row(tok: str, row: Mapping[str, Any]) -> str:
    """One cited row as the second read sees it: whole, its speaker and time."""
    what = _WHAT.get(str(row.get("kind") or ""), "a row")
    text = " ".join(str(row.get("text") or "").split())
    return f"[{tok}] {row.get('at') or '--'} | {row.get('who') or '?'} | {what}: {text}"


def readable(checked: Mapping[str, Any]) -> list[tuple[str, int, Mapping[str, Any]]]:
    """Every standing claim and overheard item, `(section, index, item)`."""
    return [*(("claims", i, c) for i, c in enumerate(checked.get("claims") or ())),
            *((OVERHEARD_FIELD, i, o)
              for i, o in enumerate(checked.get(OVERHEARD_FIELD) or ()))]


def read_batches(checked: Mapping[str, Any]) -> list[list[tuple[str, int, Mapping[str, Any]]]]:
    items = readable(checked)
    return [items[i:i + READ_BATCH] for i in range(0, len(items), READ_BATCH)]


def read_messages(batch: Sequence[tuple[str, int, Mapping[str, Any]]],
                  rows: Mapping[str, Mapping[str, Any]],
                  his_name: str = HIS_NAME) -> list[dict[str, str]]:
    """One second-read call: each claim with the whole rows it cites."""
    body: list[str] = []
    for n, (section, _i, item) in enumerate(batch, 1):
        field = OVERHEARD_FIELD if section == OVERHEARD_FIELD else str(item.get("field"))
        head = field
        if item.get("name"):
            head += f": {item['name']}"
        if item.get("about"):
            head += f"; about: {item['about']}"
        body.append(f"Claim {n} ({head}): {item.get('text')}")
        for tok in item.get("cites") or ():
            body.append("  " + read_row(tok, rows.get(tok) or {}))
        body.append("")
    return [{"role": "system", "content": read_system(his_name)},
            {"role": "user", "content": "\n".join(body).strip()}]


def verdicts_of(payload: Any, batch: Sequence[tuple[str, int, Mapping[str, Any]]]
                ) -> dict[tuple[str, int], tuple[str, str]]:
    """`{(section, index): (verdict, text)}`, the first verdict per number."""
    out: dict[tuple[str, int], tuple[str, str]] = {}
    items = payload.get("verdicts") if isinstance(payload, Mapping) else None
    for v in items if isinstance(items, list) else ():
        if not isinstance(v, Mapping) or v.get("verdict") not in VERDICTS:
            continue
        try:
            n = int(v.get("n"))
        except (TypeError, ValueError):
            continue
        if not 1 <= n <= len(batch):
            continue
        section, i, _item = batch[n - 1]
        #: The text as written: its length against the bound is (3)'s test.
        out.setdefault((section, i), (str(v["verdict"]), str(v.get("text") or "")))
    return out


def bound_of(section: str, item: Mapping[str, Any]) -> int:
    field = OVERHEARD_FIELD if section == OVERHEARD_FIELD else str(item.get("field"))
    return BOUNDS.get(field, CLAIM_CHARS)


def apply_reads(checked: Mapping[str, Any],
                verdicts: Mapping[tuple[str, int], tuple[str, str]]) -> dict[str, Any]:
    """The second read applied: "all" kept, "says_more" its cut-back text in
    place (dropped when nothing is left or the text reached its bound),
    "not_there" and no verdict dropped. The plain fields are rebuilt from the
    claims left. `read` counts the verdicts; `dropped`/`dropped_claims` the
    falls, as the Checker's; `cut_back` each replaced text, before and after."""
    tally = {VERDICT_ALL: 0, VERDICT_MORE: 0, VERDICT_NONE: 0, "unread": 0}
    dropped: dict[str, int] = {}
    dropped_claims: list[dict[str, Any]] = []
    cut_back: list[dict[str, Any]] = []
    kept: dict[str, list[dict[str, Any]]] = {"claims": [], OVERHEARD_FIELD: []}

    def drop(why: str, section: str, item: Mapping[str, Any]) -> None:
        dropped[why] = dropped.get(why, 0) + 1
        row = {"field": OVERHEARD_FIELD if section == OVERHEARD_FIELD else item.get("field"),
               "text": item.get("text"), "reason": why,
               "cites_given": list(item.get("cites") or ())}
        if item.get("name"):
            row["name"] = item["name"]
        dropped_claims.append(row)

    for section, i, item in readable(checked):
        got = verdicts.get((section, i))
        if got is None:
            tally["unread"] += 1
            drop(DROP_UNREAD, section, item)
            continue
        verdict, written = got
        text = " ".join(written.split())
        tally[verdict] += 1
        if verdict == VERDICT_NONE:
            drop(DROP_NOT_THERE, section, item)
            continue
        if verdict == VERDICT_MORE:
            if not text:
                drop(DROP_NOT_THERE, section, item)
                continue
            if len(written) >= bound_of(section, item):
                drop(DROP_CUT, section, {**item, "text": text})
                continue
            cut_back.append({"field": item.get("field") or OVERHEARD_FIELD,
                             "before": item.get("text"), "after": text})
            kept[section].append({**item, "text": text})
            continue
        kept[section].append(dict(item))
    out = dict(checked)
    out.update(fields_of(kept["claims"]))
    out["claims"] = kept["claims"]
    out[OVERHEARD_FIELD] = kept[OVERHEARD_FIELD]
    out["read"] = tally
    out["dropped"] = dropped
    out["dropped_claims"] = dropped_claims
    out["cut_back"] = cut_back
    return out


# ------------------------------------------------------------- the checker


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


def about_him(about: Any, his_name: str = HIS_NAME) -> bool:
    """952r (5): is a claim about him, read ONLY from its `about` answer
    ("him", or his name; a person entry's name). Never its text, never a
    word list (decision 371)."""
    return slug(str(about or "")) in {ABOUT_HIM, "he", "his", slug(his_name)}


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


def _about(item: Any) -> str:
    value = item.get("about") if isinstance(item, Mapping) else None
    return " ".join(str(value).split()) if isinstance(value, str) else ""


def _text(item: Any, key: str = "text") -> str:
    if isinstance(item, Mapping):
        return " ".join(str(item.get(key) or "").split())
    return ""


def _reached(item: Any, key: str, bound: int) -> bool:
    """952r (3): the text as written reached its bound, so the bound cut it."""
    return isinstance(item, Mapping) and len(str(item.get(key) or "")) >= bound


def _items(value: Any) -> list[Any]:
    if isinstance(value, Mapping):
        return [value]
    return list(value) if isinstance(value, list) else []


def fields_of(claims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The digest's plain fields, from its standing claims."""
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
              about: str = "", cut: bool = False) -> list[str] | None:
        """The claim's cites when it stands, else None (counted by why).
        `cut`: its text (or name) as written reached its bound: dropped."""
        if not text:
            return None

        def drop(why: str) -> None:
            self._drop(why, field, text, raw, name)

        if cut:
            drop(DROP_CUT)
            return None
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
            if about_him(name, self.his_name) and not his:
                drop(DROP_NOT_HIS)
                return None
            if not his and not own:
                drop(DROP_NO_GROUND)
                return None
            return cites
        #: 952r (5): the rule reads only the claim's `about`.
        if about_him(about, self.his_name) and not his:
            drop(DROP_NOT_HIS)
            return None
        return cites

    def check(self, reply: Mapping[str, Any]) -> dict[str, Any]:
        """`reply` (the schema's shape) as the digest's plain fields plus
        `claims` (each `{field, text, cites, about?}`) and `overheard`, every
        rule applied; `dropped` counts what fell and why."""
        reply = reply if isinstance(reply, Mapping) else {}
        claims: list[dict[str, Any]] = []

        def add(field: str, item: Any, chars: int) -> None:
            text, about = _text(item), _about(item)
            cites = self.claim(field, text, item.get("cites") if isinstance(
                item, Mapping) else None, about=about, cut=_reached(item, "text", chars))
            if cites and not any(c["field"] == field and c["text"] == text for c in claims):
                claims.append({"field": field, "text": text, "cites": cites,
                               **({"about": about} if about else {})})

        for field in ("day_summary", "emotional_texture"):
            add(field, reply.get(field), BOUNDS[field])
        for field in LIST_FIELDS:
            for item in _items(reply.get(field))[:LIST_MAX[field]]:
                add(field, item, BOUNDS[field])
        for item in _items(reply.get("people"))[:LIST_MAX["people"]]:
            name, note = _text(item, "name"), _text(item, "note")
            if not name:
                continue
            cites = self.claim("people", note or name, item.get("cites"), name=name,
                               cut=_reached(item, "note", CLAIM_CHARS)
                               or _reached(item, "name", NAME_CHARS))
            if cites:
                claims.append({"field": "people", "name": name, "text": note or name,
                               "cites": cites})
        overheard: list[dict[str, Any]] = []
        for item in _items(reply.get(OVERHEARD_FIELD))[:LIST_MAX[OVERHEARD_FIELD]]:
            text = _text(item)
            cites = self.claim(OVERHEARD_FIELD, text, item.get("cites")
                               if isinstance(item, Mapping) else None,
                               cut=_reached(item, "text", OVERHEARD_CHARS))
            if cites:
                overheard.append({"text": text, "cites": cites})
        out: dict[str, Any] = fields_of(claims)
        out["claims"] = claims
        out[OVERHEARD_FIELD] = overheard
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
            about = f" (about: {claim['about']})" if claim.get("about") else ""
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
    return {"field": "day_summary", "text": text + ".", "cites": his[:CITES_MAX],
            "about": ABOUT_HIM}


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
    "ABOUT_HIM", "CITE_RULES", "DIGEST_MAX_TOKENS", "DIGEST_SCHEMA", "KIND_HIS",
    "KIND_MINE", "KIND_OVERHEARD", "KIND_SAID", "KIND_THOUGHT", "READ_BATCH",
    "READ_HEAD", "READ_SCHEMA", "Checker", "about_him", "apply_reads", "check",
    "claim_tokens", "day_line", "fields_of", "join_messages", "read_batches",
    "read_messages", "readable", "row_info", "tokens_in", "verdicts_of", "with_day_line",
]
