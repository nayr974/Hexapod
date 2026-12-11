"""Episodic memory: L1 days, L2 threads, L3 chapters, and one nightly write.

`docs/rules/mind-faculties.md` s6 (`episodic.py`). The autobiography, in three
levels that answer three different questions: what happened on a day (L1), what
has been going on (L2), and what a season was (L3). Only the nightly pass
writes it, and it writes once per target date.

Why the grounding rules are the interesting part
------------------------------------------------

Two of them, and both exist because a wrong entry here is permanent. "Who
grounding": names from `digest.people` are kept only if perception detected
them **on the digest's date**, and a beat naming a dropped person is removed --
"drops a roster/story bleed before it becomes permanent autobiographical memory
+ a fabricated first_met" (`episodic.py:117-142`). "Apply curation": only
threads the model named in `today_threads`, or brand-new ones, refresh
`last_touched` -- "a stale storyline perpetuates itself every run ... That loop
is what kept a days-gone visitor reading as current".

Episodic is the one faculty the extraction found already grounding on the
digest's date rather than wall-clock now (D3: "Only episodic grounds on the
digest's date, `episodic.py:147,153`"). The port keeps that and gives every
other faculty the same treatment.

What this slice does not have
-----------------------------

`_admit_moments` (`episodic.py:512-538`) admits a moment per first-met person
and per mark, then prunes the three reflective stores. There is no moments
store in task 18 Part B and the reflective stores are Part C's, so the
admission is recorded as a gap and the rest of the pass runs. The nightly
retention it carries ("S1 second-loop store retention, 2026-06-30") belongs
with those stores, not here.

State: `mind.episodic` and `mind.episodic_archive`. Rendered view `STORY.md`.
Ledger source `episodic` (migration 0008).
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from .becoming import (
    FACULTY_TIMEOUT_S,
    call_json,
    record_gap,
    ref_epoch,
    sized_deadline_s,
    speech_counts,
    stamp_integrated,
)
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    clamp,
    iso,
    read_state,
    slug,
    truncate,
    write_state,
)
from .daynotes import in_note_day, note_day_bounds
from .digest import Digest

log = logging.getLogger("mind.episodic")

WRITER = "mind.episodic"
STATE = "mind.episodic"
ARCHIVE_STATE = "mind.episodic_archive"
LEDGER_SOURCE = "episodic"
STATE_VERSION = 1

# --------------------------------------------------------------- constants

#: s6, `episodic.py:161-166`: "was 8, raised 2026-06-14, 'a rich day's digest
#: now runs ~10 events'". Marks ride as `✦` beats.
BEATS_MAX = 12

#: Task 20 A.3. A day earns a speech beat when this share or less of the
#: replies it attempted out loud were heard at all.
#:
#: NEW IN TASK 20, not carried from the rules: `mind-faculties.md` s6 predates
#: `turns.speech_outcome`, so there is no constant to carry verbatim. 0.8 is
#: chosen so that ordinary conversation does not produce a beat -- being talked
#: over once or twice in a day is what talking to someone is -- while a day
#: like 2026-09-06, where 190 of 501 replies were heard (0.38), does. Recorded
#: in `docs/results/20-mind-slice-3.md` against the rules the way F3 was.
SPEECH_BEAT_RATIO = 0.8

#: Below this many attempts the ratio is noise, so no beat is written.
SPEECH_BEAT_MIN_ATTEMPTS = 5

#: How far back the speech beat scans `turns`. The corpus uses the same bound.
TURN_SCAN = 4000
MARK_BULLET = "✦"

#: BRIEF 403 (2): THE BOUND ON `digest_text`, the digest's other fields as one
#: string on the episode. Measured on gx10-1's store 2026-11-08 04:3xZ: the
#: 11-06 digest's people, texture, themes, reactions, questions and intentions
#: ran 1,765 characters (381 tokens by `approx_tokens`), so 2,400 keeps an
#: ordinary day whole and stops a digest at `MAX_LIST_ITEMS` x `MAX_ITEM_CHARS`
#: (24,000 a field) from making one day the whole of a recall answer.
DIGEST_TEXT_MAX_CHARS = 2400

#: The labels `digest_text` writes, in schema order. A label tells the model
#: reading a day whole which field a line came from; it is NOT corpus, so
#: `episode_text` drops it and a query for "reactions" does not match every day
#: that had one. `events` is labelled for the events past `BEATS_MAX`, which
#: are not in the beats.
DIGEST_LABELS: tuple[tuple[str, str], ...] = (
    ("emotional_texture", "Felt"),
    ("people", "People"),
    ("themes", "Themes"),
    ("reactions", "Reactions"),
    ("questions", "Questions"),
    ("intentions", "Intentions"),
    ("events", "More events"),
)
#: BRIEF 952 (b): the day's overheard talk, its own short line, last, never
#: under People, Felt or Intentions.
OVERHEARD_LABEL = "Overheard in the room, not said to me"
_LABEL_SPELLINGS = (*(f"{label}: " for _, label in DIGEST_LABELS), f"{OVERHEARD_LABEL}: ")

#: s6, `episodic.py:93-114`: the salience formula, term by term. "what MOVED
#: it is the headline driver" is the 0.4 on the mood peak.
SALIENCE_BASE = 0.3
SALIENCE_EVENT_STEP, SALIENCE_EVENT_CAP = 0.06, 5
SALIENCE_REACTION_STEP, SALIENCE_REACTION_CAP = 0.08, 3
SALIENCE_MOOD_WEIGHT = 0.4
SALIENCE_FIRST_BONUS = 0.2

#: s6, `episodic.py:52-53,168-171,585,605-618`: the mark ring and its two floors.
MARKS_RING = 50
MARK_HIGH_SALIENCE = 0.85
MARK_ANY_SALIENCE = 0.6
SIGNIFICANCES = ("normal", "high")

#: s6, `episodic.py:47,190-226`: the curate call's window and its one budget.
CURATE_RECENT_EPISODES = 12
LATELY_LINE_WORDS = 22
MODEL_TIMEOUT_S = 90.0
MODEL_MAX_TOKENS = 900

#: s6, `episodic.py:229-272`: only a named or new thread is refreshed.
THREAD_TOUCH_SALIENCE = 0.1
#: s6, `episodic.py:50,275-280`.
THREAD_DORMANT_DAYS = 21
#: s6, `episodic.py:284-349`: "monthly (28 d stamp regardless of outcome), only
#: if ≥4 non-closed threads ... ≤4 merges per run".
MERGE_EVERY_DAYS = 28
MERGE_MIN_THREADS = 4
MERGE_MAX_PER_RUN = 4
#: s17, `eras.py:49,122-133`: "heat = heat × 0.85 + (1 if advanced tonight)",
#: "salience is an up-only ratchet ... heat rewards what is MOVING and forgets
#: (~4-night half-life)" (2026-07-03). The step lives here because s6 runs it:
#: "once per date (`last_heat_date` guard), unconditionally, even when curation
#: failed" -- "heat must decay every night; a same-day re-integrate must not
#: double-decay".
HEAT_DECAY = 0.85
#: s6, `episodic.py:49,54,393-445`: L3.
L3_AFTER_DAYS = 21
VIVID_SALIENCE = 0.7
VIVID_CAP = 300
#: s6, `episodic.py:55,448-474`: the month rollup.
MONTH_AFTER_DAYS = 75
MONTH_MIN_CHAPTERS = 2
#: s6, `episodic.py:48,478-508`: what `STORY.md` shows.
STORY_DAYS = 14
STORY_CHAPTERS = 8
#: s6, `episodic.py:647-685`: "the PRIMARY autobiographical recall path".
RECALL_TOP = 12
#: s6, `episodic.py:732,757-764`: pinned as `setting`, "model answer not
#: trusted" -- "mislabelling emergent-self as a storyline silently resurrects
#: the beige meta-thread-forever era".
SETTING_THREADS = ("emergent-self", "music-as-atmosphere", "greeting-ritual",
                   "evening-company")
THREAD_KINDS = ("storyline", "setting")
THREAD_STATUSES = ("open", "developing", "dormant", "closed")

#: `brain/tools/memory.py`: `mark_moment` is a `ledger` row, `source='memory'`,
#: `event='mark_moment'`, with `moment` and `significance`. That row *is* s6's
#: mark ("Becomes the `mark_moment` brain tool", s6's port note), so the marks
#: are read from the ledger rather than kept twice.
MEMORY_SOURCE = "memory"
MARK_EVENT = "mark_moment"

CURATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "threads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "status": {"type": "string", "enum": list(THREAD_STATUSES)},
                    "summary": {"type": "string"},
                    "kind": {"type": "string", "enum": list(THREAD_KINDS)},
                },
                "required": ["id", "title", "status", "summary"],
            },
        },
        "today_threads": {"type": "array", "items": {"type": "string"}},
        "revise": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"date": {"type": "string"}, "salience": {"type": "number"}},
                "required": ["date", "salience"],
            },
        },
        "lately": {"type": "string"},
        "lately_line": {"type": "string"},
    },
    "required": ["threads", "today_threads", "revise", "lately", "lately_line"],
}


# ------------------------------------------------------------------- rows


def empty_state() -> dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "episodes": [],
        "threads": {},
        "marks": [],
        "lately": "",
        "lately_line": "",
        "last_thread_merge": None,
        "last_heat_date": None,
    }


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE)
    if isinstance(row, Mapping) and row.get("episodes") is not None:
        state = dict(row)
        for key, value in empty_state().items():
            state.setdefault(key, value)
        return state
    return empty_state()


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, state, writer=WRITER)


def load_archive(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, ARCHIVE_STATE)
    if isinstance(row, Mapping) and row.get("chapters") is not None:
        return dict(row)
    return {"chapters": [], "vivid_days": []}


def save_archive(store: StoreLike, archive: Mapping[str, Any]) -> bool:
    return write_state(store, ARCHIVE_STATE, archive, writer=WRITER)


def thread_key(value: Any) -> str:
    """The id a thread is keyed by: a slug with its hyphens kept.

    s6 calls them "slug-keyed threads" and the four pinned settings are
    `emergent-self`, `music-as-atmosphere`, `greeting-ritual` and
    `evening-company`, so the separator is part of the key. `common.slug`
    normalises to spaces (it is written for taste keys and person names), and
    this is that key with the spaces closed back up.
    """
    return "-".join(slug(value).split())


def episode_for(state: Mapping[str, Any], date: str) -> dict[str, Any] | None:
    for episode in state.get("episodes") or ():
        if str(episode.get("date")) == date:
            return episode
    return None


# ------------------------------------------------------------------ marks


def read_marks(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ,
               limit: int = 500) -> list[dict[str, Any]]:
    """s6's marks for the target date, from `mark_moment`'s ledger rows.

    BRIEF 422: the robot's day (`daynotes.in_note_day`, 04:00 to 04:00 local),
    so a 00:30 mark is the previous day's, as it is in that day's note."""
    try:
        rows = store.query("ledger", where={"source": MEMORY_SOURCE},
                           order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping) or payload.get("event") != MARK_EVENT:
            continue
        when = payload.get("at") or row.get("ts")
        if not in_note_day(when, target_date, tz):
            continue
        significance = str(payload.get("significance") or "normal")
        out.append({
            "at": when,
            "text": truncate(payload.get("moment"), 200),
            "significance": significance if significance in SIGNIFICANCES else "normal",
        })
        if len(out) >= MARKS_RING:
            break
    out.reverse()
    return out


# --------------------------------------------------------------- salience


def mood_peak(mood: Mapping[str, Any] | None, date: str, *,
              tz: str = DEFAULT_TZ) -> float:
    """s6: "peak = max over recent nudges of |dv|+|da| and over emotion
    episodes' intensity", for the target date only.

    BRIEF 422: the target date is the robot's day (`in_note_day`, in the zone
    the pass is handed); this compared `local_date` in the default zone."""
    if not isinstance(mood, Mapping):
        return 0.0
    peak = 0.0
    for nudge in mood.get("recent_nudges") or ():
        if not isinstance(nudge, Mapping):
            continue
        if not in_note_day(nudge.get("at"), date, tz):
            continue
        peak = max(peak, abs(as_float(nudge.get("dv"))) + abs(as_float(nudge.get("da"))))
    for episode in (mood.get("episodes") or {}).values():
        if isinstance(episode, Mapping):
            peak = max(peak, abs(as_float(episode.get("intensity"))))
    return peak


def salience(*, events: int, reactions: int, peak: float, first: bool,
             marks: Sequence[Mapping[str, Any]] = ()) -> float:
    """s6, `episodic.py:93-114`, term for term, then the mark floors."""
    value = (
        SALIENCE_BASE
        + SALIENCE_EVENT_STEP * min(SALIENCE_EVENT_CAP, max(0, events))
        + SALIENCE_REACTION_STEP * min(SALIENCE_REACTION_CAP, max(0, reactions))
        + SALIENCE_MOOD_WEIGHT * min(1.0, max(0.0, peak))
        + (SALIENCE_FIRST_BONUS if first else 0.0)
    )
    value = clamp(value, 0.0, 1.0)
    if any(m.get("significance") == "high" for m in marks):
        value = max(value, MARK_HIGH_SALIENCE)
    elif marks:
        value = max(value, MARK_ANY_SALIENCE)
    return round(value, 4)


# -------------------------------------------------------------- grounding


def ground_people(digest: Digest, *, detected: Sequence[str],
                  had_presence: bool) -> tuple[list[str], list[str]]:
    """s6's who-grounding. Returns `(kept, dropped)`.

    "names from `digest.people` kept only if detected on the digest's date
    (identity_last_seen ∪ presence_log); **if no presence data at all, trust
    the digest**". The second clause is not a loophole: a box whose camera was
    off all day has no evidence either way, and dropping every name would erase
    a real day rather than protect it.
    """
    known = {slug(n) for n in detected}
    kept, dropped = [], []
    for name in digest.names:
        if not had_presence or slug(name) in known:
            kept.append(name)
        else:
            dropped.append(name)
    return kept, dropped


def beats_for(digest: Digest, *, dropped: Sequence[str],
              marks: Sequence[Mapping[str, Any]]) -> list[str]:
    """s6: the first twelve events, minus beats naming a dropped person, plus marks."""
    gone = {slug(n) for n in dropped}
    out = []
    for event in digest.events[:BEATS_MAX]:
        words = set(slug(event).split())
        if gone and any(g in words for g in gone):
            continue
        out.append(event)
    out += [f"{MARK_BULLET} {m.get('text')}" for m in marks]
    return out


def digest_text(digest: Digest, *, beats: Sequence[str]) -> str:
    """BRIEF 403 (2): the digest's fields the episode does not already carry.

    The episode keeps `summary` (the `day_summary`) and `beats` (the first
    `BEATS_MAX` events plus marks); before 403 the other six fields reached no
    search, so a day was findable by what happened and never by what the robot
    felt, noticed about someone, reacted to, wondered or meant to do. This is
    those fields, one labelled line each, plus any event the beats left out,
    bounded at `DIGEST_TEXT_MAX_CHARS`. Nothing here changes the summary or
    the beats.
    """
    have = {str(b) for b in beats}
    lines: list[str] = []
    for key, label in DIGEST_LABELS:
        if key == "emotional_texture":
            parts = [digest.emotional_texture] if digest.emotional_texture else []
        elif key == "people":
            parts = [": ".join(p for p in (str(row.get("name") or ""),
                                           str(row.get("note") or "")) if p)
                     for row in digest.people]
        elif key == "events":
            parts = [e for e in digest.events if e not in have]
        else:
            parts = list(digest.get(key) or ())
        parts = [p.strip() for p in parts if str(p).strip()]
        if parts:
            lines.append(f"{label}: " + "; ".join(parts))
    heard = [str(o.get("text") or "").strip() for o in digest.overheard]
    if any(heard):
        lines.append(f"{OVERHEARD_LABEL}: " + "; ".join(h for h in heard if h))
    return truncate("\n".join(lines), DIGEST_TEXT_MAX_CHARS)


def _turns_on(store: StoreLike, target_date: _date, tz: str) -> list[dict[str, Any]]:
    """The day's turns, for the speech beat. `becoming._turns_for` is private;
    BRIEF 422: the day is the robot's (`in_note_day`), as the corpus's is."""
    try:
        rows = store.query("turns", order="id desc", limit=TURN_SCAN)
    except Exception:  # noqa: BLE001 - a beat is never worth failing the episode
        return []
    return [r for r in rows if in_note_day(r.get("ts"), target_date, tz)]


def speech_beat(counts: Mapping[str, Mapping[str, int]]) -> str:
    """One beat when much of what the robot tried to say was never heard.

    Task 20 A.3: episodic's beats read the same `turns.speech_outcome` the
    daily digest counts and becoming's corpus marks, through the same
    `speech_counts` reader, so the three cannot drift apart.

    The day this exists for is 2026-09-06, where the episode said the robot
    repeated itself and the truth was that it was cut off: 190 of 501 replies
    were heard. An episode that does not carry that reads the day wrongly for
    as long as it is remembered.
    """
    attempted = sum(c.get("attempted", 0) for c in counts.values())
    if attempted < SPEECH_BEAT_MIN_ATTEMPTS:
        return ""
    spoken = sum(c.get("spoken", 0) for c in counts.values())
    if attempted and spoken / attempted > SPEECH_BEAT_RATIO:
        return ""
    sessions = len(counts)
    where = "session" if sessions == 1 else "sessions"
    return (f"Much of what I said was never heard: {spoken} of {attempted} replies "
            f"reached the speaker across {sessions} {where}.")


def firsts_for(state: Mapping[str, Any], names: Sequence[str]) -> list[str]:
    """s6: "who not seen in any earlier episode"."""
    seen: set[str] = set()
    for episode in state.get("episodes") or ():
        seen.update(slug(n) for n in (episode.get("who") or ()))
    return [n for n in names if slug(n) not in seen]


# ---------------------------------------------------------------- threads


def heat_step(state: dict[str, Any], *, date: str, advanced: Sequence[str]) -> bool:
    """s6 + s17: one heat step per date, unconditional, guarded by `last_heat_date`.

    Returns whether it ran. "heat must decay every night; a same-day
    re-integrate must not double-decay" (2026-07-03).
    """
    if str(state.get("last_heat_date") or "") == date:
        return False
    moved = {str(t) for t in advanced}
    threads = dict(state.get("threads") or {})
    for key, thread in threads.items():
        if not isinstance(thread, Mapping):
            continue
        row = dict(thread)
        row["heat"] = round(as_float(row.get("heat")) * HEAT_DECAY + (1.0 if key in moved else 0.0),
                            4)
        threads[key] = row
    state["threads"] = threads
    state["last_heat_date"] = date
    return True


def apply_curation(state: dict[str, Any], payload: Mapping[str, Any], *,
                   date: str) -> dict[str, Any]:
    """s6's apply rules, all four, in one place.

    * a thread's `kind` is set once at creation (fallback `storyline`) and
      never overwritten -- and the four setting threads are pinned as
      `setting` whatever the model said;
    * only threads in `today_threads`, or brand-new, refresh `last_touched`
      and gain +0.1 salience;
    * `revise` only raises an episode's salience;
    * `lately_line` is capped at 22 words.
    """
    threads = dict(state.get("threads") or {})
    today = {str(t) for t in (payload.get("today_threads") or ())}
    touched: list[str] = []
    for row in payload.get("threads") or ():
        if not isinstance(row, Mapping):
            continue
        key = thread_key(row.get("id") or row.get("title"))
        if not key:
            continue
        thread = dict(threads.get(key) or {})
        brand_new = not thread
        if brand_new:
            kind = str(row.get("kind") or "storyline")
            thread.update(
                id=key,
                kind="setting" if key in SETTING_THREADS else (
                    kind if kind in THREAD_KINDS else "storyline"),
                pinned=key in SETTING_THREADS,
                started=date,
                salience=0.0,
                heat=0.0,
            )
        thread["title"] = str(row.get("title") or thread.get("title") or key)
        thread["summary"] = truncate(row.get("summary"), 600)
        status = str(row.get("status") or thread.get("status") or "open")
        thread["status"] = status if status in THREAD_STATUSES else "open"
        if brand_new or key in today:
            thread["last_touched"] = date
            thread["salience"] = round(
                clamp(as_float(thread.get("salience")) + THREAD_TOUCH_SALIENCE, 0.0, 1.0), 4)
            touched.append(key)
        threads[key] = thread
    state["threads"] = threads

    for row in payload.get("revise") or ():
        if not isinstance(row, Mapping):
            continue
        episode = episode_for(state, str(row.get("date")))
        if episode is None:
            continue
        raised = as_float(row.get("salience"))
        if raised > as_float(episode.get("salience")):
            episode["salience"] = round(clamp(raised, 0.0, 1.0), 4)

    if payload.get("lately"):
        state["lately"] = truncate(payload["lately"], 400)
    if payload.get("lately_line"):
        state["lately_line"] = " ".join(
            str(payload["lately_line"]).split()[:LATELY_LINE_WORDS])
    return {"touched": touched, "threads": len(threads)}


def mark_dormant(state: dict[str, Any], *, date: str) -> list[str]:
    """s6: open/developing threads untouched more than 21 days, pinned exempt."""
    out = []
    for key, thread in (state.get("threads") or {}).items():
        if not isinstance(thread, Mapping) or thread.get("pinned"):
            continue
        if thread.get("status") not in ("open", "developing"):
            continue
        last = str(thread.get("last_touched") or thread.get("started") or date)
        try:
            gap = (_dt.date.fromisoformat(date) - _dt.date.fromisoformat(last)).days
        except ValueError:
            continue
        if gap > THREAD_DORMANT_DAYS:
            thread["status"] = "dormant"
            out.append(key)
    return out


def merge_due(state: Mapping[str, Any], *, date: str) -> bool:
    """s6: monthly, and only with four or more non-closed threads."""
    last = state.get("last_thread_merge")
    if last:
        try:
            if (_dt.date.fromisoformat(date) - _dt.date.fromisoformat(str(last))).days \
                    < MERGE_EVERY_DAYS:
                return False
        except ValueError:
            pass
    open_threads = [t for t in (state.get("threads") or {}).values()
                    if isinstance(t, Mapping) and t.get("status") != "closed"]
    return len(open_threads) >= MERGE_MIN_THREADS


def apply_merges(state: dict[str, Any], merges: Sequence[Mapping[str, Any]], *,
                 date: str) -> list[str]:
    """s6: "fold salience/heat by max, earliest started, latest touched; a live
    source revives a dormant target; episode refs rewritten"."""
    threads = dict(state.get("threads") or {})
    done: list[str] = []
    for merge in merges[:MERGE_MAX_PER_RUN]:
        if not isinstance(merge, Mapping):
            continue
        into = thread_key(merge.get("into"))
        target = threads.get(into)
        if not isinstance(target, Mapping):
            continue
        target = dict(target)
        sources = [thread_key(s) for s in (merge.get("from") or ())
                   if thread_key(s) != into]
        merged = False
        for key in sources:
            source = threads.pop(key, None)
            if not isinstance(source, Mapping):
                continue
            merged = True
            target["salience"] = max(as_float(target.get("salience")),
                                     as_float(source.get("salience")))
            target["heat"] = max(as_float(target.get("heat")), as_float(source.get("heat")))
            target["started"] = min(str(target.get("started") or date),
                                    str(source.get("started") or date))
            target["last_touched"] = max(str(target.get("last_touched") or ""),
                                         str(source.get("last_touched") or ""))
            if source.get("status") in ("open", "developing") \
                    and target.get("status") == "dormant":
                target["status"] = "open"
            for episode in state.get("episodes") or ():
                episode["threads"] = [into if t == key else t
                                      for t in (episode.get("threads") or ())]
        if not merged:
            continue
        if merge.get("summary"):
            target["summary"] = truncate(merge["summary"], 600)
        threads[into] = target
        done.append(into)
    state["threads"] = threads
    state["last_thread_merge"] = date
    return done


