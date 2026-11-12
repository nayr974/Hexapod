"""TASK 310: a topic he does not answer cools off -- and what makes two wants
one topic in the first place.

Ryan, 2026-10-29 23:41Z (decision 119): *"can we reduce pressure when a topic
is raised but not responded to? it's fine to bubble back up later if it decides
it's still interested in it, but if I don't respond to it I probably don't care
about that topic very much."*

**WHY THE KEY IS A TOKEN HASH AND NOT A SLUG, WHICH IS WHAT THE BRIEF ASKED
FOR FIRST.** Brief 310's steps 2 and 4 keyed the cooling on `slug(subject)`, on
the premise that the repetition Ryan hears is one topic in two PHRASINGS.
Results 309 (gx10-1, 7e2cef0f) measured it and the premise is wrong in a way
that would have made a subject key inert: `loom.agenda_items` sets
`subject=key`, so the stored subject of every repeating item is the curiosity's
STORE KEY (`curiosity.loom-1a181bd2ecf`), already an opaque minted id.  Two
phrasings cannot collide even in principle, and neither can two arms whose text
is identical.  So the key here is 309's option 5: a hash of the REFERENT TOKENS
of the curiosity's own `question`, which is the one string that says what the
topic is.  22 of 23 raises in 309's 48 h window were two topics under eleven
idents; this is what makes them two keys.

**WHERE THE TOKENISER CAME FROM, AND WHY IT MOVED HERE.** `tokens` and `STOP`
were `brain/mind_loop/deliver.py`'s, written for the spool's anti-double-action
dedup (`ivp:235-244`), and results 309 section 5 names them as the thing to
reuse rather than re-spell.  `mind/` cannot import `brain/`, so a reader here
would have had to copy them -- and two tokenisers over one corpus is how a
dedup silently stops matching.  They live here now and `deliver` imports them;
there is still exactly one `STOP` list and one `tokens` in the tree.

**THE TABLE IS ONE OWNER WITH TWO READERS.** `agenda.due` and
`agenda.to_candidate` both scale an item's value by `factor()`, and neither
holds a second copy of the arithmetic -- the fault the agenda's own header
warns about ("two mechanisms for one rule").  The state lives in the agenda's
`state` row beside `items` and `raised`, because the cooling is a fact about
the same wants and a second `state` row would be a second thing to sweep.

**AN OBLIGATION IS NEVER COOLED, and that is a ruling and not an omission**
(brief 310 step 6 asks for it either way).  A must-by is a promise: design 3.5
prices it at 30 "to clear any availability short of a hard gate" and
`agenda.due` already exempts it from the same-day rule for the same reason.
Cooling a promise because he did not answer it the first time is the one case
where "he probably does not care" is not a safe reading -- he may not have
heard it.  `agenda.cooling_factor` returns 1.0 for an obligation and
`note_raise` records no pending check for one, so an obligation never enters
this table at all.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .common import DEFAULT_TZ, append_ledger, as_float, as_int, epoch, local_date

log = logging.getLogger(__name__)

WRITER = "mind.cooling"
#: The agenda's own ledger source, because these rows are about agenda items
#: and a census of one want's life reads one series. Spelled through
#: `agenda.LEDGER_SOURCE` at the call sites; this module writes its rows
#: through `log_cooling` below with the source handed in, so it does not import
#: the agenda (which imports it).
LEDGER_SOURCE = "social"

# ------------------------------------------------------------- the topic key

#: `ivp:235`, moved from `brain/mind_loop/deliver.py` VERBATIM. Not re-chosen
#: here: it is the live list the spool's dedup has always used, and changing it
#: in the same commit that moved it would make a later bisect ambiguous.
STOP = {
    "the", "and", "for", "that", "this", "with", "you", "your", "him", "her", "they",
    "are", "was", "has", "have", "but", "not", "his", "she", "about", "just", "now",
}

_WORD = re.compile(r"[a-z0-9']+")


def tokens(text: str) -> set[str]:
    """`ivp:235`: three characters or more, stop words out."""
    return {
        w
        for w in _WORD.findall((text or "").lower())
        if len(w) >= 3 and w not in STOP
    }


#: The hash's length, the same 16 hex characters `candidates.REF_CHARS` uses
#: for `agenda_ref`, so the two opaque ids on a `social` row read as the same
#: kind of thing and neither is mistaken for the other's.
KEY_CHARS = 16


def topic_key(text: str) -> str:
    """One topic's identity: the sha256 of its referent tokens, sorted.

    SORTED, so word order is not part of the identity -- "the dozing and waking
    cycle" and "waking and dozing, that cycle" are one topic and 309's two
    sibling arms differ by exactly that kind of re-ordering.

    `""` WHEN THERE ARE NO TOKENS, and the callers read that as "this want has
    no topic identity" rather than as a key.  An item whose text is punctuation
    or stop words would otherwise share one key with every other such item, and
    cooling one would cool them all.
    """
    words = tokens(text)
    if not words:
        return ""
    return hashlib.sha256(" ".join(sorted(words)).encode("utf-8")).hexdigest()[:KEY_CHARS]


def containment(a: set[str], b: set[str]) -> float:
    """|a & b| / |smaller|. `curiosity.containment`'s rule, and its reason: a
    short realization fully inside a longer one is a duplicate of it, and
    Jaccard would score that pair low for the length difference alone.

    Re-spelled here rather than imported from `mind/curiosity.py` because that
    module imports `residents`, which `loom` -- this function's one caller --
    already imports; the import is legal but the cycle it opens is not worth a
    four-line function.  Held equal to curiosity's by
    `test_310_a_topic_he_does_not_answer_cools_off.py`.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


