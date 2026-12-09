"""BRIEF 728: IT TELLS WHAT IT HAS. The pieces of an unprompted line's frame that
are read off the item: its FORM and its GROUNDS, each ground worded by its
standing. Design `docs/research/what-it-brings-up-design-2026-12-01.md` 3.2.

Every unprompted line was framed "say the one thing you have been meaning to
say ... this note of your own", in the second person on his session, and the
model turned it onto him. The frame is now the robot telling him something of
its own, in the first person with him in the third, so a sentence the model
echoes is still true; and it says where the thing comes from:

* `told`: "he told me on <day>: “...”" (a turn of his, by its id);
* `found`: "I read (<source>, <day>): ..." (a detail or a finding with a URL);
* `thought`: "my guess, not confirmed: ..." (a detail with any other source,
  a reflection, the night's note);
* `seen`: "the camera's account, it looked like: ..." (a scene event, a
  notice or a reaction's bound event, a close look);
* `overheard`: "I overheard, not said to me, on <day>: “...”" (room speech).

BRIEF 741: the words of each standing are `STANDING_WORDS`, one place, read
by every block a statement about him enters a prompt through (the frame's
grounds and what recall knows, recalled facts, page lines, the "just noticed"
line, the scene on a reply, the thoughts it tells when asked).

THE GROUNDS ARE THE REFS THE ITEM ALREADY CARRIES, read and worded; nothing here
judges anything (no model call, no nearness, no new row). A ref that does not
resolve is left out.

THE FORM, set by code from what the item is: `tell` (no closing question) for a
goal's finding, a topic with a sourced detail, a notice, a reflection and every
other origin that is not a question; `ask` (what it knows, then the one
question) for a row that is a question.

BRIEF 742: LOOK BEFORE ASKING (design 3.7). For an item whose form is `ask`,
the agenda's collect (a worker thread every ten minutes, never the voice path)
reads what it already holds on the subject (`look`): his turns on it on the
live session by the words matcher, the facts in force on it, the told and found
members of its page, its own findings and the day notes. The lines found ride
on the item's row as `knows` with ref and standing (`agenda.KNOWS_FIELD`); with
a told line the form becomes `tell_ask` (it says what he said, then at most one
short question), with only a found line `tell`; and `new` falls by the overlap
(`reach.new_of`). Preparation never closes a question: nothing here writes the
curiosity row. At the act the stored form and `knows` are read off the item's
row (`form_of`, `grounds`), so the gate's tick reads nothing for them.
"""

from __future__ import annotations

import datetime as _dt
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from .common import (
    DEFAULT_TZ,
    StoreLike,
    derived_memo,
    epoch,
    is_his_words,
    row_memo,
    rows_by_id,
    truncate,
)

TELL = "tell"
TELL_ASK = "tell_ask"
ASK = "ask"
#: The forms code produces. BRIEF 742: `TELL_ASK` once `knows` holds his line.
FORMS: tuple[str, ...] = (TELL, TELL_ASK, ASK)

#: The standings (`pages.STANDINGS`' words), and the robot's own past line.
TOLD = "told"
FOUND = "found"
SEEN = "seen"
THOUGHT = "thought"
SAID = "said"
#: A fact it keeps (a `remember_fact` row recall returned), its own words.
KEPT = "kept"
#: BRIEF 733 (A): room speech that held the phrase a question turns on: who
#: said it is not known, so it is worded as heard in the room, with its day.
OVERHEARD = "overheard"
#: BRIEF 741: EACH STANDING IN WORDS (his ruling, 2026-12-02: "explicitely
#: label things as a hypothesis but not confirmed"). `heard` is `pages.HEARD`,
#: the fact's spelling of `OVERHEARD`.
HEARD = "heard"
STANDING_WORDS: dict[str, str] = {
    TOLD: "he told me",
    FOUND: "I read",
    SEEN: "the camera's account, it looked like",
    OVERHEARD: "I overheard, not said to me",
    HEARD: "I overheard, not said to me",
    THOUGHT: "my guess, not confirmed",
}
#: The robot's own past line: what it said then, its words, never his.
SAID_MARK = "(my words, not his)"
#: The standings a statement of fact about him may rest on (741 (3)).
FACT_STANDINGS: frozenset[str] = frozenset({TOLD, FOUND})
#: The standings that place an item for him: a ground of his (told, or heard
#: in the room) or a source (read, seen, a fact it keeps). An ask with none of
#: these, whose own findings are only that it could not settle it, is a riddle.
PLACING: frozenset[str] = frozenset({TOLD, OVERHEARD, FOUND, SEEN, KEPT})

#: BRIEF 733 (A): THE RESOLVER'S OWN VERDICT THAT NOTHING SETTLES IT. Live
#: 12-01: "Both readings are still unsupported and I now know why I cannot
#: settle it" (8031888) and "Neither candidate I was handed holds up" (8065145)
#: were kept as DETAILS of the question and led its note at the raise
#: (12-02 15:11:09Z, `social.act` 8252070). A detail that says this is not a
#: finding: it is never told, and it never places the item.
_UNRESOLVED = re.compile(
    r"\b(?:neither\s+(?:candidate|reading|option)s?\b[^.]*\bholds?\s+up"
    r"|(?:still|remain|remains)\s+unsupported"
    r"|can(?:not|'t|\u2019t)\s+(?:settle|place|land|pin\s+down)\s+(?:it|this|that)"
    r"|(?:turned\s+up|found)\s+nothing\b[^.]*\b(?:and|so)\s+i\s+(?:still|cannot|can't)"
    r"|still\s+has\s+no\s+reading|no\s+reading\s+holds)", re.I)
#: A phrase a question quotes ("designed for C"), at least two words.
_QUOTED = re.compile(r"[\"\u201c]([^\"\u201c\u201d]{3,80})[\"\u201d]")
#: The live session and the channels a quoted phrase is looked for on: his
#: own, and room speech (`recount.LIVE_SESSION`; `turns.source`).
PHRASE_SESSION = "reachy"
PHRASE_SOURCES: tuple[str, ...] = ("voice", "web", "overheard")
#: One phrase's search reads at most this many rows of `turns_fts`.
PHRASE_ROWS = 50

#: The origins whose item is a question for him (`agenda.ASKED_ORIGIN`).
#: BRIEF 730 (3): and a follow-up, an ask that says what it knows first.
ASK_ORIGINS: frozenset[str] = frozenset({"curiosity", "followup"})
#: The origins whose row is a topic: asked when it is a question with no
#: sourced detail, told otherwise.
TOPIC_ORIGINS: frozenset[str] = frozenset({"topic"})

#: The origins whose one ground is the scene event they are bound to.
BOUND_ORIGINS: frozenset[str] = frozenset({"notice", "reaction"})

#: How long a ground's text may be in the frame, and how many grounds.
GROUND_CHARS = 200
GROUNDS_MAX = 3
#: BRIEF 730: a follow-up's grounds: every quoted turn (the night's call cites
#: a few) and its why-it-matters line.
FOLLOWUP_GROUNDS_MAX = 8
#: How many lines recall may give the frame (design 3.1's `knows`, up to 4).
KNOWS_MAX = 4
#: A recalled row of its own (not a turn, not a fact) shorter than this is a
#: label, not a line it knows.
KNOWS_MIN_WORDS = 4

_URL = re.compile(r"https?://\S+", re.I)
#: `worth._SEEN_SOURCE`, the one spelling of a camera's source, read there.
_TURN_REF = re.compile(r"\bt(\d+)\b")
_QUESTION = ("question",)


@dataclass(frozen=True)
class Ground:
    """One thing a line rests on: its standing, its words, when, and where."""

    standing: str
    text: str
    at: float | None = None
    source: str = ""
    ref: str = ""


