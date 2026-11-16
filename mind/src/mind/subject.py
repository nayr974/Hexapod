"""Brief 500: a subject it has just raised is harder to raise again.

Decision 189 (Ryan, 2026-11-16: "I do find it got fixated on one topic (magic
card sleeves) and kept bringing it up multiple times"). Step 0
(`bench/500/step0.md`): 17 lines on his sleeves since 2026-11-15 00:00Z,
offered by four different doors -- arrival greetings, curiosities and topics
about the sleeves, curiosities on OTHER things that the prompt steered onto
them, and the focus goal's own sleeve question in the prompt. No door priced
what another door had just said, so each one said it again.

THE MEASURE is the words a line says (`words`): content words of four letters
or more, a light stem (`sleeve`, `sleeves`, `sleeving` are one word), the
bracket tags (`[EMOTION:..]`) and his name out. Two texts are on one subject
when they share `MIN_SHARED` of them (`on_subject`); two questions for him
are one when they share `QUESTION_MIN_SHARED` (`same_question`).

THE RECORD is the conversation itself: every robot line in the live session
(`turns`, role `assistant`) and his turns there (`HIS_SOURCES`), read by
`lines_of` -- so a greeting, an unprompted remark and a reply all count, by
whatever door they came. A robot line is NOT the robot raising a subject when
the turn of his it answered was on it (`his_before`); his first turn after a
line, before the robot speaks again, is his TAKE-UP of it (`answered_at`);
any later turn of his on the subject is him raising it himself, and CLEARS
the line.

THE PRESSURE (`pressure_on`) is 477's shape for each line whose words meet an
offer's on the subject: `W_SUBJECT` at the line, halving every `SUBJECT_HL_S`
while he did not take it up and every `SUBJECT_ANSWERED_HL_S` from his
take-up; nothing from a cleared line. Decisions 83 and 187: no count and no
timer -- it is a term on the one gate's floor (`brain.social.moment.Gate.
decide`, held as `SUBJECT_BAR`), a strong want clears it, and an offer on a
different subject pays none, so the effect is variety and not silence.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import epoch
from .common import pressure as common_pressure

log = logging.getLogger("mind.subject")

#: WORKING VALUES (brief 500's DONE gives them). A fresh line on the subject
#: adds `W_SUBJECT` to the next spoken offer on it: over a finding's 9.0 plus
#: a full want's banked pressure against rung 4's 8.0, so it waits. Ignored it
#: halves every 4 h (a sleeve line at 19:52Z still weighs 3 at 03:52Z);
#: taken up, every 30 min (477's said term falls the same way, 6x faster).
W_SUBJECT = 12.0
SUBJECT_HL_S = 4 * 3600.0
SUBJECT_ANSWERED_HL_S = 1800.0
#: A line's part under this is not read at all; the look-back is where a fresh
#: ignored line falls to it (about 32 h).
SUBJECT_PRUNE = 0.05
LOOKBACK_S = SUBJECT_HL_S * math.log2(W_SUBJECT / SUBJECT_PRUNE)
#: How many of the newest live-session turns one read takes (overheard rows
#: excluded by the query).
SCAN = 400
#: A line and an offer are on one subject when they share this many content
#: words. ONE: step 0's sleeve lines share one word with the sleeve offers
#: ("How's the sleeve marathon going?"), and a stray match costs a pressure,
#: never a refusal. Replayed on step 0's turns, no offer on his other
#: subjects (Roon, VG, the houseplant) met a sleeve line.
MIN_SHARED = 1
#: Two QUESTIONS are one question when they share this many (brief 500 (2),
#: `goals.ask_mates`): 497's `ASK_MIN_SHARED`.
QUESTION_MIN_SHARED = 2
#: The term's name on the gate's decision (`held_by`, `subject_by`).
SUBJECT_BAR = "subject"

#: Whose turns are HIS: `brain.row_keys.HIS_TURN_SOURCES`, respelled because
#: `mind` does not import `brain` (`goals.HIS_SOURCES`' precedent).
HIS_SOURCES: tuple[str, ...] = ("voice", "web")
ROLE_HIS = "user"
ROLE_ROBOT = "assistant"

_TAG_RE = re.compile(r"\[[A-Z_]+:[^\]]*\]")
_WORD_RE = re.compile(r"[a-z][a-z0-9']+")
_HIS_NAME_RE = re.compile(r"\bryan(?:'s|s)?\b", re.I)
#: Words that say nothing about WHAT is talked about: the curiosity and
#: cooling stop lists' kind, and the conversational filler a robot line is
#: full of. Kept to words of four letters or more (shorter ones never count).
_STOP = frozenset("""
about after again also always another anything around back been before being
better both came come comes coming could didn't does doesn't doing done down
each else even ever every find first from going gone good gotten have haven't
having here hey just keep kind know last like liked little look looked looking
made make many maybe mean more most much must need never next nice nothing
now okay once only other over pretty probably quite really right said same
says seem seems should since some something still such sure take tell than
that that's them then there these they thing things think this those though
time today tonight told very want wants wanted well went were what what's
when where which while will with without won't would yeah year years your
you're yours ask asks asked asking him his he's turn turns hold holds help
helps goes give gave show call start stop feel felt seen kept leave left move
used using bring brought talk talking mention found different identify
specific prefer prefers explore verify investigate engage learn check confirm
""".split())
_SUFFIXES = ("ings", "ing", "ies", "es", "ed", "s", "e")


def stem(word: str) -> str:
    """A light stem: `sleeves`, `sleeving`, `sleeve` -> `sleev`. Pure."""
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def words(text: object) -> frozenset[str]:
    """The stemmed content words of `text` (four letters or more, the bracket
    tags, his name and `_STOP` out). Pure."""
    body = _HIS_NAME_RE.sub(" ", _TAG_RE.sub(" ", str(text or ""))).lower()
    return frozenset(stem(w) for w in _WORD_RE.findall(body)
                     if len(w) >= 4 and w not in _STOP)


def shared(a: Iterable[str], b: Iterable[str]) -> frozenset[str]:
    """The content words two word sets share. Pure."""
    return frozenset(a) & frozenset(b)


def on_subject(a: Iterable[str], b: Iterable[str], *, least: int | None = None) -> bool:
    """Two word sets on one subject: `least` (default `MIN_SHARED`) shared
    words, and at least one. Pure."""
    need = max(1, MIN_SHARED if least is None else int(least))
    return len(shared(a, b)) >= need


def same_question(a: object, b: object) -> bool:
    """BRIEF 500 (2): two questions for him on one subject
    (`QUESTION_MIN_SHARED` shared content words). Pure."""
    return on_subject(words(a), words(b), least=QUESTION_MIN_SHARED)


def turn_on(turn: object, *subjects: object) -> bool:
    """BRIEF 500 (3): is a turn on the subject named by `subjects` (a goal's
    title and its `subject`)? One shared content word (`MIN_SHARED`). Pure."""
    mine = words(turn)
    if not mine or not subjects:
        return False
    return on_subject(mine, frozenset().union(*(words(s) for s in subjects)))


# ---------------------------------------------------------------- the lines


def lines_of(turns: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The robot's lines from a run of turns, oldest first, each `{at, words,
    his_before, answered_at, later, later_from}`. Pure.

    `turns` are `{ts|at, role, source, text}` in conversation order. A robot
    line keeps the words of the turn of his it answered (`his_before`, the
    newest turn of his before it with no robot line between) so the subjects
    HE raised are not counted against it; `answered_at` is his first turn
    after it before the robot speaks again; his turns after that
    (`later[later_from:]`, each `(at, words)`) are him raising it himself,
    and any one of them on the subject clears the line.
    """
    out: list[dict[str, Any]] = []
    #: His turns, in order, shared by every line: a line reads the ones from
    #: its own index on (`later_from`), so no list is copied per line.
    his: list[tuple[float, frozenset[str]]] = []
    his_open: frozenset[str] = frozenset()
    pending: dict[str, Any] | None = None
    for turn in turns:
        at = _at(turn)
        if at is None:
            continue
        role, source = str(turn.get("role") or ""), str(turn.get("source") or "")
        said = words(turn.get("text"))
        if role == ROLE_ROBOT:
            if not said:
                continue
            pending = {"at": at, "words": said, "his_before": his_open,
                       "answered_at": None, "later": his, "later_from": len(his)}
            out.append(pending)
            his_open = frozenset()
            continue
        if role != ROLE_HIS or source not in HIS_SOURCES:
            continue
        his_open = said
        if pending is not None:
            #: His take-up: not one of the turns that can clear it.
            pending["answered_at"] = at
            pending["later_from"] = len(his) + 1
        his.append((at, said))
        pending = None
    return out