#: **RESULTS 309 OPTION 1's THRESHOLD, A STARTING VALUE.** 0.6 containment of
#: referent tokens: three fifths of the shorter realization's content words are
#: in the longer one.  Chosen and not measured, like every other section 7
#: starting value, and the number to move first if the arm cap fills with
#: near-duplicates again or a genuinely new thought is refused.  What it is
#: sized against: 309 section 3's two sibling arms, armed 15 and 30 minutes
#: apart from one evening's material, "say the same thing in different words".
NEAR_DUPLICATE = 0.6
#: `loom.apply`'s refusal reason for one. A ledger vocabulary word, not prose.
WHY_NEAR_DUPLICATE = "near duplicate"


def near_duplicate(text: str, others: Mapping[str, str],
                   *, threshold: float = NEAR_DUPLICATE) -> tuple[str, float] | None:
    """The live arm this realization duplicates, and by how much. `None` if new.

    `others` is `{key: question}` -- the faculty's own live arms, which is the
    population 309 found the duplicates inside (four runs in an hour over one
    evening's material).  The HIGHEST-scoring match is returned, not the first,
    so the row names the arm a reader would name.
    """
    mine = tokens(text)
    if not mine:
        return None
    best: tuple[str, float] | None = None
    for key, question in (others or {}).items():
        score = containment(mine, tokens(str(question or "")))
        if score < threshold:
            continue
        if best is None or score > best[1]:
            best = (str(key), score)
    return best


# ---------------------------------------------------------------- the cooling

#: The multiplier floor. A want cooled twice is worth a quarter of what it was
#: and no less: design 3.5's cooling is "it probably does not matter much", not
#: "it is gone", and a floor of 0 would make the want unreachable for ever
#: through the one path (its value) that could ever bring it back.
FLOOR = 0.25
#: Halved per unanswered raise, which is Ryan's own word for it.
STEP = 0.5
#: **THE RECOVERY IS MULTIPLICATIVE, THE MIRROR OF THE COOLING**: the stored
#: factor DOUBLES every half-life until it reaches 1.0, so one unanswered raise
#: is fully forgiven after a day and two after two.  The alternative shape --
#: decaying the DEFICIT back toward 1.0 with the same half-life -- leaves 0.875
#: after two days from a single cool, which is neither "decayed back to full
#: over about a day" nor within brief 310 step 6's 5 %.  Symmetry is also what
#: makes it legible: the robot forgets a snub at exactly the rate it took it.
HALFLIFE_S = 86400.0