# --------------------------------------------------------------------- L3


def _iso_week(date: str) -> str:
    #: BRIEF 422 (3): `date` is an episode's, which is the ROBOT'S day (the
    #: target date, its rows selected by `note_day_bounds`), so a Monday 00:30
    #: row is in Sunday's episode and so in the week that Sunday closes.
    day = _dt.date.fromisoformat(date)
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


#: **BRIEF 317: THE WEEK CHAPTER'S OWN MODEL CALL.** Two fields, because a
#: chapter is a title and a summary and the brief says so; the rest of the
#: chapter row (`week`, `from`, `to`, `kind`) is derived from the episodes and
#: is never the model's to invent.
CHAPTER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["title", "summary"],
}


def chapter_messages(episodes: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """317: the closing week's days, asked for one title and one summary."""
    week = _iso_week(str(episodes[0].get("date")))
    body = [f"The week {week}, day by day:"]
    for episode in episodes:
        body.append(f"- {episode.get('date')}: {episode.get('summary')}")
        body.extend(f"    {b}" for b in (episode.get("beats") or ())[:4])
    return [
        {"role": "system", "content":
         "You keep the story of a life. This week has just ended. Give it a"
         " short title and say in a few sentences what the week was -- what"
         " changed, what recurred, what it felt like. Not a list of days."},
        {"role": "user", "content": "\n".join(body)},
    ]


def chapter_due(state: Mapping[str, Any], archive: Mapping[str, Any], *,
                date: str) -> list[dict[str, Any]]:
    """317: the episodes of the oldest CLOSED ISO week that has no chapter yet.

    **THE WEEK IS CHAPTERED WHEN IT CLOSES, NOT 21 DAYS LATER** (Ryan's ask,
    decision 125: "daily and weekly summeries written and stored and available
    if specific recall is requested"). A chapter written at `L3_AFTER_DAYS`
    meant a week was unrecallable for three weeks after it ended -- which is
    precisely the stretch somebody asks "what was last week like".
    `L3_AFTER_DAYS` keeps its own job unchanged: it is when the RAW episodes
    are pruned out of L1 into the archive and the vivid days are kept.

    **THE BOUNDARY IS DERIVED, NEVER COMPARED AS A STRING.** A week has closed
    when its ISO Sunday is before the target date, read through
    `date.fromisocalendar`, so the test that drives this seeds a row and the
    boundary follows the row rather than a literal somebody typed.
    """
    today = _dt.date.fromisoformat(date)
    written = {str(c.get("week")) for c in (archive.get("chapters") or ())}
    closed: dict[str, list[dict[str, Any]]] = {}
    for episode in state.get("episodes") or ():
        try:
            day = _dt.date.fromisoformat(str(episode.get("date")))
        except ValueError:
            continue
        year, week_no, _ = day.isocalendar()
        if _dt.date.fromisocalendar(year, week_no, 7) >= today:
            continue
        week = _iso_week(str(episode["date"]))
        if week in written:
            continue
        closed.setdefault(week, []).append(episode)
    if not closed:
        return []
    week = sorted(closed)[0]
    return sorted(closed[week], key=lambda e: str(e.get("date")))


def apply_chapter(archive: dict[str, Any], episodes: Sequence[Mapping[str, Any]], *,
                  title: str, summary: str) -> dict[str, Any]:
    """317: append one week chapter, idempotent per ISO week.

    Returns the chapter it wrote, or `{}` when the week already has one -- the
    "a date already written is not rewritten" half of the brief, held in the
    one place that appends, so neither caller has to remember it.
    """
    if not episodes:
        return {}
    week = _iso_week(str(episodes[0]["date"]))
    chapters = list(archive.get("chapters") or ())
    if any(c.get("week") == week for c in chapters):
        return {}
    chapter = {
        "week": week,
        "title": truncate(title, 120),
        "summary": truncate(summary, 1200),
        "from": str(episodes[0]["date"]),
        "to": str(episodes[-1]["date"]),
        "kind": "week",
    }
    chapters.append(chapter)
    archive["chapters"] = chapters
    return chapter


def consolidation_due(state: Mapping[str, Any], *, date: str) -> list[dict[str, Any]]:
    """s6's L3: the episodes of the oldest ISO week older than 21 days."""
    today = _dt.date.fromisoformat(date)
    old: dict[str, list[dict[str, Any]]] = {}
    for episode in state.get("episodes") or ():
        try:
            day = _dt.date.fromisoformat(str(episode.get("date")))
        except ValueError:
            continue
        if (today - day).days <= L3_AFTER_DAYS:
            continue
        old.setdefault(_iso_week(episode["date"]), []).append(episode)
    if not old:
        return []
    week = sorted(old)[0]
    return sorted(old[week], key=lambda e: str(e.get("date")))


def apply_consolidation(state: dict[str, Any], archive: dict[str, Any],
                        episodes: Sequence[Mapping[str, Any]], *,
                        title: str, summary: str) -> dict[str, Any]:
    """s6: the 21-day PRUNE -- vivid days kept verbatim, the raw episodes gone.

    **317 SPLIT THE CHAPTER OFF FROM THE PRUNE AND THAT CHANGED THIS
    FUNCTION'S EARLY RETURN.** It used to answer `{}` the moment the week
    already had a chapter, which was safe only while the chapter and the prune
    happened in the same call. With the chapter written at week close
    (`chapter_due`), that guard would have made the prune UNREACHABLE for
    every week -- the archive filling with chapters while L1 kept every raw
    episode for ever. So the chapter write is delegated to `apply_chapter`
    (still idempotent per week, and still the fallback for a week whose
    model call never landed) and the prune runs regardless.

    The vivid list is deduplicated by date for the same reason: this is now a
    function that may be called on a week whose archive entry already exists,
    and an un-guarded `append` would keep a second copy of the same day.
    """
    if not episodes:
        return {}
    week = _iso_week(str(episodes[0]["date"]))
    apply_chapter(archive, episodes, title=title, summary=summary)
    chapter = next((c for c in (archive.get("chapters") or ())
                    if c.get("week") == week), {})
    vivid = list(archive.get("vivid_days") or ())
    held = {str(v.get("date")) for v in vivid}
    keep_dates = set()
    for episode in episodes:
        if as_float(episode.get("salience")) >= VIVID_SALIENCE or episode.get("pinned"):
            if str(episode.get("date")) not in held:
                vivid.append(dict(episode))
            keep_dates.add(str(episode.get("date")))
    archive["vivid_days"] = vivid[-VIVID_CAP:]
    consumed = {str(e.get("date")) for e in episodes}
    state["episodes"] = [e for e in (state.get("episodes") or ())
                         if str(e.get("date")) not in consumed]
    return {**chapter, "vivid": sorted(keep_dates)}


def rollup_due(archive: Mapping[str, Any], *, date: str) -> list[dict[str, Any]]:
    """s6: week chapters whose span ended more than 75 days ago, two or more."""
    today = _dt.date.fromisoformat(date)
    old = []
    for chapter in archive.get("chapters") or ():
        if chapter.get("kind") != "week":
            continue
        try:
            end = _dt.date.fromisoformat(str(chapter.get("to")))
        except ValueError:
            continue
        if (today - end).days > MONTH_AFTER_DAYS:
            old.append(chapter)
    if len(old) < MONTH_MIN_CHAPTERS:
        return []
    month = min(str(c.get("to"))[:7] for c in old)
    return [c for c in old if str(c.get("to"))[:7] == month]


# ------------------------------------------------------------- the faculty


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s6's `integrate --from-digest`, on the target date.

    Order follows `episodic.py`: the episode (grounded), the curate call, the
    curation, dormancy, the merge when it is due, the heat step (which runs
    "even when curation failed"), then L3 and the archive.
    """
    day = target_date.isoformat()
    now = ref_epoch(target_date, tz=tz)
    d = Digest.of(store, digest, target_date)
    if not d.day_summary:
        # s6: "returns 0 without writing if the digest has no `day_summary`".
        return {"ok": True, "skipped": "digest has no day_summary", "date": day}

    state = load(store)
    archive = load_archive(store)
    #: BRIEF 422 (4): the robot's day this pass selected its rows by, kept on
    #: the row so `/health.mind.episodic.day` names the bounds it used.
    start, end = note_day_bounds(target_date, tz)
    state["day"] = {"robot_day": day, "start": iso(start), "end": iso(end)}
    marks = read_marks(store, target_date, tz=tz)
    from .people import seen_on

    detected = sorted(seen_on(store, target_date, tz=tz))
    kept, dropped = ground_people(d, detected=detected, had_presence=bool(detected))
    firsts = firsts_for(state, kept)
    beats = beats_for(d, dropped=dropped, marks=marks)
    # Task 20 A.3: the same column the corpus marks and the digest counts.
    heard = speech_beat(speech_counts(_turns_on(store, target_date, tz)))
    if heard:
        beats.append(heard)
    peak = mood_peak(read_state(store, "mind.mood"), day, tz=tz)
    score = salience(events=len(d.events), reactions=len(d.reactions), peak=peak,
                     first=bool(firsts), marks=marks)

    episode = episode_for(state, day)
    #: 317: whether THIS pass is the date's first write, read before the row
    #: is created. It decides the one `ledger` row at the foot: "a date
    #: already written is not rewritten", so a re-integrate of the same night
    #: refreshes the episode (which it has always done) without putting a
    #: second copy of the day into the console and the FTS index.
    first_write = episode is None
    if episode is None:
        episode = {"date": day}
        state.setdefault("episodes", []).append(episode)
    episode.update(
        summary=d.day_summary,
        beats=beats,
        who=kept,
        firsts=firsts,
        texture=d.emotional_texture,
        learned=d.reactions[:5],
        #: 403: the rest of the digest, searched by `episode_text` and shown
        #: when a day is asked for whole. Only this write sets it: an episode
        #: from before 403 has none and searches as it always did.
        digest_text=digest_text(d, beats=beats),
        #: BRIEF 952 (a): every line the episode takes from the digest keeps
        #: the row tokens it rests on, and the overheard section its own.
        claims=[dict(c) for c in d.claims],
        overheard=[dict(o) for o in d.overheard],
        salience=score,
        threads=list(episode.get("threads") or ()),
    )
    state["episodes"] = sorted(state["episodes"], key=lambda e: str(e.get("date")))

    curated: dict[str, Any] = {}
    curate = curate_messages(state, episode)
    payload, why = call_json(
        digest, curate, CURATE_SCHEMA, schema_name="curation",
        # Task 20 D.1: sized from this call's own input (F.8.7's formula), with
        # the rules' 90 s as the floor. On the first digest this call used 49.9 s
        # of a flat 90 (F.8.5); the size gives it room without lowering the rule.
        deadline_s=sized_deadline_s(curate, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
        max_tokens=MODEL_MAX_TOKENS, consumer="episodic.curate",
        #: BRIEF 562: a held call waits for the hold to lift (no gap).
        wait_held=True,
    )
    if payload is None:
        record_gap(store, "episodic.curate", why)
    else:
        curated = apply_curation(state, payload, date=day)
        episode["threads"] = list(payload.get("today_threads") or ())

    dormant = mark_dormant(state, date=day)
    merged: list[str] = []
    if merge_due(state, date=day):
        # s6: the 28-day stamp advances "regardless of outcome", so a failed
        # call does not re-ask every night.
        state["last_thread_merge"] = day
        merge = merge_messages(state)
        payload, why = call_json(
            digest, merge, MERGE_SCHEMA, schema_name="merge",
            deadline_s=sized_deadline_s(merge, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
            max_tokens=MODEL_MAX_TOKENS,
            consumer="episodic.merge", wait_held=True,
        )
        if payload is None:
            record_gap(store, "episodic.merge", why)
        else:
            merged = apply_merges(state, payload.get("merge") or (), date=day)
    heated = heat_step(state, date=day, advanced=list(episode.get("threads") or ()))

    #: **317: THE WEEK CHAPTER, AT WEEK CLOSE.** One model call over the
    #: closing week's episodes, before the 21-day prune below and entirely
    #: independent of it. A failed call records its gap and writes nothing, so
    #: the week is simply asked again tomorrow; `apply_chapter` is idempotent
    #: per week, so the retry cannot produce two.
    chapter: dict[str, Any] = {}
    closing = chapter_due(state, archive, date=day)
    if closing:
        chapter_call = chapter_messages(closing)
        payload, why = call_json(
            digest, chapter_call, CHAPTER_SCHEMA, schema_name="chapter",
            deadline_s=sized_deadline_s(chapter_call, MODEL_MAX_TOKENS,
                                        floor=MODEL_TIMEOUT_S),
            max_tokens=MODEL_MAX_TOKENS, consumer="episodic.chapter", wait_held=True,
        )
        if payload is None:
            record_gap(store, "episodic.chapter", why)
        else:
            chapter = apply_chapter(
                archive, closing,
                title=str(payload.get("title")
                          or f"The week of {closing[0]['date']}"),
                summary=str(payload.get("summary") or ""))

    consolidated: dict[str, Any] = {}
    episodes = consolidation_due(state, date=day)
    if episodes:
        consolidated = apply_consolidation(
            state, archive, episodes,
            title=f"The week of {episodes[0]['date']}",
            summary=" ".join(str(e.get("summary") or "") for e in episodes)[:1200],
        )

    gap = ("no moments store in this slice: `_admit_moments` and the reflective"
           " prunes (rules s6, s16) do not run")
    record_gap(store, "episodic", gap)
    save(store, state)
    save_archive(store, archive)
    stamp_integrated(store, "episodic", now)
    outcome = {
        "ok": True, "date": day, "salience": score, "beats": len(beats),
        "who": kept, "dropped": dropped, "firsts": firsts, "marks": len(marks),
        "curated": curated, "dormant": dormant, "merged": merged, "heated": heated,
        "consolidated": consolidated.get("week"),
        #: 317: the week this pass CHAPTERED, which is not the week it pruned.
        "chapter": chapter.get("week"), "gap": gap,
    }
    #: **317: ONE `ledger` ROW PER DAY AND ONE PER CHAPTER, CARRYING THE
    #: TEXT.** The row existed before 317 and carried the pass's outcome only
    #: -- counts, names, flags -- so neither the console nor `ledger_fts` had
    #: the day's own words. The summary rides it now, and `first_write` keeps
    #: it to one row per date. `source` stays `episodic`, which is NOT in
    #: `brain/context/recall.py`'s `LEDGER_SOURCES`: the autobiography is
    #: findable on purpose and never on the turn's automatic path.
    if first_write:
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "episode", "summary": d.day_summary, **outcome},
                      writer=WRITER)
    if chapter:
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "chapter", "week": chapter["week"],
                       "title": chapter["title"], "summary": chapter["summary"],
                       "from": chapter["from"], "to": chapter["to"],
                       "date": day}, writer=WRITER)
    return outcome


MERGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "merge": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "into": {"type": "string"},
                    "from": {"type": "array", "items": {"type": "string"}},
                    "summary": {"type": "string"},
                },
                "required": ["into", "from", "summary"],
            },
        },
    },
    "required": ["merge"],
}


def merge_messages(state: Mapping[str, Any]) -> list[dict[str, str]]:
    """s6's monthly merge prompt. "slug-keyed threads never merge; the
    autobiography fragments" (review #17) is what it is for."""
    threads = [t for t in (state.get("threads") or {}).values()
               if isinstance(t, Mapping) and t.get("status") != "closed"]
    return [
        {"role": "system", "content":
         "Some of these threads are the same story under two names. Merge only"
         f" those, at most {MERGE_MAX_PER_RUN}, keeping the better id."},
        {"role": "user", "content": "\n".join(
            f"- [{t.get('id')}] {t.get('title')} ({t.get('status')}): {t.get('summary')}"
            for t in threads)},
    ]


def curate_messages(state: Mapping[str, Any], episode: Mapping[str, Any]) -> list[dict[str, str]]:
    """s6's curate prompt: today, twelve recent episodes, the live threads."""
    recent = [e for e in (state.get("episodes") or ())
              if str(e.get("date")) != str(episode.get("date"))][-CURATE_RECENT_EPISODES:]
    threads = [t for t in (state.get("threads") or {}).values()
               if isinstance(t, Mapping) and t.get("status") != "closed"]
    body = [
        f"Today ({episode.get('date')}): {episode.get('summary')}",
        "Beats:", *(f"- {b}" for b in episode.get("beats") or ()),
        f"Who: {', '.join(episode.get('who') or ()) or 'no one'}",
        "",
        "Recent days:",
        *(f"- {e.get('date')}: {e.get('summary')}" for e in recent),
        "",
        "Live threads:",
        *(f"- [{t.get('id')}] {t.get('title')} ({t.get('status')}): {t.get('summary')}"
          for t in threads),
    ]
    system = (
        "You keep the story of a life. Name the threads today belongs to, add a"
        " new one only when today genuinely starts one, and say what has been"
        f" going on lately in at most {LATELY_LINE_WORDS} words. A thread you do"
        " not name today is not touched."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n".join(body)}]


# ----------------------------------------------------------------- recall


def episode_text(episode: Mapping[str, Any]) -> str:
    """One day's searchable text: its summary AND its beats. 320.

    **ONE SPELLER FOR ONE CORPUS.** `recall`'s L1 leg and its archive leg both
    score a day, and the day is the same object on either side of the 21-day
    prune -- `apply_consolidation` copies it whole. Spelling the corpus twice
    is how they came to differ (317 found it, 320 fixed it); spelling it once
    is why they cannot differ again.

    **403 ADDS `digest_text`**, the digest's other fields, with its field
    labels dropped (a label is not something that happened). An episode
    written before 403 has no such field and its text is exactly what it was.
    """
    parts = [str(episode.get("summary") or ""),
             *(str(b) for b in episode.get("beats") or ())]
    notes = str(episode.get("digest_text") or "")
    for line in notes.splitlines():
        body = next((line[len(label):] for label in _LABEL_SPELLINGS
                     if line.startswith(label)), line)
        if body.strip():
            parts.append(body)
    return " ".join(parts)


def recall(store: StoreLike, query: str, *, limit: int = RECALL_TOP) -> list[dict[str, Any]]:
    """s6: deterministic keyword or date-prefix search across L1, vivid, L3, L2.

    "the PRIMARY autobiographical recall path" -- deterministic on purpose: a
    memory that needs a model call to be found is a memory the robot cannot
    rely on having.

    **BRIEF 317 GAVE THIS FUNCTION ITS FIRST CALLER** (`recall_memory`'s `day`
    and `week` kinds), read it against its own name, found ONE disagreement and
    deferred it to 320. **320 DECIDED IT: THE IMPLEMENTATION WAS WRONG, AND
    BOTH DAY LEGS NOW SCORE OVER `episode_text`.**

    The disagreement, as 317 recorded it: the `vivid` leg passed the archived
    day's `summary` ALONE where the L1 leg above it passed the summary AND the
    beats, so a day's beats stopped being findable on the night it was pruned
    into the archive -- and it is pruned into the archive *because it was
    vivid*, so the days it lost were the memorable ones.
    `apply_consolidation` copies the whole episode, beats included
    (`vivid.append(dict(episode))`), so the text was there and only the search
    declined to read it.

    **WHY THE IMPLEMENTATION AND NOT THE DOCSTRING WAS THE DEFECT.** One day
    is one day. L1 and the archive hold the SAME object -- the prune moves it,
    it does not summarise it -- so a search that reads the whole episode on
    one side of the prune and a third of it on the other is not a policy, it
    is two spellings of one corpus. `episode_text` is now the single speller
    and both legs pass through it, so they cannot drift apart again.

    **AND THE RERANKING 317 WAS RIGHT TO WORRY ABOUT IS BOUNDED, in a
    direction that cannot lose an answer.** `consider` scores
    `len(words & terms)` and keeps a hit only `if overlap`, so adding text to
    an episode's corpus can only RAISE its overlap: every day findable before
    this change is still findable, with a score at least as high. What can
    change is ORDER -- a vivid day whose beats match can now outrank a chapter
    or a thread, and can reach the `limit` cut that a weaker match used to
    hold. That is the ranking moving toward the better match by the function's
    own metric, which is the only sense in which it could move at all.
    `tests/rules/test_tool_contracts.py` pins both halves.
    """
    state, archive = load(store), load_archive(store)
    terms = {w for w in slug(query).split() if len(w) > 2}
    prefix = str(query or "").strip()
    hits: list[tuple[float, dict[str, Any]]] = []

    def consider(kind: str, key: str, text: str, sal: float) -> None:
        words = set(slug(text).split())
        overlap = len(words & terms)
        if prefix and str(key).startswith(prefix):
            overlap += len(terms) + 1
        if overlap:
            hits.append((overlap + sal, {"kind": kind, "key": key, "text": text,
                                         "salience": sal}))

    for episode in state.get("episodes") or ():
        consider("day", str(episode.get("date")), episode_text(episode),
                 as_float(episode.get("salience")))
    #: **THE SAME CORPUS AS THE LEG ABOVE, AND 320 IS WHY.** See this
    #: function's docstring: the prune MOVES a day, it does not summarise it,
    #: so scoring the archived copy over less than the live one lost exactly
    #: the memorable days.
    for episode in archive.get("vivid_days") or ():
        consider("vivid", str(episode.get("date")), episode_text(episode),
                 as_float(episode.get("salience")))
    for chapter in archive.get("chapters") or ():
        consider("chapter", str(chapter.get("week")),
                 f"{chapter.get('title')} {chapter.get('summary')}", 0.0)
    for key, thread in (state.get("threads") or {}).items():
        if isinstance(thread, Mapping):
            consider("thread", key, f"{thread.get('title')} {thread.get('summary')}",
                     as_float(thread.get("salience")))
    hits.sort(key=lambda h: -h[0])
    return [row for _, row in hits[:limit]]


def forget(store: StoreLike, *, date: str | None = None, thread: str | None = None) -> bool:
    """s6: "removes a day or thread from L1/L2/L3". "rare manual override"."""
    state, archive = load(store), load_archive(store)
    changed = False
    if date:
        before = len(state.get("episodes") or ())
        state["episodes"] = [e for e in (state.get("episodes") or ())
                             if str(e.get("date")) != date]
        archive["vivid_days"] = [e for e in (archive.get("vivid_days") or ())
                                 if str(e.get("date")) != date]
        changed = changed or before != len(state["episodes"])
    if thread:
        threads = dict(state.get("threads") or {})
        changed = threads.pop(thread_key(thread), None) is not None or changed
        state["threads"] = threads
        for episode in state.get("episodes") or ():
            episode["threads"] = [t for t in (episode.get("threads") or ())
                                  if t != thread_key(thread)]
    if changed:
        save(store, state)
        save_archive(store, archive)
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "forget", "date": date, "thread": thread}, writer=WRITER)
    return changed


