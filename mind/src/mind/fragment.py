"""BRIEF 803: A FRAGMENT OF HIS IS CLARIFIED IN THE EXCHANGE IT WAS HEARD IN,
OR NEVER. personality.md 3.4 (the agenda and its writers) and 6.2 (curiosity).

Ryan's ruling on the remark of 2026-12-05T04:31:28Z ("Ryan, did you ever get
to the game thing from this afternoon? The ask got cut off and I never heard
the rest."), raised from a curiosity's detail that rested on his turn 37641,
"How about": "we should try to prevent questions about small fragments of
words, these things make sense to clarify in the immediate moment, not days
later".

So NOTHING THAT OUTLIVES THE EXCHANGE IS MINTED ON A FRAGMENT: a curiosity, a
detail on one (a topic's work), a loom or reverie arm, a follow-up, an item
of the thread note carried past the talk, an agenda item or a goal whose
ground is a turn of his that was cut off or incomplete is refused at its
mint, and the refusal is counted on a row (`REFUSED_EVENT`, or the site's own
refusal row where it has one). The reply to that turn may still ask what he
meant, then and there: nothing here touches the reply.

THE TEST IS HOW THE TURN ENDED, read from the turn's own record (`ending`),
never an age, a count or a timer:

* `from_partial` -- the commit watchdog closed the turn from the streaming
  pass's last partial (`turn_marks.from_partial`, written by 803);
* `barge` -- the turn's own `turn_marks` row ended on a barge, or its
  `turn_cut` window saw a second commit land (`recommits`);
* `socket` -- the socket closed under the turn (`turn_marks.reason`
  `closed`), or the cut window's audio stopped before it closed (`short`
  holds `post`: the shell stopped delivering);
* `turn_cut` -- he was still voiced after the commit went out: a frame of the
  `turn_cut` window after `commit_index` at or over its `vad_threshold`;
* `head_only` -- the two listens' settle kept a head only: the text the turn
  carries is a proper word-prefix of the other listen's text;
* `mid_clause` -- his words end mid-clause: no closing mark and a last word
  that cannot end one ("How about", "the", "and", "I was").

`ground_turns` reads the turn ids a ground carries in any of the spellings
the minting sites hand over (`turn 37641`, `turn:37641`, `t37641`, a
`{"table": "turns", "id": ...}` cite, a turns row, an int); `cut_ground` is
the first of them that is his and a fragment.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any

from .common import append_ledger, epoch, is_his_words, iso

log = logging.getLogger("mind.fragment")

WRITER = "mind.fragment"
#: The refusal's row: one per refused mint, the site, his turn and how it
#: ended. `route` is the inner life's own lane and no recall source, so a
#: refusal is never put in front of the model as a memory.
LEDGER_SOURCE = "route"
REFUSED_EVENT = "fragment.refused"

#: How the turn ended (`ending`), in the order they are read.
FROM_PARTIAL = "from_partial"
BARGE = "barge"
SOCKET = "socket"
TURN_CUT = "turn_cut"
HEAD_ONLY = "head_only"
MID_CLAUSE = "mid_clause"
ENDINGS: tuple[str, ...] = (FROM_PARTIAL, BARGE, SOCKET, TURN_CUT, HEAD_ONLY, MID_CLAUSE)

#: The minting sites, as the refusal row names them.
SITE_DETAIL = "inner_life.detail"
SITE_WONDER = "inner_life.wonder"
SITE_IDEA = "inner_life.idea"
SITE_NOTE_CURIOSITY = "note_curiosity"
SITE_ARM = "loom"
SITE_PREOCCUPATION = "preoccupation"
SITE_FOLLOWUP = "followup"
SITE_THREAD_NOTE = "thread_note"
SITE_AGENDA = "agenda"
SITE_GOAL = "goal"
SITES: tuple[str, ...] = (SITE_DETAIL, SITE_WONDER, SITE_IDEA, SITE_NOTE_CURIOSITY,
                          SITE_ARM, SITE_PREOCCUPATION, SITE_FOLLOWUP, SITE_THREAD_NOTE,
                          SITE_AGENDA, SITE_GOAL)

#: The gateway's rows of the turn's record (`brain.row_keys`' spellings:
#: `TURN_MARKS_EVENT`, `TURN_CUT_EVENT`, `MARKS_FROM_PARTIAL`; held equal by
#: test, as mind does not import brain).
GATEWAY_SOURCE = "gateway"
MARKS_EVENT = "turn_marks"
CUT_EVENT = "turn_cut"
ADMITTED_EVENT = "turn_admitted"
FROM_PARTIAL_FIELD = "from_partial"
#: A `turn_marks` reason that is a barge, and one that is the socket going.
BARGE_REASONS = frozenset({"barge", "barge_in"})
SOCKET_REASONS = frozenset({"closed"})
#: The span around his turn's stamp its gateway rows are looked for in: a
#: join window on the `(source, ts)` index, not an age of anything.
RECORD_BEFORE_S = 30.0
RECORD_AFTER_S = 60.0

#: Words no clause ends on: articles, possessives, conjunctions, prepositions
#: that need an object, auxiliaries and modals, subject pronouns, wh-words.
#: Particles that can close a clause ("turn it on", "come in", "I know that",
#: "I think so", "thank you") are deliberately not here.
_DANGLING = frozenset("""
a an the my your his her our their its
and or but nor because if than whether although unless
of with without about from for to into onto at by as toward towards
across through between among upon via per
is are was were am be been being can could would should will shall may
might must do does did has have had
i we they he she
how what when where why which who whose whom
gonna wanna gotta
um uh er erm
""".split())
_CLOSED = re.compile(r"[.?!…\"”)\]]\s*$")
_TRAILING = re.compile(r"(?:\.\.\.|…|-|—|–|,|;|:)\s*$")
_WORD = re.compile(r"[A-Za-z']+")


def ends_mid_clause(text: Any) -> bool:
    """Do these words end mid-clause? A trailing dash, ellipsis or comma does;
    otherwise no closing mark and a last word no clause ends on. Pure."""
    words = " ".join(str(text or "").split())
    if not words:
        return False
    if _TRAILING.search(words):
        return True
    if _CLOSED.search(words):
        return False
    found = _WORD.findall(words)
    return bool(found) and found[-1].lower().strip("'") in _DANGLING


def _bare(text: Any) -> list[str]:
    return [w.lower().strip("'") for w in _WORD.findall(str(text or ""))]


def head_only(carried: Any, first: Any, second: Any) -> bool:
    """Did the settle keep a head only? The text the turn carries is a proper
    word-prefix of the other listen's text. Pure."""
    have = _bare(carried)
    if not have:
        return False
    for other in (first, second):
        words = _bare(other)
        if len(words) > len(have) and words[:len(have)] == have:
            return True
    return False