STATE_KEY = "cooling"
PENDING_KEY = "cooling_pending"
#: Pending checks are bounded like every other list in this family. One per
#: raise with words, each settled within a `collect` of its window's close, so
#: 64 is a ceiling on a wiring fault rather than a cut on the real traffic
#: (309 measured 23 raises in 48 h).
PENDING_CAP = 64

#: The window a reply has to arrive in. `residents.OUTCOME_HORIZON_S`'s 180 s,
#: the voiced-curiosity horizon already in the tree -- RE-SPELLED and not
#: imported, because `mind/residents.py` is a 1,600-line module that imports
#: half of `mind/` and this one is read by `agenda`, which it imports.  Held
#: equal to it by this task's test, the bargain `brain/row_keys.py` and
#: `perception/row_keys.py` strike.
#:
#: **IT IS A STARTING VALUE AND 309 DID NOT MEASURE THE GAP IT IS FOR.** Brief
#: 310's design says to re-set it from 309's measured gap distribution; 309's
#: amendment replaced that step with the four option builds and took no such
#: distribution, so this stays at the horizon the tree already had.  The read
#: that would move it: the gap from an `agenda.raised` row to his next
#: `source IN ('voice','web')` turn, over the raises this build now logs.
WINDOW_S = 180.0

#: BRIEF 440: his reply inside this many seconds of a raise that named a
#: curiosity by its key answers that curiosity (`settle`'s `asked`). Inside
#: `WINDOW_S`, so the check that judges the reply is the one that carries it.
ASKED_WINDOW_S = 60.0

EVENT_COOLED = "agenda.cooled"
EVENT_ANSWERED = "agenda.answered"


def _rows(state: Mapping[str, Any]) -> dict[str, Any]:
    table = state.get(STATE_KEY)
    return dict(table) if isinstance(table, Mapping) else {}


def factor(state: Mapping[str, Any], key: str, *, now: float) -> float:
    """This topic's multiplier NOW: 1.0 when nothing is cooling it.

    The stored factor is what the last cooling wrote; this is that factor
    recovered to `now`.  Readers never use the stored number -- the agenda's
    two readers and any census have to agree with what the next cooling will
    write, which is `curiosity.effective_salience`'s rule in a second place.
    """
    if not key:
        return 1.0
    row = _rows(state).get(key)
    if not isinstance(row, Mapping):
        return 1.0
    stored = min(max(as_float(row.get("factor"), 1.0), FLOOR), 1.0)
    if stored >= 1.0:
        return 1.0
    dt = max(0.0, float(now) - as_float(row.get("cooled_ts"), float(now)))
    return min(1.0, stored * 2.0 ** (dt / HALFLIFE_S))


def unanswered(state: Mapping[str, Any], key: str) -> int:
    """How many raises of this topic went unanswered, for a frame and a row."""
    row = _rows(state).get(key)
    return as_int(row.get("unanswered")) if isinstance(row, Mapping) else 0


def raised_today(state: Mapping[str, Any], key: str, *, now: float,
                 tz: str = DEFAULT_TZ) -> int:
    """How many times this topic was raised in words today. A COUNT, step 5's.

    The day comes from `now`'s stamp and not from `date.today()`, the same rule
    `agenda.mark_raised` follows and for the same reason: a test that asked the
    clock would fail for seven hours a day on this box.
    """
    row = _rows(state).get(key)
    if not isinstance(row, Mapping) or row.get("day") != local_date(now, tz):
        return 0
    return as_int(row.get("raises"))


def _put(state: dict[str, Any], key: str, row: Mapping[str, Any]) -> dict[str, Any]:
    table = _rows(state)
    table[key] = dict(row)
    state[STATE_KEY] = table
    return state