def story_view(state: Mapping[str, Any], archive: Mapping[str, Any]) -> dict[str, Any]:
    """s6's `STORY.md` contents: what the rendered view shows, as data.

    "lately, open/developing threads by salience, last 14 days (⭐ at ≥0.7 or
    pinned), last 8 chapters" (`episodic.py:48,478-508`). The rendering itself
    is `brain/context/views.py`; this is the selection, so the rule lives with
    the engine and the view stays a formatter.
    """
    threads = [dict(t) for t in (state.get("threads") or {}).values()
               if isinstance(t, Mapping) and t.get("status") in ("open", "developing")]
    threads.sort(key=lambda t: -as_float(t.get("salience")))
    days = sorted((dict(e) for e in (state.get("episodes") or ())),
                  key=lambda e: str(e.get("date")))[-STORY_DAYS:]
    for day in days:
        day["star"] = as_float(day.get("salience")) >= VIVID_SALIENCE or bool(day.get("pinned"))
    return {
        "lately": state.get("lately") or "",
        "lately_line": state.get("lately_line") or "",
        "threads": threads,
        "days": days,
        "chapters": list(archive.get("chapters") or ())[-STORY_CHAPTERS:],
    }


#: BRIEF 422 (4): `/health.mind.episodic`'s keys, and its `day` block's, in
#: one place, so the reader and its test agree. A NESTED key under `mind`, so
#: `HEALTH_WRITES` (the top-level surface) is unchanged by it.
HEALTH_KEYS = ("day",)
HEALTH_DAY_KEYS = ("robot_day", "start", "end")