def day_words(at: float | None, tz: str = DEFAULT_TZ) -> str:
    """`Monday 30 November` in the robot's zone, or "" with no stamp."""
    if at is None:
        return ""
    try:
        when = _dt.datetime.fromtimestamp(float(at), ZoneInfo(tz))
    except (OverflowError, OSError, ValueError):
        return ""
    return f"{when:%A} {when.day} {when:%B}"


def source_label(source: str) -> str:
    """A source as the frame names it: a URL's host, else its own words."""
    text = str(source or "").strip()
    found = _URL.search(text)
    if found:
        host = urlparse(found.group(0)).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    return truncate(text, 60)


def source_standing(source: str) -> str:
    """A detail's or a finding's standing by its source: a URL is `found`, the
    camera's words (`worth._SEEN_SOURCE`) are `seen`, anything else `thought`.
    PURE."""
    from .worth import _SEEN_SOURCE

    text = str(source or "")
    if _URL.search(text):
        return FOUND
    if re.search(_SEEN_SOURCE, text.lower()):
        return SEEN
    return THOUGHT


def ground_line(g: Ground, tz: str = DEFAULT_TZ) -> str:
    """One ground in the words of its standing (`STANDING_WORDS`)."""
    text = truncate(" ".join(str(g.text or "").split()), GROUND_CHARS)
    day = day_words(g.at, tz)
    if g.standing == TOLD:
        return f"he told me on {day}: “{text}”" if day else f"he told me: “{text}”"
    if g.standing == SAID:
        #: BRIEF 741: 50618 read "I said to him on Friday: “Two mics tested
        #: in a row”" as what he did; its own words then are not his.
        return (f"I said to him on {day} {SAID_MARK}: “{text}”" if day
                else f"I said to him {SAID_MARK}: “{text}”")
    if g.standing == FOUND:
        where = ", ".join(x for x in (source_label(g.source), day) if x)
        return f"I read ({where}): {text}" if where else f"I read: {text}"
    if g.standing == SEEN:
        return f"{STANDING_WORDS[SEEN]}: {text}"
    if g.standing == KEPT:
        return f"a fact I keep: {text}"
    if g.standing in (OVERHEARD, HEARD):
        words = STANDING_WORDS[OVERHEARD]
        return f"{words}, on {day}: “{text}”" if day else f"{words}: “{text}”"
    words = STANDING_WORDS[THOUGHT]
    return f"{words}: {text}" if text else f"{words}."


def standing_of_line(line: str) -> str:
    """BRIEF 741: a ground line's standing, read back off its own words (the
    frame hands l4 lines, not grounds). "" for a line of no known shape. Pure."""
    text = str(line or "")
    if text.startswith("he told me"):
        return TOLD
    if text.startswith("I read"):
        return FOUND
    if text.startswith("I said to him"):
        return SAID
    if text.startswith("a fact I keep"):
        return KEPT
    for standing in (SEEN, OVERHEARD, THOUGHT):
        if text.startswith(STANDING_WORDS[standing]):
            return standing
    return ""


def ground_lines(grounds: Iterable[Ground], tz: str = DEFAULT_TZ) -> list[str]:
    """Each ground's line, first-seen order, none twice."""
    out: list[str] = []
    for g in grounds:
        line = ground_line(g, tz)
        if line not in out:
            out.append(line)
    return out


def detail_ground(detail: Mapping[str, Any]) -> Ground:
    """A curiosity row's detail (`{"text", "source", "ts"}`) as a ground."""
    source = str(detail.get("source") or "")
    return Ground(standing=source_standing(source), text=str(detail.get("text") or ""),
                  at=epoch(detail.get("ts")), source=source)


# --------------------------------------------------------------- reads


def _state(store: StoreLike, key: str) -> dict[str, Any] | None:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - an unread row is no ground
        return None
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, Mapping) else None