def cool(state: dict[str, Any], key: str, *, now: float) -> dict[str, Any]:
    """Halve this topic's factor, floored, and count the unanswered raise.

    Halving the STORED factor and not the recovered one: the recovery has
    already been credited by the time this is called (the raise that went
    unanswered happened after it), so compounding the two would cool a topic
    twice for one silence.
    """
    old = _rows(state).get(key)
    old = old if isinstance(old, Mapping) else {}
    row = {
        **old,
        "factor": round(max(FLOOR, as_float(old.get("factor"), 1.0) * STEP), 6),
        "unanswered": as_int(old.get("unanswered")) + 1,
        "cooled_ts": round(float(now), 3),
    }
    _put(state, key, row)
    return row


def clear(state: dict[str, Any], key: str, *, now: float) -> dict[str, Any]:
    """A reply inside the window: the cooling for this topic is gone AT ONCE.

    Not decayed back and not halved the other way -- design 3.5's clause is
    "a reply from him within the response window clears the cooling for that
    subject at once", and a topic he just took up is not a topic he is cool on.
    The day's raise count SURVIVES, because it is a different fact (step 5's
    frame asks "what did you already say today", not "what is cool").
    """
    old = _rows(state).get(key)
    old = old if isinstance(old, Mapping) else {}
    row = {**old, "factor": 1.0, "unanswered": 0, "cooled_ts": round(float(now), 3)}
    _put(state, key, row)
    return row


# ------------------------------------------------------- the response watcher