def health(store: StoreLike) -> dict[str, Any]:
    """`/health.mind.episodic`: the robot's day the last pass selected its rows
    by, and the bounds it used (`note_day_bounds`), read off the state row the
    pass wrote. No pass yet reads `day` as None."""
    day = load(store).get("day")
    if not isinstance(day, Mapping):
        return {"day": None}
    return {"day": {name: day.get(name) for name in HEALTH_DAY_KEYS}}


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Rule s4.4, becoming.py:307-322: the 900 s per-child wall cap. s6's 90 s
    #: (episodic.py:45-46) is the curate call deadline, MODEL_TIMEOUT_S here.
    register(Faculty(name="episodic", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming", "people", "rituals"), tier="a", priority=2,
                     order=56))


__all__ = [
    "ARCHIVE_STATE",
    "BEATS_MAX",
    "HEALTH_DAY_KEYS",
    "HEALTH_KEYS",
    "HEAT_DECAY",
    "L3_AFTER_DAYS",
    "MARKS_RING",
    "MERGE_EVERY_DAYS",
    "SALIENCE_BASE",
    "SETTING_THREADS",
    "STATE",
    "STORY_DAYS",
    "THREAD_DORMANT_DAYS",
    "VIVID_SALIENCE",
    "apply_chapter",
    "apply_consolidation",
    "apply_curation",
    "apply_merges",
    "beats_for",
    "episode_text",
    "chapter_due",
    "chapter_messages",
    "consolidation_due",
    "curate_messages",
    "empty_state",
    "episode_for",
    "firsts_for",
    "forget",
    "ground_people",
    "health",
    "heat_step",
    "load",
    "load_archive",
    "mark_dormant",
    "merge_due",
    "mood_peak",
    "nightly",
    "read_marks",
    "recall",
    "register_faculties",
    "rollup_due",
    "salience",
    "save",
    "story_view",
    "thread_key",
]