def his_turn(store: StoreLike, turn_id: Any) -> Ground | None:
    """A turn of HIS by its id, as a `told` ground; None for any other row."""
    try:
        rows = store.query("turns", where={"id": int(turn_id)}, limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is no ground
        return None
    row = rows[0] if rows else None
    if not isinstance(row, Mapping) or not is_his_words(row):
        return None
    text = str(row.get("text") or "").strip()
    if not text:
        return None
    return Ground(standing=TOLD, text=text, at=epoch(row.get("ts")), ref=f"turn:{turn_id}")


def own_turn(store: StoreLike, turn_id: Any) -> Ground | None:
    """BRIEF 755 (b): a turn of the ROBOT's by its id, as a `said` ground (a
    lookup it promised in a talk); None for any other row."""
    try:
        rows = store.query("turns", where={"id": int(turn_id)}, limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is no ground
        return None
    row = rows[0] if rows else None
    if not isinstance(row, Mapping) or str(row.get("role") or "") != "assistant":
        return None
    text = str(row.get("text") or "").strip()
    if not text:
        return None
    return Ground(standing=SAID, text=text, at=epoch(row.get("ts")), ref=f"turn:{turn_id}")


def heard_turn(store: StoreLike, turn_id: Any) -> Ground | None:
    """BRIEF 741 (4): room speech by its id, as an `overheard` ground; None
    for any other row."""
    try:
        rows = store.query("turns", where={"id": int(turn_id)}, limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is no ground
        return None
    row = rows[0] if rows else None
    if not isinstance(row, Mapping) or str(row.get("source") or "") != "overheard" \
            or row.get("superseded_by"):
        return None
    text = str(row.get("text") or "").strip()
    if not text:
        return None
    return Ground(standing=OVERHEARD, text=text, at=epoch(row.get("ts")), ref=f"turn:{turn_id}")


#: BRIEF 741b (2): a seen activity's row (`mind.seen_activity`, source
#: `rhythm`) is the camera's account too: it arms a scene pass as a scene
#: event does ("Ryan is doing something never seen here before: holding a
#: microphone", 8254204, armed the pass that kept the thought-fact 8254670).
SEEN_ACTIVITY_EVENTS: frozenset[str] = frozenset({"seen_activity.novel"})


def _seen_row(store: StoreLike, ledger_id: Any) -> str:
    """A perception row's words by its ledger id, or a seen activity's ("" for
    any other row). BRIEF 812: in a collect the row is read once
    (`common.rows_by_id`, the collect's memo)."""
    try:
        row = rows_by_id(store, "ledger", [ledger_id]).get(int(ledger_id))
    except Exception:  # noqa: BLE001
        return ""
    return _seen_words(row)


def _seen_words(row: Any) -> str:
    """`_seen_row`'s words of a ledger row already read. PURE."""
    if not isinstance(row, Mapping):
        return ""
    body = row.get("json")
    if not isinstance(body, Mapping):
        return ""
    if str(row.get("source") or "") != "perception" \
            and str(body.get("event") or "") not in SEEN_ACTIVITY_EVENTS:
        return ""
    text = body.get("text")
    return text.strip() if isinstance(text, str) else ""


def _ledger_words(store: StoreLike, ledger_id: Any) -> str:
    """BRIEF 741b (2): a ledger row's own words (a moment, a finding)."""
    try:
        row = rows_by_id(store, "ledger", [ledger_id]).get(int(ledger_id))
    except Exception:  # noqa: BLE001
        return ""
    body = (row or {}).get("json")
    if not isinstance(body, Mapping):
        return ""
    for field in ("moment", "finding", "text", "thought"):
        text = body.get(field)
        if isinstance(text, str) and text.strip():
            return text.strip()
    return ""


#: BRIEF 741b (2): a fact told in answer to a question (`people.py`'s
#: `Asked "<q>", he said: "<his words>"`): his part alone is his.
_ASKED_FACT = re.compile(r'^Asked ".*", he said: "(.*)"$', re.S)
#: How deep a thought-fact's source is followed for what it rests on.
TRACE_DEPTH = 2


def his_part(fact: Any) -> str:
    """BRIEF 741b (2): a fact's words, and of one told in answer to its own
    question (`Asked "<q>", he said: "<his words>"`) his words alone. PURE."""
    text = " ".join(str(fact or "").split())
    m = _ASKED_FACT.match(text)
    return m.group(1) if m else text


def _fact_payload(store: StoreLike, ident: Any) -> Mapping[str, Any] | None:
    try:
        row = rows_by_id(store, "state", [ident]).get(int(ident))
    except Exception:  # noqa: BLE001
        return None
    return _fact_body(row)


def _fact_body(row: Any) -> Mapping[str, Any] | None:
    """`_fact_payload`'s fact of a state row already read. PURE."""
    body = (row or {}).get("json") if isinstance(row, Mapping) else None
    return body if isinstance(body, Mapping) and body.get("fact") else None


def _traced_seen(store: StoreLike, payload: Mapping[str, Any], depth: int,
                 ident: Any = None) -> list[Ground]:
    """BRIEF 741b (2): the camera's rows a thought-fact rests on: the ledger
    rows its pass names (`source.rows`, 597's: the row the camera armed the
    pass on first, 741b) that are seen, and what its pass's recall returned
    as seen or as a thought-fact on the camera, on the fact's own words.
    Bounded by `depth`. Never raises.

    BRIEF 812: the rows its pass names are read in one read, and the rows
    their recalls returned in one more a table (`common.rows_by_id`); in a
    collect each is read once for the collect, and the answer for a fact
    (`ident`, its state id) at a depth is kept for the collect
    (`common.derived_memo`), so a fact cited by many items is traced once."""
    derived = derived_memo() if ident is not None else None
    memo_key: tuple[Any, ...] | None = None
    if derived is not None:
        try:
            memo_key = ("traced", int(ident), int(depth))
        except (TypeError, ValueError):
            memo_key = None
        if memo_key is not None and memo_key in derived:
            return list(derived[memo_key])
    out = _trace(store, payload, depth)
    if derived is not None and memo_key is not None:
        derived[memo_key] = tuple(out)
    return out


def _trace(store: StoreLike, payload: Mapping[str, Any], depth: int) -> list[Ground]:
    out: list[Ground] = []
    source = payload.get("source")
    refs = source.get("rows") if isinstance(source, Mapping) else None
    words = _content(payload.get("fact"))
    named = [str(ref or "") for ref in refs or ()]
    named = [t for t in named if t.startswith("ledger:") and t[7:].isdigit()]
    try:
        rows = rows_by_id(store, "ledger", [t[7:] for t in named])
    except Exception:  # noqa: BLE001
        rows = {}
    #: What their recalls returned, each table in one read.
    returned_of: dict[int, list[Mapping[str, Any]]] = {}
    ledger_ids: list[Any] = []
    state_ids: list[Any] = []
    if depth > 0 and words:
        for text in named:
            row = rows.get(int(text[7:]))
            if _seen_words(row):
                continue
            body = row.get("json") if isinstance(row, Mapping) else None
            returned = body.get("returned") if isinstance(body, Mapping) else None
            kept = [g for g in returned or () if isinstance(g, Mapping)
                    and g.get("standing") in (SEEN, THOUGHT)]
            returned_of[int(text[7:])] = kept
            for got in kept:
                if got.get("table") == "ledger" and got.get("standing") == SEEN:
                    ledger_ids.append(got.get("id"))
                elif got.get("table") == "state":
                    state_ids.append(got.get("id"))
    seen_rows = _read_ids(store, "ledger", ledger_ids)
    fact_rows = _read_ids(store, "state", state_ids)
    for text in named:
        seen = _seen_words(rows.get(int(text[7:])))
        if seen:
            out.append(Ground(standing=SEEN, text=seen, ref=text))
            continue
        if depth <= 0 or not words:
            continue
        for got in returned_of.get(int(text[7:])) or ():
            if got.get("table") == "ledger" and got.get("standing") == SEEN:
                seen = _seen_words(_by_id(seen_rows, got.get("id")))
                if seen and words & _content(seen):
                    out.append(Ground(standing=SEEN, text=seen, ref=f"ledger:{got.get('id')}"))
            elif got.get("table") == "state":
                inner = _fact_body(_by_id(fact_rows, got.get("id")))
                if inner and words & _content(inner.get("fact")):
                    out += _traced_seen(store, inner, depth - 1, ident=got.get("id"))
    return out


def _read_ids(store: StoreLike, table: str, ids: Sequence[Any]) -> dict[int, Any]:
    """`rows_by_id`, an unread table no rows (as each single read was)."""
    if not ids:
        return {}
    try:
        return rows_by_id(store, table, ids)
    except Exception:  # noqa: BLE001
        return {}


def _by_id(rows: Mapping[int, Any], ident: Any) -> Any:
    try:
        return rows.get(int(ident))
    except (TypeError, ValueError):
        return None


def _content(text: Any) -> set[str]:
    """Content words, as `topics.words` reads them."""
    from . import topics

    return set(topics.words(str(text or "").lower()))


def _fact_grounds(store: StoreLike, cite: Mapping[str, Any]) -> list[Ground]:
    """BRIEF 741b (2): a fact recall returned, in its own standing: his, as
    his words; read, seen or overheard as that; its own thought traced to
    the camera's rows it rests on (`_traced_seen`), else a thought."""
    payload = _fact_payload(store, cite.get("id"))
    if payload is None:
        return []
    text = " ".join(str(payload.get("fact") or "").split())
    standing = str(cite.get("standing") or "")
    ref = f"state:{cite.get('id')}"
    if standing == TOLD:
        return [Ground(standing=TOLD, text=his_part(text), ref=ref)]
    if standing in (FOUND, SEEN):
        return [Ground(standing=standing, text=text, ref=ref)]
    if standing in (HEARD, OVERHEARD):
        return [Ground(standing=OVERHEARD, text=text, ref=ref)]
    traced = _traced_seen(store, payload, TRACE_DEPTH, ident=cite.get("id"))
    return traced or [Ground(standing=THOUGHT, text=text, ref=ref)]


def _found_call(store: StoreLike, cite: Mapping[str, Any]) -> Ground | None:
    """BRIEF 741b (2): a web call found on the point: what it read (the
    logged result's first line) and where (the fetched URL, or the search's
    first result URL)."""
    try:
        rows = store.query("tool_calls", where={"id": int(cite.get("call"))}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    row = rows[0] if rows else None
    if not isinstance(row, Mapping):
        return None
    args = row.get("arguments") if isinstance(row.get("arguments"), Mapping) else {}
    result = row.get("result") if isinstance(row.get("result"), Mapping) else {}
    text = str(result.get("title") or result.get("text") or "")
    lines = [x.strip(" -") for x in text.splitlines() if x.strip(" -")]
    if str(cite.get("tool") or "") == "web_search":
        lines = lines[1:] or lines
    head = lines[0] if lines else ""
    url = str(args.get("url") or "")
    if not url:
        found = _URL.search(head) or _URL.search(text)
        url = found.group(0).rstrip("]") if found else ""
    return Ground(standing=FOUND, text=head, source=url, ref=f"tool_calls:{cite.get('call')}")


def unresolved(text: Any) -> bool:
    """BRIEF 733 (A): is this the resolver's own verdict that nothing settles
    the question (`_UNRESOLVED`)? Pure."""
    return bool(_UNRESOLVED.search(" ".join(str(text or "").split())))


def _norm(text: Any) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", str(text or "")).casefold().split())


def quoted_phrases(row: Mapping[str, Any]) -> list[str]:
    """The phrases a question row quotes, in its question and its thought,
    first-seen order: two words or more. Pure."""
    out: list[str] = []
    for field in ("question", "thought"):
        for m in _QUOTED.finditer(str(row.get(field) or "")):
            phrase = " ".join(m.group(1).split())
            if len(phrase.split()) >= 2 and phrase not in out:
                out.append(phrase)
    return out


def phrase_turn(store: StoreLike, phrase: str) -> Ground | None:
    """BRIEF 733 (A): THE TURN A QUOTED PHRASE CAME FROM, the oldest on the
    live session that holds it whole (words, case and punctuation aside): his
    turn is `told`, room speech `overheard`. Through `turns_fts`, at most
    `PHRASE_ROWS` rows; a store without `read_sql`, or a read that fails, finds
    nothing. Live: "designed for C" was turn 47706, overheard 11-30 22:09:46Z."""
    want = _norm(phrase)
    terms = [w for w in want.split() if len(w) >= 3 and w.isalnum()]
    if not want or not terms:
        return None
    read = getattr(store, "read_sql", None)
    if read is None:
        return None
    marks = ",".join("?" * len(PHRASE_SOURCES))
    try:
        rows = read(
            "SELECT t.id, t.ts, t.role, t.source, t.superseded_by, t.text "
            "FROM turns_fts JOIN turns t ON t.id = turns_fts.rowid "
            f"WHERE turns_fts MATCH ? AND t.session_id = ? AND t.role = 'user' "
            f"AND t.source IN ({marks}) ORDER BY rank LIMIT ?",
            (" AND ".join(f'"{w}"' for w in terms), PHRASE_SESSION, *PHRASE_SOURCES,
             PHRASE_ROWS))
    except Exception:  # noqa: BLE001 - a search that fails finds nothing
        return None
    held = sorted((dict(r) for r in rows or ()
                   if f" {want} " in f" {_norm(dict(r).get('text'))} "),
                  key=lambda r: int(r.get("id") or 0))
    for row in held:
        text = " ".join(str(row.get("text") or "").split())
        if is_his_words(row):
            return Ground(standing=TOLD, text=text, at=epoch(row.get("ts")),
                          ref=f"turn:{row['id']}")
        if str(row.get("source") or "") == "overheard" and not row.get("superseded_by"):
            return Ground(standing=OVERHEARD, text=text, at=epoch(row.get("ts")),
                          ref=f"turn:{row['id']}")
    return None


def sourced_details(row: Mapping[str, Any], *, now: float | None = None) -> list[dict]:
    """A topic row's details that carry a source, oldest first: the ones a
    topic's note now leads with (`topics.with_details(detail_first=True)`).
    A finding about his body the camera saw past the hour (723) and one about
    its own error (716 (c)) are left out, as the note leaves them out."""
    from . import worth
    from .recount import own_error

    out = []
    for d in row.get("details") or ():
        if not isinstance(d, Mapping) or not str(d.get("source") or "").strip():
            continue
        text = str(d.get("text") or "").strip()
        if not text or own_error(text) or worth.finding_let_go(d, now=now):
            continue
        #: BRIEF 733 (A): "nothing settles it" is not a finding.
        if unresolved(text):
            continue
        out.append(dict(d))
    return out


def _is_question(row: Mapping[str, Any]) -> bool:
    question = str(row.get("question") or "").strip()
    return str(row.get("kind") or "") in _QUESTION or question.endswith("?")


def form_of(store: StoreLike, decision: Mapping[str, Any], *,
            now: float | None = None) -> str:
    """The item's form, from what it is. `ask` for a question for him (origin
    `curiosity`) and for a topic whose row is a question with no sourced
    detail; `tell` for everything else. BRIEF 742: the form the collect's look
    stored on the item's row wins (`tell_ask` or `tell` when it found his line
    or a source). Never raises."""
    stored = str((item_row(store, decision) or {}).get(FORM_FIELD) or "")
    if stored in FORMS:
        return stored
    return base_form(store, decision, now=now)


def base_form(store: StoreLike, decision: Mapping[str, Any], *,
              now: float | None = None) -> str:
    """The form from what the item is, before any look (`form_of`'s rule
    before 742). Never raises."""
    origin = str(decision.get("origin") or "")
    if origin in ASK_ORIGINS:
        return ASK
    if origin in TOPIC_ORIGINS:
        key = str(decision.get("store_key") or "")
        row = _state(store, key) if key.startswith("curiosity.") else None
        if row is None:
            return TELL
        if sourced_details(row, now=now):
            return TELL
        return ASK if _is_question(row) else TELL
    return TELL


def record_grounds(store: StoreLike, row: Mapping[str, Any], *,
                   now: float | None = None) -> list[Ground]:
    """BRIEF 726b: a curiosity record's grounds, every one (what an item that
    stands on it carries; `worth.camera_only` reads camera-only from them)."""
    return _curiosity_grounds(store, row, now=now)


def _curiosity_grounds(store: StoreLike, row: Mapping[str, Any], *,
                       now: float | None) -> list[Ground]:
    out: list[Ground] = []
    #: BRIEF 812: in a collect, the ledger and fact rows the row cites are
    #: read together, one read a table, into the collect's memo.
    if row_memo() is not None:
        cites = [c for c in row.get("cites") or () if isinstance(c, Mapping)
                 and not (c.get("standing") == FOUND and str(c.get("call") or "").isdigit())]
        for table in ("ledger", "state"):
            _read_ids(store, table, [c.get("id") for c in cites if c.get("table") == table
                                     and str(c.get("id") or "").isdigit()])
    #: His turns the row cites (`cites`: `{table: turns, id}`).
    for cite in row.get("cites") or ():
        if isinstance(cite, Mapping) and cite.get("table") == "turns":
            g = his_turn(store, cite.get("id")) or heard_turn(store, cite.get("id"))
            if g is not None:
                out.append(g)
        #: Planning's ruling on 741 (3): a cited scene event is the camera's,
        #: so a thought or a `why` whose cites are all scene events rests on
        #: the camera (726b), as one citing only overheard turns is heard.
        elif isinstance(cite, Mapping) and cite.get("table") == "ledger" \
                and str(cite.get("id") or "").isdigit():
            #: BRIEF 741b (2): a web call found on the point is read.
            if cite.get("standing") == FOUND and str(cite.get("call") or "").isdigit():
                g = _found_call(store, cite)
                if g is not None:
                    out.append(g)
                continue
            seen = _seen_row(store, cite.get("id"))
            if seen:
                out.append(Ground(standing=SEEN, text=seen, ref=f"ledger:{cite.get('id')}"))
            elif cite.get("standing") == THOUGHT:
                #: BRIEF 741b (2): a note of its own recall returned.
                words = _ledger_words(store, cite.get("id"))
                if words:
                    out.append(Ground(standing=THOUGHT, text=words,
                                      ref=f"ledger:{cite.get('id')}"))
        #: BRIEF 741b (2): a fact recall returned, in its standing.
        elif isinstance(cite, Mapping) and cite.get("table") == "state" \
                and str(cite.get("id") or "").isdigit():
            for fact_g in _fact_grounds(store, cite):
                if fact_g not in out:
                    out.append(fact_g)
    #: BRIEF 733 (A): the turn a quoted phrase came from, when no turn of
    #: his is cited: so a line that asks about it says where it was heard.
    if not out:
        for phrase in quoted_phrases(row):
            g = phrase_turn(store, phrase)
            if g is not None:
                out.append(g)
                break
    #: What a close look saw (668), the camera's account.
    seen = str(row.get("seen_line") or "").strip()
    if seen:
        out.append(Ground(standing=SEEN, text=seen))
    #: Sourced details, newest first.
    for d in reversed(sourced_details(row, now=now)):
        out.append(detail_ground(d))
    #: A reflection the robot worked out (loom, reverie, its own passes).
    if not out:
        works = [w for w in row.get("work") or ()
                 if isinstance(w, Mapping) and w.get("kind") == "reflection"
                 and str(w.get("text") or "").strip()]
        if works:
            out.append(Ground(standing=THOUGHT, text=str(works[-1]["text"]),
                              at=epoch(works[-1].get("ts"))))
        elif str(row.get("origin") or "") in ("loom", "reverie", "preoccupation"):
            out.append(Ground(standing=THOUGHT, text=""))
    return out


def unplaced(store: StoreLike, row: Mapping[str, Any] | None, *,
             now: float | None = None) -> bool:
    """BRIEF 733 (A): IS THIS QUESTION A RIDDLE FOR HIM? It has worked on it
    (a detail or a piece of work), every finding is its own verdict that
    nothing settles it (`unresolved`), and its grounds hold nothing of his
    and no source (`PLACING`). Such a question is not asked. Never raises:
    an unreadable row is not refused."""
    if not isinstance(row, Mapping):
        return False
    try:
        texts = [str(d.get("text") or "").strip()
                 for field in ("details", "work") for d in row.get(field) or ()
                 if isinstance(d, Mapping) and str(d.get("text") or "").strip()]
        if not texts or not all(unresolved(t) for t in texts):
            return False
        return not any(g.standing in PLACING
                       for g in _curiosity_grounds(store, row, now=now))
    except Exception:  # noqa: BLE001
        return False


def overheard_only(store: StoreLike, row: Mapping[str, Any] | None, *,
                   now: float | None = None) -> bool:
    """BRIEF 741 (4): DOES THIS QUESTION REST ON OVERHEARD SPEECH ALONE? Its
    grounds hold room speech (a cited turn, or the turn a quoted phrase came
    from) and nothing else but its own thought: no turn of his, nothing read,
    nothing seen. BRIEF 758 (his word, 12-02, reversing 741 (4)): such a
    question IS raised, priced as a thought (`worth.HEARD_GROUND`) and worded
    as overheard (`brain.social.l4.OVERHEARD_FRAME`, `overheard_said`); this
    reads it. Never raises: an unreadable row is not refused."""
    if not isinstance(row, Mapping):
        return False
    try:
        standings = {g.standing for g in _curiosity_grounds(store, row, now=now)}
    except Exception:  # noqa: BLE001
        return False
    return OVERHEARD in standings and standings <= {OVERHEARD, THOUGHT}


def _finding_grounds(store: StoreLike, key: str) -> list[Ground]:
    from . import goals

    try:
        found = goals.finding_substance(store, key)
    except Exception:  # noqa: BLE001
        found = None
    if not found:
        return []
    texts = list(found.get("texts") or ())
    text = texts[0] if texts else ""
    at = None
    ident = goals.goal_of_key(key).strip()
    goal = None
    try:
        for g in goals._every_goal(goals.load(store)):
            if str(g.get("id") or "").strip() == ident:
                goal = g
                n = int(key.rpartition("#")[2])
                at = next((epoch(f.get("at")) for f in g.get(goals.FINDINGS_FIELD) or ()
                           if isinstance(f, Mapping) and f.get("n") == n), None)
                break
    except Exception:  # noqa: BLE001
        goal = None
    out: list[Ground] = []
    sources = [str(s) for s in found.get("sources") or () if str(s or "").strip()]
    urls = [s for s in sources if _URL.search(s)]
    if urls:
        out.append(Ground(standing=FOUND, text=text, at=at, source=urls[0]))
    elif sources:
        out.append(Ground(standing=source_standing(sources[0]), text=text, at=at,
                          source=sources[0]))
    else:
        out.append(Ground(standing=THOUGHT, text=text, at=at))
    #: The turn of his the goal grew from (`cites`: `t<id>`).
    for cite in (goal or {}).get("cites") or ():
        m = _TURN_REF.fullmatch(str(cite or ""))
        if m:
            g = his_turn(store, m.group(1))
            if g is not None:
                out.append(g)
                break
    return out


def grounds(store: StoreLike, decision: Mapping[str, Any], *,
            now: float | None = None, limit: int = GROUNDS_MAX) -> list[Ground]:
    """What the item rests on, from the refs it carries (the decision's
    `store_key`, `candidate_why`, `event_id`, `event_text`). Never raises."""
    #: BRIEF 730: a follow-up carries every turn of his it rests on.
    if str(decision.get("origin") or "") == "followup":
        limit = max(int(limit), FOLLOWUP_GROUNDS_MAX)
    found = all_grounds(store, decision, now=now)[: max(0, int(limit))]
    #: BRIEF 742: what the look found (his lines first), before the rest.
    known = [g for g in stored_knows(item_row(store, decision)) if g not in found]
    return known + found


def all_grounds(store: StoreLike, decision: Mapping[str, Any], *,
                now: float | None = None) -> list[Ground]:
    """Every ground the item carries, unbounded: what `grounds` words the
    first `GROUNDS_MAX` of, and what 726b reads camera-only from
    (`worth.camera_grounds`). Never raises."""
    try:
        return _grounds(store, decision, now=now)
    except Exception:  # noqa: BLE001 - a frame with no grounds is still a frame
        return []


def _grounds(store: StoreLike, decision: Mapping[str, Any], *,
             now: float | None) -> list[Ground]:
    origin = str(decision.get("origin") or "")
    key = str(decision.get("store_key") or "")
    why = str(decision.get("candidate_why") or "")
    event_text = str(decision.get("event_text") or "").strip()
    #: BRIEF 726b: a reaction is bound to the scene event it reacts to, as a
    #: notice is (`say.reaction_item`): the camera's account.
    if origin in BOUND_ORIGINS:
        return [Ground(standing=SEEN, text=event_text)] if event_text else []
    if origin == "connect":
        #: `attention.connect_item`'s why: "event <ref> met <ref>: <thought>",
        #: each ref a turn (`t<id>`), a ledger id or a want's key.
        out: list[Ground] = []
        m = re.match(r"event (\S*) met (\S*):", why)
        for ref in (m.groups() if m else ()):
            turn = _TURN_REF.fullmatch(ref)
            if turn:
                g = his_turn(store, turn.group(1))
                if g is not None and g not in out:
                    out.append(g)
            elif ref.isdigit():
                seen = _seen_row(store, ref)
                if seen:
                    out.append(Ground(standing=SEEN, text=seen, ref=f"ledger:{ref}"))
        return out
    if key.startswith("curiosity."):
        row = _state(store, key)
        return _curiosity_grounds(store, row, now=now) if row else []
    from . import goals

    if key.startswith(goals.FINDING_KEY_PREFIX):
        return _finding_grounds(store, key)
    #: BRIEF 730 (1): what it looked up itself: the URL and what it read
    #: there, and the turn of his that raised it (`found.grounds`).
    from . import found

    if key.startswith(found.KEY_PREFIX):
        return found.grounds(store, key)
    #: BRIEF 730 (3): a follow-up: the turns of his it cites, or his calendar.
    from . import followups

    if key.startswith(followups.KEY_PREFIX):
        return followups.grounds(store, key)
    #: BRIEF 730 (2): a story from the feeds: as read (found), or the
    #: headline alone before the read (thought), and the turn of his it touches.
    from . import feed

    if key.startswith(feed.KEY_PREFIX):
        return feed.grounds(store, key)
    #: BRIEF 752: something it has been into: the entry's own evidence refs.
    from . import interests

    if key.startswith(interests.KEY_PREFIX):
        return interests.grounds(store, key)
    #: BRIEF 859: his ask: the turns of his that asked it, and what it came to.
    from . import asked

    if key.startswith(asked.KEY_PREFIX):
        return asked.grounds(store, key)
    #: BRIEF 867: a view of its own: its reasoning, worded as its.
    from . import position

    if key.startswith(position.TELL_PREFIX):
        return position.grounds(store, key)
    from . import correspond

    if key == correspond.STORE_KEY:
        return [Ground(standing=THOUGHT, text="")]
    return []


def _marked_standing(head: str) -> str:
    """The standing a fact line's mark names (`STANDING_WORDS`), `KEPT` for
    an unmarked fact. Pure."""
    mark = " ".join(str(head or "").replace("·", " ").split())
    if not mark:
        return KEPT
    for standing in (THOUGHT, SEEN, OVERHEARD, TOLD, FOUND):
        if mark.startswith(STANDING_WORDS[standing]):
            return standing
    #: 597's and 738's marks ("my own thought, not his words ...").
    return THOUGHT if "thought" in mark else KEPT


def knows(hits: Sequence[Any], *, limit: int = KNOWS_MAX) -> list[Ground]:
    """What recall returned on the note, each with its standing: his turn is
    `told`, the robot's own reply `said`, the camera's row `seen`, anything else
    (its own notes) `thought`, and a fact it keeps `kept` in its own words. The
    instruction rows that stand where a person's turn would be (a remark's,
    a wake's) are not something anyone said, and are left out. Duck-typed on
    `brain.context.recall.Hit`. Never raises."""
    out: list[Ground] = []
    for hit in hits or ():
        try:
            table = str(getattr(hit, "source_table", "") or "")
            text = " ".join(str(getattr(hit, "text", "") or "").split())
            if not text:
                continue
            at = epoch(getattr(hit, "ts", None))
            if table == "turns":
                role = str(getattr(hit, "role", "") or "")
                row = {"role": role, "source": getattr(hit, "source", None)}
                if is_his_words(row):
                    out.append(Ground(standing=TOLD, text=text, at=at))
                elif role == "assistant":
                    out.append(Ground(standing=SAID, text=text, at=at))
                continue
            source = str(getattr(hit, "source", "") or "")
            if source == "perception":
                out.append(Ground(standing=SEEN, text=text, at=at))
            elif source == "memory" and "[fact." in text:
                #: BRIEF 741: a fact line carries its mark before its key
                #: (`memory.fact_line`, `memory.standing_mark`): the mark's
                #: standing is the ground's, and a told one is his.
                head, _, rest = text.partition("[fact.")
                words = rest.split("] ", 1)[-1].lstrip("· ").strip()
                out.append(Ground(standing=_marked_standing(head), text=words, at=at))
            elif len(text.split()) < KNOWS_MIN_WORDS:
                #: A bare label (`note_curiosity`, an event name): the row's
                #: kind, not anything it knows.
                continue
            else:
                out.append(Ground(standing=THOUGHT, text=text, at=at))
        except Exception:  # noqa: BLE001 - one unreadable hit is skipped
            continue
        if len(out) >= limit:
            break
    return out


# ------------------------------------------------- BRIEF 742: look before asking

#: The agenda row fields the look writes (`agenda.add` keeps them on an upsert).
KNOWS_FIELD = "knows"
FORM_FIELD = "form"
NEW_FIELD = "knows_new"
LOOK_FIELDS: tuple[str, ...] = (KNOWS_FIELD, FORM_FIELD, NEW_FIELD)
#: His turns on the subject the look keeps at most (newest first), and the
#: day notes it reads back (today and the six before).
LOOK_TURNS = 2
LOOK_FINDINGS = 5
DAYNOTE_DAYS = 7
#: The agenda's row, spelled here because `agenda` imports this module.
AGENDA_STATE = "mind.agenda"


def item_row(store: StoreLike, decision: Mapping[str, Any]) -> dict[str, Any] | None:
    """The agenda row the decision was made from, by its `agenda_id`; None
    with no id or no such row. One `state` read, at the act (off the loop:
    `perform` calls the telling on a worker thread). Never raises."""
    ident = str((decision or {}).get("agenda_id") or "")
    if not ident:
        return None
    payload = _state(store, AGENDA_STATE) or {}
    return next((dict(r) for r in payload.get("items") or ()
                 if isinstance(r, Mapping) and str(r.get("id") or "") == ident), None)


def knows_row(g: Ground) -> dict[str, Any]:
    return {"standing": g.standing, "text": truncate(" ".join(str(g.text).split()),
                                                     GROUND_CHARS),
            "at": g.at, "source": g.source, "ref": g.ref}


def stored_knows(row: Mapping[str, Any] | None) -> list[Ground]:
    """The `knows` an item's row carries, as grounds. Pure."""
    out: list[Ground] = []
    for k in (row or {}).get(KNOWS_FIELD) or ():
        if isinstance(k, Mapping) and str(k.get("text") or "").strip():
            out.append(Ground(standing=str(k.get("standing") or THOUGHT),
                              text=str(k["text"]), at=epoch(k.get("at")),
                              source=str(k.get("source") or ""), ref=str(k.get("ref") or "")))
    return out


def form_after(knows_: Sequence[Ground], form: str = ASK) -> str:
    """BRIEF 742: an ask with a told line is `tell_ask`, with only a found
    line `tell`; else as it was. Pure."""
    if form != ASK:
        return form
    standings = {g.standing for g in knows_}
    if TOLD in standings:
        return TELL_ASK
    if FOUND in standings:
        return TELL
    return ASK


def about_texts(row: Mapping[str, Any] | None, note: str = "") -> list[str]:
    """What the look matches on: the record's topic, else its question, and
    the note. Pure."""
    row = row or {}
    out = [str(row.get(f) or "").strip() for f in ("topic", "question")]
    out.append(str(note or "").strip())
    return [t for t in dict.fromkeys(out) if t]


def _look_turns(store: StoreLike, about: Sequence[str], lexicon: Any,
                cache: dict[str, Any]) -> list[Ground]:
    from . import subject as subj

    if "turns" not in cache:
        try:
            cache["turns"] = subj.session_turns(store, PHRASE_SESSION)
        except Exception:  # noqa: BLE001 - an unread session is nothing known
            cache["turns"] = []
    topic = about[:1]
    out: list[Ground] = []
    for row in cache["turns"]:
        if not is_his_words(row):
            continue
        text = " ".join(str(row.get("text") or "").split())
        #: The subject is the record's topic (its own short words); the long
        #: question joins too much, so it is read only with no topic.
        if not text or not subj.turn_on(text, *topic, lexicon=lexicon):
            continue
        out.append(Ground(standing=TOLD, text=text, at=epoch(row.get("ts")),
                          ref=f"turn:{row.get('id')}"))
        if len(out) >= LOOK_TURNS:
            break
    return out


def _cached(cache: dict[str, Any] | None, name: str, read: Any) -> Any:
    """BRIEF 807: what the look reads whole (the pages, the facts) is read
    once per `cache` -- once per collect -- and not once per item."""
    if cache is None:
        return read()
    if name not in cache:
        cache[name] = read()
    return cache[name]


def _look_facts(store: StoreLike, about: Sequence[str], lexicon: Any, *,
                now: float, cache: dict[str, Any] | None = None) -> list[Ground]:
    from . import pages, people
    from . import subject as subj
    from .reach_out import robot_day

    try:
        rows = _cached(cache, "facts", lambda: pages.fact_rows_one_read(store))
    except Exception:  # noqa: BLE001
        return []
    day = robot_day(now)
    out: list[Ground] = []
    for key, payload in rows:
        text = str(payload.get("fact") or "").strip()
        if not text or not people.tool_fact_in_force(payload, date=day):
            continue
        if not any(subj.match(text, a, lexicon) for a in about[:1]):
            continue
        standing = pages.fact_standing(payload)
        out.append(Ground(standing=OVERHEARD if standing == HEARD else standing,
                          text=text, at=epoch(payload.get("at")), ref=key))
    return out


def _look_page(store: StoreLike, key: str, *, now: float,
               cache: dict[str, Any] | None = None) -> list[Ground]:
    from . import pages
    from .reach_out import robot_day

    try:
        for page in _cached(cache, "pages", lambda: pages.pages_one_read(store)):
            if pages.member(page, key) is None:
                continue
            out: list[Ground] = []
            for m in pages.members(page, held=pages.HELD_KEPT):
                standing = str(m.get("standing") or "")
                if standing not in FACT_STANDINGS or m.get("ref") == key:
                    continue
                when, text = pages.member_text(store, m, day=robot_day(now))
                if text:
                    out.append(Ground(standing=standing, text=text, at=epoch(when),
                                      ref=str(m.get("ref") or "")))
            return out
    except Exception:  # noqa: BLE001
        return []
    return []


def subject_words(store: StoreLike, *, key: str = "",
                  cache: dict[str, Any] | None = None) -> frozenset[str]:
    """BRIEF 773: the words that name an ask's subject, which every line the
    look read off its page holds: the key and name of the page that files the
    key (what `_look_page` reads the told and found lines by). `reach.new_of`
    takes them out of the question's words before its share against `knows`.
    A record's topic is not taken out: a turn matched by it (742's sleeves)
    still overlaps by what he said. Never raises."""
    from . import pages
    from . import subject as subj

    if not key:
        return frozenset()
    try:
        for page in _cached(cache, "pages", lambda: pages.pages_one_read(store)):
            if pages.member(page, key) is not None:
                names = (str(page.get("id") or "").replace("-", " "),
                         str(page.get("name") or ""))
                return frozenset().union(*(subj.words(n) for n in names if n))
    except Exception:  # noqa: BLE001 - an unread page names nothing
        return frozenset()
    return frozenset()


def _look_findings(store: StoreLike, about: Sequence[str], lexicon: Any) -> list[Ground]:
    import json

    from . import subject as subj

    read = getattr(store, "read_sql", None)
    terms = sorted(subj.words(about[0])) if about else []
    terms = [w for w in terms if w.isalnum()]
    if read is None or not terms:
        return []
    try:
        rows = read("SELECT l.id, l.ts, l.json FROM finding_fts JOIN ledger l "
                    "ON l.id = finding_fts.rowid WHERE finding_fts MATCH ? "
                    "ORDER BY rank LIMIT ?",
                    (" OR ".join(f'"{w}"*' for w in terms), LOOK_FINDINGS))
    except Exception:  # noqa: BLE001 - a search that fails finds nothing
        return []
    out: list[Ground] = []
    for raw in rows or ():
        r = dict(raw)
        body = r.get("json")
        try:
            body = json.loads(body) if isinstance(body, str) else body
        except ValueError:
            continue
        if not isinstance(body, Mapping):
            continue
        text = " ".join(str(body.get("finding") or "").split())
        if not text or unresolved(text) or not subj.match(text, about[0], lexicon):
            continue
        sources = body.get("sources") or [body.get("source")]
        source = next((str(x) for x in sources if str(x or "").strip()), "")
        out.append(Ground(standing=source_standing(source), text=text,
                          at=epoch(r.get("ts")), source=source, ref=f"ledger:{r.get('id')}"))
    return out


def _look_daynotes(store: StoreLike, about: Sequence[str], lexicon: Any, *,
                   now: float) -> list[Ground]:
    from . import daynotes
    from . import subject as subj
    from .reach_out import robot_day

    root = daynotes.memory_root(getattr(store, "path", None))
    if root is None or not about:
        return []
    out: list[Ground] = []
    for back in range(DAYNOTE_DAYS):
        day = robot_day(now - back * 86400.0)
        try:
            text = daynotes.note_path(root, day).read_text(encoding="utf-8")
        except OSError:
            continue
        for raw in text.splitlines():
            line = raw.strip(" -*#\t")
            if len(line.split()) >= KNOWS_MIN_WORDS and subj.match(line, about[0], lexicon):
                out.append(Ground(standing=THOUGHT, text=line, ref=f"daynote:{day}"))
    return out


def look(store: StoreLike, row: Mapping[str, Any] | None, *, key: str = "",
         note: str = "", now: float, lexicon: Any = None,
         cache: dict[str, Any] | None = None) -> list[Ground]:
    """BRIEF 742: WHAT IT ALREADY HOLDS ON AN ASK'S SUBJECT, read before it is
    asked: his turns on it on the live session (the words matcher), facts in
    force, the told and found members of its page, its own findings
    (`finding_fts`) and the day notes. Each with ref and standing, his first,
    at most `KNOWS_MAX`. Off the voice path (the agenda's collect); it writes
    nothing. Never raises."""
    from . import subject as subj

    about = about_texts(row, note)
    if not about:
        return []
    lex = lexicon if lexicon is not None else subj.lexicon(store)
    cache = cache if cache is not None else {}
    found: list[Ground] = []
    for read in (lambda: _look_turns(store, about, lex, cache),
                 lambda: _look_page(store, key, now=now, cache=cache) if key else [],
                 lambda: _look_facts(store, about, lex, now=now, cache=cache),
                 lambda: _look_findings(store, about, lex),
                 lambda: _look_daynotes(store, about, lex, now=now)):
        try:
            for g in read():
                if all(g.text != h.text for h in found):
                    found.append(g)
        except Exception:  # noqa: BLE001 - one source never costs the others
            continue
    rank = {TOLD: 0, FOUND: 1, KEPT: 2, SEEN: 3, OVERHEARD: 4, THOUGHT: 5}
    found.sort(key=lambda g: rank.get(g.standing, 6))
    return found[:KNOWS_MAX]


#: BRIEF 921: WHAT HE KNOWS OF IT (decision 331; his words 12-09 on the
#: 17:29:04Z line "Oh, and I was wrong about Against the Day ...": "we may want
#: to explcitily have the robot say or reason on if this is something we had an
#: actual conversation on or just from news or its own other research"). Worked
#: out in code from the store at the agenda's collect (`agenda.stamp_he_knows`,
#: off the loop, one batched pass) and carried on the item's row; never left to
#: the model to guess. One of three, the strongest that holds:
#: (ii) `TOLD_HIM`, it said this finding or view aloud to him before;
#: (i) `TALKED`, a turn of his or a spoken line of its own is on the subject;
#: (iii) `NEVER_RAISED`, neither: it comes from its own reading, the news feed,
#: its research, its thinking or a project, named from origin and grounds.
TALKED = "talked"
TOLD_HIM = "told_him"
NEVER_RAISED = "never_raised"
HE_KNOWS: tuple[str, ...] = (TOLD_HIM, TALKED, NEVER_RAISED)
#: The row field: `{kind, at, own_prior, revised}`.
HE_KNOWS_FIELD = "he_knows"
#: The frame's further clauses: a revised view he never heard (its view
#: first), a line with no view of its own behind it (the planning session's
#: part iv), and a cut finding given whole.
REVISED_UNHEARD = "revised_unheard"
NO_OWN_PRIOR = "no_own_prior"
IN_FULL = "in_full"
#: Where a never-raised item comes from, by origin (`from:<origin>`).
FROM_PREFIX = "from:"
#: THE ONE TABLE FOR THE WORDING, beside `STANDING_WORDS`. No example
#: openers (723: the model copies them).
HE_KNOWS_WORDS: dict[str, str] = {
    TOLD_HIM: ("What he knows of it: I have already told him this, on {day}. I may "
               "pick it up again and say that I told him then; I do not tell it as "
               "news."),
    TALKED: ("What he knows of it: he and I have talked about this subject, last on "
             "{day}. I may pick that thread up, and if I do I say when we talked "
             "about it."),
    NEVER_RAISED: ("What he knows of it: nothing. He and I have never talked about "
                   "this, and I have never told him any of it; it comes from "
                   "{source}, on my own. I bring the subject in as new to him and say "
                   "where it comes from. I never open as if this were the next remark "
                   "of a talk we had, and never correct something he never heard me "
                   "say."),
    REVISED_UNHEARD: ("He never heard my earlier view on this. If I say my mind "
                      "changed, I give my view as it is now first, then that my own "
                      "thinking moved from what I thought before; never as taking back "
                      "something I told him."),
    NO_OWN_PRIOR: ("I hold no earlier view, liking or mistake of my own on this: none "
                   "is stored and I never said one aloud. I do not say I was wrong "
                   "about it, or that I admired, liked or believed anything about it "
                   "before. If the finding corrects something, what was wrong is "
                   "whose the finding says it was (a source's error, a blurb, someone "
                   "else's claim), and I tell it as what they got wrong."),
    IN_FULL: "The finding, in its own words: {text}",
    f"{FROM_PREFIX}feed": "the news feed",
    f"{FROM_PREFIX}found": "my own research",
    f"{FROM_PREFIX}goal": "a project of mine",
    f"{FROM_PREFIX}finding": "a project of mine",
    f"{FROM_PREFIX}interest": "my own reading",
    f"{FROM_PREFIX}topic": "my own reading",
    f"{FROM_PREFIX}curiosity": "my own reading",
    f"{FROM_PREFIX}position": "my own thinking",
    f"{FROM_PREFIX}": "my own thinking",
}
#: BRIEF 921 (rider 2): "TOLD" MEANS HEARD. A line of its own counts only
#: when its audio reached the room: the turns row's `speech_outcome`
#: (`mind_loop.speech_outcome`, migration 0009) spoken, or cut after some of
#: it was heard; withheld, silent or cancelled lines never count.
HEARD_OUTCOMES: tuple[str, ...] = ("spoken", "cut")
#: A spoken line of its own carried the finding when this share of the
#: note's words (less the subject's) is in it.
TOLD_SHARE = 0.6
#: How much of a finding the frame gives whole when its ground was cut.
IN_FULL_CHARS = 700


def _turn_at(row: Mapping[str, Any]) -> float | None:
    return epoch(row.get("ts"))


def he_knows_of(row: Mapping[str, Any], *, turns: Sequence[Mapping[str, Any]],
                about: str, note: str = "", lexicon: Any = None,
                page: Mapping[str, Any] | None = None,
                rode: Mapping[str, float] | None = None) -> dict[str, Any]:
    """BRIEF 921: what he knows of one item, from rows already read (the live
    session's turns, newest first, each with its `speech_outcome` (rider 2);
    the page that files it; the rode row).
    `{kind, at, own_prior, revised}`. Pure."""
    from . import subject as subj

    key = str(row.get("store_key") or "")
    talked_at: float | None = None
    told_at: float | None = None
    own_line = False
    topic = " ".join(str(about or "").split())
    rest = frozenset(subj.words(note)) - frozenset(subj.words(topic))
    for t in turns:
        text = " ".join(str(t.get("text") or "").split())
        if not text or t.get("superseded_by"):
            continue
        robot = str(t.get("role") or "") == "assistant"
        if not robot and not is_his_words(t):
            continue
        if robot and str(t.get("speech_outcome") or "") not in HEARD_OUTCOMES:
            continue
        at = _turn_at(t)
        if robot and rest and len(rest & subj.words(text)) / len(rest) >= TOLD_SHARE:
            told_at = max(told_at or 0.0, at or 0.0) or at
        if topic and subj.turn_on(text, topic, lexicon=lexicon):
            talked_at = max(talked_at or 0.0, at or 0.0) or at
            own_line = own_line or robot
    #: A view: told when an earlier form was told, rode into a voiced reply,
    #: or was stated in a talk.
    held = (page or {}).get("position") if isinstance(page, Mapping) else None
    held = held if isinstance(held, Mapping) and held.get("state") in ("held", "revised") \
        else None
    revised = False
    if held is not None and key.startswith("position."):
        current = f"{held.get('call')}:{held.get('state')}"
        revised = held.get("state") == "revised"
        earlier = [k for k in (held.get("told") or ()) if str(k) != current]
        stated = any(isinstance(g, Mapping) and (g.get("stated") or g.get("rode"))
                     for g in held.get("conceded") or ())
        pid = str((page or {}).get("id") or "")
        when = (rode or {}).get(pid)
        if earlier or stated or when is not None:
            told_at = max(told_at or 0.0, float(when or 0.0)) or None
            if told_at is None:
                told_at = epoch(held.get("at")) or 0.0
    if told_at is not None:
        kind, at = TOLD_HIM, (told_at or None)
    elif talked_at is not None:
        kind, at = TALKED, talked_at
    else:
        kind, at = NEVER_RAISED, None
    return {"kind": kind, "at": at, "own_prior": bool(held is not None or own_line
                                                       or kind == TOLD_HIM),
            "revised": revised}


def source_of(origin: str, grounds: Sequence[Ground] = ()) -> str:
    """Where a never-raised item comes from: its origin's words
    (`HE_KNOWS_WORDS`), with the source of a ground it read. Pure."""
    words = HE_KNOWS_WORDS.get(f"{FROM_PREFIX}{origin}") or HE_KNOWS_WORDS[FROM_PREFIX]
    read = next((source_label(g.source) for g in grounds
                 if g.standing == FOUND and source_label(g.source)), "")
    if read and origin in ("", "topic", "curiosity", "position", "reflection"):
        words = HE_KNOWS_WORDS[f"{FROM_PREFIX}topic"]
    return f"{words} ({read})" if read else words


def he_knows_lines(stamp: Mapping[str, Any] | None, *, origin: str = "",
                   grounds: Sequence[Ground] = (), tz: str = DEFAULT_TZ) -> list[str]:
    """BRIEF 921: the frame's lines on what he knows of the item it words,
    from its row's stamp (`he_knows_of`) and its grounds. [] with no stamp.
    Pure."""
    if not isinstance(stamp, Mapping) or stamp.get("kind") not in HE_KNOWS:
        return []
    kind = str(stamp["kind"])
    day = day_words(epoch(stamp.get("at")), tz) or "a day I do not have"
    out = [HE_KNOWS_WORDS[kind].format(day=day, source=source_of(origin, grounds))]
    if kind == NEVER_RAISED and stamp.get("revised"):
        out.append(HE_KNOWS_WORDS[REVISED_UNHEARD])
    if not stamp.get("own_prior"):
        out.append(HE_KNOWS_WORDS[NO_OWN_PRIOR])
    #: Part iv: what a finding corrects is in its own words, so a finding
    #: cut in its ground line is given whole.
    for g in grounds:
        text = " ".join(str(g.text or "").split())
        if g.standing == FOUND and len(text) > GROUND_CHARS:
            out.append(HE_KNOWS_WORDS[IN_FULL].format(text=truncate(text, IN_FULL_CHARS)))
            break
    return out


__all__ = [
    "FROM_PREFIX", "HEARD_OUTCOMES", "HE_KNOWS", "HE_KNOWS_FIELD", "HE_KNOWS_WORDS", "IN_FULL",
    "NEVER_RAISED", "NO_OWN_PRIOR", "REVISED_UNHEARD", "TALKED", "TOLD_HIM",
    "he_knows_lines", "he_knows_of", "source_of",
    "ASK", "ASK_ORIGINS", "BOUND_ORIGINS", "FORMS", "FOUND", "GROUNDS_MAX", "GROUND_CHARS",
    "Ground", "KEPT", "KNOWS_MAX", "OVERHEARD", "PLACING", "SAID", "SEEN", "TELL",
    "TELL_ASK", "THOUGHT", "TOLD", "TOPIC_ORIGINS", "all_grounds", "day_words",
    "FACT_STANDINGS", "HEARD", "SAID_MARK", "STANDING_WORDS",
    "detail_ground", "form_of", "ground_line", "ground_lines", "grounds", "heard_turn",
    "his_turn", "own_turn", "overheard_only", "standing_of_line",
    "knows", "phrase_turn", "quoted_phrases", "record_grounds", "source_label",
    "source_standing", "sourced_details", "unplaced", "unresolved",
    "FORM_FIELD", "KNOWS_FIELD", "LOOK_FIELDS", "NEW_FIELD", "about_texts", "base_form",
    "form_after", "item_row", "knows_row", "look", "stored_knows", "subject_words",
]