def _at(turn: Mapping[str, Any]) -> float | None:
    raw = turn.get("at")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return epoch(turn.get("ts"))


def pressure_on(lines: Sequence[Mapping[str, Any]], offer: Iterable[str], *,
                now: float) -> tuple[float, list[str]]:
    """BRIEF 500 (1): `(pressure, the shared words)` that what it has said
    leaves on an offer whose content words are `offer`. Pure.

    A line counts when it is on the offer's subject (`on_subject`); its
    subject is the words both say. It counts for nothing when the turn of his
    it answered was on that subject (he raised it) or when a turn of his
    after his take-up is (he raised it again himself). Otherwise
    `common.pressure` at `W_SUBJECT`: `SUBJECT_HL_S` ignored,
    `SUBJECT_ANSWERED_HL_S` from his take-up.
    """
    want = frozenset(offer)
    if not want:
        return 0.0, []
    total, named = 0.0, set()
    for line in lines:
        subject = shared(line.get("words") or (), want)
        if len(subject) < max(1, MIN_SHARED):
            continue
        if shared(line.get("his_before") or (), subject):
            continue
        later = (line.get("later") or [])[int(line.get("later_from") or 0):]
        if any(shared(said, subject) for at, said in later if at <= now):
            continue
        answered = line.get("answered_at")
        part = common_pressure(float(line["at"]), now=now, weight=W_SUBJECT,
                               half_life=SUBJECT_HL_S,
                               answered_at=(float(answered) if answered is not None
                                            and float(answered) <= now else None),
                               answered_half_life=SUBJECT_ANSWERED_HL_S)
        if part < SUBJECT_PRUNE:
            continue
        total += part
        named |= subject
    return total, sorted(named)