def _pending(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    got = state.get(PENDING_KEY)
    return [dict(p) for p in got if isinstance(p, Mapping)] if isinstance(got, list) else []


def _turn_cursor(store: Any) -> int:
    """The newest `turns` id, so the watcher reads FORWARD from the raise.

    An id cursor and not a timestamp range: `turns.ts` is an ISO string and
    `store.query`'s `where` compares scalars, so a range read would be a second
    date parser; the mining path next door (`brain/mind_loop/residents.py`)
    takes the same cursor for the same reason.  The window is still applied, on
    each row's own `ts`, below.
    """
    try:
        rows = store.query("turns", order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - the watcher never costs the raise
        log.warning("cooling: the turn cursor could not be read", exc_info=True)
        return 0
    return as_int(rows[0].get("id")) if rows else 0


def note_raise(store: Any, state: dict[str, Any], *, key: str, ident: str,
               origin: str = "", session_id: str = "", now: float,
               window_s: float = WINDOW_S, tz: str = DEFAULT_TZ,
               family: str = "", curiosity: str = "",
               goal: str = "") -> dict[str, Any] | None:
    """A want was raised IN WORDS: count the day's raise and arm one check.

    Returns the pending check, or `None` when there is nothing to watch (no
    topic key).  Called from the one site that already knows the robot spoke --
    `social/perform.py`'s `_mark_raised`, gated on `spoke` -- so a remark that
    was admitted and then answered `STAY_SILENT` arms nothing, which is the
    same bargain 213 struck for the same-day mark.
    """
    if not key:
        return None
    row = _rows(state).get(key)
    row = dict(row) if isinstance(row, Mapping) else {}
    today = local_date(now, tz)
    row["raises"] = (as_int(row.get("raises")) + 1) if row.get("day") == today else 1
    row["day"] = today
    row.setdefault("factor", 1.0)
    row.setdefault("unanswered", 0)
    _put(state, key, row)
    check = {
        "key": key,
        "ident": str(ident or ""),
        "origin": str(origin or ""),
        "session_id": str(session_id or ""),
        "raised_ts": round(float(now), 3),
        "due_ts": round(float(now) + float(window_s), 3),
        "window_s": round(float(window_s), 1),
        "cursor": _turn_cursor(store),
    }
    #: BRIEF 368: the subject family the agenda moves when this settles.
    if family:
        check["family"] = str(family)
    #: BRIEF 440: the curiosity the raise named by its key, so his reply can
    #: answer it. Only a `curiosity.<slug>` key: any other store key is not a
    #: question that can close.
    curiosity = str(curiosity or "")
    if curiosity.startswith("curiosity."):
        check["curiosity"] = curiosity
    #: BRIEF 441: the goal the raise named by its id, so his reply reaches its
    #: log through this same join.
    goal = str(goal or "").strip()
    if goal:
        check["goal"] = goal
    pending = [p for p in _pending(state) if p.get("key") != key]
    pending.append(check)
    state[PENDING_KEY] = pending[-PENDING_CAP:]
    return check


#: How far back a settle reads. One window's worth of his turns cannot plausibly
#: be more than this, and the cursor already bounds the read from below.
SETTLE_SCAN = 200


def _answered(store: Any, check: Mapping[str, Any], *,
              his_sources: Sequence[str]) -> bool:
    """Did a turn of HIS land inside this check's window? (`_reply`, as a bool.)"""
    return _reply(store, check, his_sources=his_sources) is not None


def _reply(store: Any, check: Mapping[str, Any], *,
           his_sources: Sequence[str]) -> Mapping[str, Any] | None:
    """His first turn inside this check's window, or None.

    **THE POPULATION IS THE RULE'S, NOT THIS MODULE'S CHOICE** (CLAUDE.md,
    EVIDENCE): `role='user'` AND `source IN ('voice','web')`, on the raise's own
    session.  `role='user'` alone is not "Ryan said this" -- migration 0020
    gives the social layer `role='user'` rows with `source='social'`, the
    robot's own impulses, and two readers have already reset his quiet timer on
    the robot talking to itself.  The pair is handed in rather than spelled
    here, so this is not a fourth spelling of it.

    **THE DECISION ENGINE'S "DID THAT REPLY LAND" IS NOT CONSULTED**, by brief
    310 step 3: a reply is a reply.  Whether he answered the SUBJECT rather than
    merely speaking is the later refinement, and it is named in results as such.
    """
    raised = as_float(check.get("raised_ts"))
    due = as_float(check.get("due_ts"))
    session = str(check.get("session_id") or "")
    try:
        rows = store.query("turns", where={"role": "user",
                                           "id": {">": as_int(check.get("cursor"))}},
                           order="id asc", limit=SETTLE_SCAN)
    except Exception:  # noqa: BLE001 - a failed read is not an answer
        log.warning("cooling: the window could not be read", exc_info=True)
        return None
    for row in rows:
        if row.get("source") not in tuple(his_sources):
            continue
        if session and str(row.get("session_id") or "") != session:
            continue
        at = epoch(row.get("ts"))
        if at is None or at < raised or at > due:
            continue
        return row
    return None


def _asked(check: Mapping[str, Any], reply: Mapping[str, Any] | None) -> dict[str, Any]:
    """BRIEF 440: the curiosity his reply answered, or {}.

    Only when the raise named a curiosity and his first turn after it landed
    inside `ASKED_WINDOW_S`; the words and the turn id are what the agenda
    resolves it with.

    BRIEF 441: ONE JOIN, TWO LEDGERS. A raise that named a goal gets the same
    reading under `goal`, with the reply's own instant (`at`) for its log
    entry; `curiosity` is present only when the raise named one, so
    `agenda.resolve_asked` reads exactly what it read before.
    """
    key = str(check.get("curiosity") or "")
    goal = str(check.get("goal") or "")
    if not (key or goal) or reply is None:
        return {}
    at = epoch(reply.get("ts"))
    if at is None or at - as_float(check.get("raised_ts")) > ASKED_WINDOW_S:
        return {}
    out: dict[str, Any] = {"turn_id": as_int(reply.get("id")),
                           "text": str(reply.get("text") or "")}
    if key:
        out["curiosity"] = key
    if goal:
        out["goal"] = goal
        out["at"] = round(float(at), 3)
    return out


def log_cooling(store: Any, event: str, *, source: str, key: str, factor: float,
                unanswered_n: int, window_s: float, origin: str = "",
                now: float) -> None:
    """One ledger row per settled check. Never raises, never the words.

    `key` is the referent-token hash and carries no text, which is why it may
    go on a `social` row at all -- the same bargain `agenda_ref` strikes.
    """
    row: dict[str, Any] = {
        "event": event,
        "topic_key": str(key),
        "factor": round(float(factor), 6),
        "unanswered": int(unanswered_n),
        "window_s": round(float(window_s), 1),
        "at": round(float(now), 3),
    }
    if origin:
        row["origin"] = origin
    try:
        append_ledger(store, source, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the cooling
        log.warning("cooling: the %s row was not written", event, exc_info=True)


def settle(store: Any, state: dict[str, Any], *, now: float,
           his_sources: Sequence[str], ledger_source: str = LEDGER_SOURCE
           ) -> list[dict[str, Any]]:
    """Every check whose window has closed, judged. Returns what it settled.

    A check whose window is still open STAYS PENDING, so a collect that runs
    inside the window neither cools nor clears.  With no `his_sources` handed
    in nothing is settled at all and the checks stay on the list -- a wiring
    fault then shows as `pending` growing in the `agenda_collect` row rather
    than as a cooling that quietly never fires.
    """
    pending = _pending(state)
    if not pending:
        return []
    if not tuple(his_sources):
        log.warning("cooling: %d checks are pending and no source vocabulary was "
                    "handed in; nothing was settled", len(pending))
        return []
    keep: list[dict[str, Any]] = []
    settled: list[dict[str, Any]] = []
    for check in pending:
        if float(now) < as_float(check.get("due_ts")):
            keep.append(check)
            continue
        key = str(check.get("key") or "")
        if not key:
            continue
        window = as_float(check.get("window_s"), WINDOW_S)
        reply = _reply(store, check, his_sources=his_sources)
        asked = _asked(check, reply)
        if reply is not None:
            row = clear(state, key, now=now)
            event = EVENT_ANSWERED
        else:
            row = cool(state, key, now=now)
            event = EVENT_COOLED
        log_cooling(store, event, source=ledger_source, key=key,
                    factor=as_float(row.get("factor"), 1.0),
                    unanswered_n=as_int(row.get("unanswered")),
                    window_s=window, origin=str(check.get("origin") or ""), now=now)
        settled.append({"event": event, "key": key, **row,
                        #: BRIEF 368: what `agenda.apply_settled` reads.
                        "family": str(check.get("family") or ""),
                        "raised_ts": as_float(check.get("raised_ts")),
                        #: BRIEF 440: what `agenda.resolve_asked` reads.
                        "asked": asked})
    state[PENDING_KEY] = keep
    return settled


def prune(state: dict[str, Any], keys: Sequence[str]) -> dict[str, Any]:
    """Keep only the topics in `keys` (plus anything still pending).

    The agenda's sweep calls this with the keys its live items hold, so the
    table cannot grow for the life of the store.  A topic whose factor is back
    at 1.0 and whose day is not today holds nothing worth keeping, and dropping
    it is the same thing as holding it: `factor` answers 1.0 either way.
    """
    live = {str(k) for k in keys if k}
    live |= {str(p.get("key")) for p in _pending(state) if p.get("key")}
    table = {k: v for k, v in _rows(state).items() if k in live}
    state[STATE_KEY] = table
    return state


__all__ = [
    "EVENT_ANSWERED",
    "EVENT_COOLED",
    "FLOOR",
    "HALFLIFE_S",
    "KEY_CHARS",
    "NEAR_DUPLICATE",
    "PENDING_CAP",
    "PENDING_KEY",
    "STATE_KEY",
    "STEP",
    "STOP",
    "WHY_NEAR_DUPLICATE",
    "WINDOW_S",
    "clear",
    "containment",
    "cool",
    "factor",
    "log_cooling",
    "near_duplicate",
    "note_raise",
    "prune",
    "raised_today",
    "settle",
    "tokens",
    "topic_key",
    "unanswered",
]