def voiced_after_commit(cut: Mapping[str, Any]) -> bool:
    """Was he still voiced after the commit? A frame of the `turn_cut` window
    after `commit_index` at or over its `vad_threshold`. Pure."""
    prob = cut.get("prob")
    if not isinstance(prob, list):
        return False
    try:
        at = int(cut.get("commit_index"))
        bar = float(cut.get("vad_threshold"))
    except (TypeError, ValueError):
        return False
    if at < 0 or bar <= 0.0:
        return False
    return any(isinstance(p, (int, float)) and float(p) >= bar for p in prob[at + 1:])


def judge(text: Any, *, marks: Mapping[str, Any] | None = None,
          cut: Mapping[str, Any] | None = None) -> str:
    """How a turn of his with these words and these gateway rows ended: one of
    `ENDINGS`, or "" for a whole turn. Pure."""
    marks = marks if isinstance(marks, Mapping) else {}
    cut = cut if isinstance(cut, Mapping) else {}
    if marks.get(FROM_PARTIAL_FIELD) is True:
        return FROM_PARTIAL
    if str(marks.get("reason") or "") in BARGE_REASONS or _int(cut.get("recommits")) > 0:
        return BARGE
    short = cut.get("short")
    if str(marks.get("reason") or "") in SOCKET_REASONS or (
            isinstance(short, list) and "post" in short):
        return SOCKET
    if voiced_after_commit(cut):
        return TURN_CUT
    if head_only(text, marks.get("first_text"), marks.get("second_text")):
        return HEAD_ONLY
    if ends_mid_clause(text):
        return MID_CLAUSE
    return ""


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _turn(store: Any, ident: Any) -> dict[str, Any] | None:
    try:
        rows = store.query("turns", where={"id": int(ident)}, limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is no ground
        return None
    return dict(rows[0]) if rows else None


def _payload(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, (str, bytes)):
        import json

        try:
            got = json.loads(raw)
        except ValueError:
            return None
        return got if isinstance(got, dict) else None
    return None


def _shift(ts: Any, seconds: float) -> str:
    at = epoch(ts)
    return iso(at + seconds) if at is not None else ""


def records(store: Any, row: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The turn's own gateway rows, `(turn_marks, turn_cut)`, each {} when it
    has none. The cut row joins by `run_id` (`row_keys.CUT_RUN_ID`, "the join
    to turns") and carries `turn_marks_id`; a marks row is read by that id,
    else by `run_id`. Never raises."""
    run = str(row.get("run_id") or "")
    read_sql = getattr(store, "read_sql", None)
    if not run or read_sql is None:
        return {}, {}
    lo, hi = _shift(row.get("ts"), -RECORD_BEFORE_S), _shift(row.get("ts"), RECORD_AFTER_S)
    if not lo or not hi:
        return {}, {}
    try:
        got = read_sql(
            "SELECT id, json FROM ledger WHERE source = ? AND ts >= ? AND ts <= ? "
            "AND json_extract(json, '$.event') IN (?, ?) "
            "AND json_extract(json, '$.run_id') = ? ORDER BY id",
            (GATEWAY_SOURCE, lo, hi, MARKS_EVENT, CUT_EVENT, run))
    except Exception:  # noqa: BLE001 - an unread record judges by the words
        log.warning("fragment: the turn's record was not read", exc_info=True)
        return {}, {}
    marks: dict[str, Any] = {}
    cut: dict[str, Any] = {}
    #: A `turn_marks` row under the run's id that heard no words is the
    #: REPLY's (its socket's own end: a barge of his into it, a TTS cancel),
    #: never how his turn ended; his turn's row carries his words.
    for r in got or ():
        body = _payload(r[1])
        if not body:
            continue
        if body.get("event") == CUT_EVENT and not cut:
            cut = body
        elif body.get("event") == MARKS_EVENT and not marks \
                and _int(body.get("transcript_words")) > 0:
            marks = body
    marks_id = cut.get("turn_marks_id")
    if isinstance(marks_id, int) and not isinstance(marks_id, bool):
        try:
            got = read_sql("SELECT json FROM ledger WHERE id = ?", (int(marks_id),))
            body = _payload(got[0][0]) if got else None
            if body and body.get("event") == MARKS_EVENT:
                marks = body
        except Exception:  # noqa: BLE001
            log.warning("fragment: the turn's marks row was not read", exc_info=True)
    return marks, cut


def ending(store: Any, turn: Any) -> str:
    """How a turn of HIS ended, read from its own record: one of `ENDINGS`,
    or "" for a whole turn or a row that is not his words. `turn` is a turns
    row or its id. Never raises."""
    try:
        row = dict(turn) if isinstance(turn, Mapping) else _turn(store, turn)
        if not row or "role" not in row:
            row = _turn(store, (row or {}).get("id")) if row else None
        if not row or not is_his_words(row):
            return ""
        marks, cut = records(store, row)
        return judge(row.get("text"), marks=marks, cut=cut)
    except Exception:  # noqa: BLE001 - a turn that cannot be judged is not refused
        log.warning("fragment: the turn was not judged", exc_info=True)
        return ""


_TURN_TEXT = re.compile(r"\bturns?[\s:#]*(\d+)\b|\bt(\d+)\b", re.IGNORECASE)


def ground_turns(refs: Any) -> list[int]:
    """Every turn id a ground carries, first-seen order: `turn 37641`,
    `turn:37641`, `t37641`, a `{"table": "turns", "id": ...}` cite, a turns
    row (`role` present), an int, or any iterable of those. Pure."""
    out: list[int] = []

    def add(n: Any) -> None:
        try:
            v = int(n)
        except (TypeError, ValueError):
            return
        if v > 0 and v not in out:
            out.append(v)

    def walk(ref: Any) -> None:
        if ref is None or isinstance(ref, bool):
            return
        if isinstance(ref, int):
            add(ref)
        elif isinstance(ref, str):
            for m in _TURN_TEXT.finditer(ref):
                add(m.group(1) or m.group(2))
        elif isinstance(ref, Mapping):
            if ref.get("table") == "turns" or "role" in ref:
                add(ref.get("id"))
            elif "ref" in ref or "source" in ref:
                walk(ref.get("ref"))
                walk(ref.get("source"))
        elif isinstance(ref, Iterable):
            for r in ref:
                walk(r)
        else:
            walk(getattr(ref, "ref", None))
            walk(getattr(ref, "source", None))

    walk(refs)
    return out


def cut_ground(store: Any, refs: Any) -> tuple[int, str] | None:
    """The first turn of his among `refs` that is a fragment, as
    `(turn id, how it ended)`, or None. Never raises."""
    for ident in ground_turns(refs):
        how = ending(store, ident)
        if how:
            return ident, how
    return None


def refuse(store: Any, *, site: str, turn_id: int, how: str, now: float | None = None,
           key: str = "", writer: str = WRITER) -> int | None:
    """THE REFUSAL, COUNTED ON A ROW: one `fragment.refused` row naming the
    site, his turn and how it ended (never his words). Never raises."""
    import time

    at = time.time() if now is None else float(now)
    try:
        return append_ledger(store, LEDGER_SOURCE, {
            "event": REFUSED_EVENT, "site": str(site), "turn_id": int(turn_id),
            "ending": str(how), **({"key": str(key)} if key else {}),
            "at": round(at, 3), "ts": iso(at)}, writer=writer)
    except Exception:  # noqa: BLE001 - accounting never costs the refusal
        log.warning("fragment: the refusal row was not written", exc_info=True)
        return None


def refused_on(store: Any, *, site: str, refs: Any, now: float | None = None,
               key: str = "", writer: str = WRITER) -> tuple[int, str] | None:
    """`cut_ground`, and the refusal's row when it finds one: the one call a
    minting site makes. None when the ground is whole. Never raises."""
    found = cut_ground(store, refs)
    if found is not None:
        refuse(store, site=site, turn_id=found[0], how=found[1], now=now, key=key,
               writer=writer)
    return found


__all__ = [
    "BARGE", "ENDINGS", "FROM_PARTIAL", "HEAD_ONLY", "LEDGER_SOURCE", "MID_CLAUSE",
    "REFUSED_EVENT", "SITES", "SOCKET", "TURN_CUT", "cut_ground", "ending",
    "ends_mid_clause", "ground_turns", "head_only", "judge", "records", "refuse",
    "refused_on", "voiced_after_commit",
]