def read_turns(store: Any, *, now: float, session: str) -> list[dict[str, Any]]:
    """The live session's robot lines and his turns inside `LOOKBACK_S`,
    oldest first, at most `SCAN`. Raises on a store fault (the caller's
    reading never costs a decision)."""
    since = now - LOOKBACK_S
    marks = ",".join("?" for _ in HIS_SOURCES)
    rows = store.read_sql(
        "SELECT id, ts, role, source, text FROM turns WHERE session_id = ? AND "
        f"(role = ? OR (role = ? AND source IN ({marks}))) "
        "ORDER BY id DESC LIMIT ?",
        (session, ROLE_ROBOT, ROLE_HIS, *HIS_SOURCES, SCAN))
    out = []
    for row in rows:
        item = {k: row[k] for k in ("id", "ts", "role", "source", "text")}
        at = epoch(item["ts"])
        if at is None or at < since:
            continue
        item["at"] = at
        out.append(item)
    out.reverse()
    return out


def newest_turn_id(store: Any, *, session: str = "") -> int | None:
    """The newest turn id of any session, the key a reader's cache is good
    for: `MAX(id)` is the rowid's own end, so no scan; a turn in another
    session costs one needless re-read. Raises on a store fault."""
    del session  # any newer turn invalidates; the read below filters by session
    rows = store.read_sql("SELECT MAX(id) FROM turns")
    value = rows[0][0] if rows else None
    return int(value) if value is not None else None


__all__ = ["HIS_SOURCES", "LOOKBACK_S", "MIN_SHARED", "QUESTION_MIN_SHARED", "SCAN",
           "SUBJECT_ANSWERED_HL_S", "SUBJECT_BAR", "SUBJECT_HL_S", "SUBJECT_PRUNE",
           "W_SUBJECT", "lines_of", "newest_turn_id", "on_subject", "pressure_on",
           "read_turns", "same_question", "shared", "stem", "turn_on", "words"]
