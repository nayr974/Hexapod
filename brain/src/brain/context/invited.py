"""BRIEF 641: asked what is on its mind, it has an answer.

Decision 241, Ryan: "When I ask the robot what it's thinking, what's on its
mind, or if it has something to talk about it nearly always does not." The
sealed `## On my mind` says "background, not something to say" (502), so asked
directly it deflected. Two layers, so a phrasing this matcher misses still works:

1. The standing instruction (`blocks.ON_MY_MIND_INSTRUCTION`) says his asking
   directly IS his turn bearing on what is on its mind (the sealed clause).
2. On a turn of his this matcher reads as an invitation, the TAIL gets
   `## He asked what is on my mind`, built for that turn only so the sealed
   prefix does not move: the ONE item the agenda's decider would raise next
   (highest want, a held item included since he asked: `agenda.invited_pick`),
   up to two recent findings as what it looked into and what it found, the last
   few thoughts that were not `nothing`, and nothing else. The mood and its
   cause already ride 629's line.

THE MATCHER IS LEXICAL AND SMALL, its phrasings taken from his own stored turns
(gx10-1, the live session `reachy`, `source IN ('voice','web')`, 2026-11-26: the
census is in this brief's DONE). It reads each clause of the turn (split at
`.`, `?`, `!` and `,`), so "Okay. What do you want?" and "What's up? Okay."
match and "She wants to know what's up." does not. Pure, a few regexes.

THE READS (`read_invited`) are made on a worker thread while recall runs
(`RunEngine._drive`), so a reply waits on nothing but the section's tokens
(decision 216): one `state` get for the agenda, two indexed `ledger` reads
(`(source, event, id desc)`) for the findings, two `state` gets for the
thoughts, and a keyed get per item resolved. Never raises.
"""

from __future__ import annotations

import dataclasses
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from mind.robot_name import NAMES_ALT

log = logging.getLogger("brain.context.invited")

INVITED_HEADER = "## He asked what is on my mind"
#: The section's instruction, the brief's words in the robot's first person.
INVITED_INSTRUCTION = (
    "He asked me directly. I pick the one I care about most and say what I "
    "think or found in my own words, one thing and not a list, and hand it back "
    "to him with my question if I have one. What I worked out myself is my own "
    "thought, never his words.")
#: The honest line when the mind truly holds nothing.
INVITED_EMPTY = (
    "Nothing is on my mind just now: no question I am holding, nothing I looked "
    "into, no thought worth saying. I say so honestly and briefly, and do not "
    "make one up.")
ITEM_LEAD = "The one thing I would bring up next: "
FINDINGS_LEAD = "What I looked into lately:"
THOUGHTS_LEAD = "Thoughts I have had lately:"
#: BRIEF 641 (2): the origin the reply's raise is recorded under
#: (`mind.agenda.INVITED_ORIGIN`, spelled there).
FINDINGS_MAX = 2
THOUGHTS_MAX = 2
#: How many of the newest rows of each finding event are read to find two
#: that were not retracted: a retracted question is rare, two of eight is a
#: generous margin, and the read is the index's newest rows either way.
FINDINGS_SCAN = 8
#: A thought older than this is not "lately". Half a day: the subconscious
#: notices the moment (a mug, a song) and the inner life's line is about the
#: evening it ran in; yesterday's is not on its mind now.
THOUGHT_MAX_AGE_S = 12 * 3600.0
#: THE SECTION'S SIZE IS THE TAIL'S ROOM. The tail is 500 tokens and an
#: ordinary turn of his fills about 245 of them (gx10-1's mind rows,
#: 2026-11-26, `bench/641/`), so the section is cut to fit the rest: the item
#: whole to 200 characters, each finding's question to 50 and its answer to
#: 120, each thought to 100, and a thought the tail already shows (330's
#: "a thought of its own") is not said twice.
ITEM_CHARS = 200
ABOUT_CHARS = 50
FINDING_CHARS = 120
THOUGHT_CHARS = 100

# ----------------------------------------------------------------- the matcher

#: Words he puts before the question ("uh", "oh, ...", "just curious ...").
_LEAD = (rf"(?:(?:uh|um|oh|so|and|well|hey|okay|ok|robot|{NAMES_ALT}|richie|"
         r"just curious|i'm just curious|just wondering|i was wondering|i'm wondering|"
         r"just)\s+)*")
#: Words he puts after it (the robot's name as STT writes it, the time).
_TAIL = (rf"(?:\s+(?:robot|a robot|{NAMES_ALT}|richie|buddy|little buddy|today|"
         r"this morning|right now|lately|then))*")
#: `(name, the clause pattern)`, each from his own turns (the DONE lists one
#: example of each). Anchored at the clause's start, after `_LEAD`, except the
#: last, which is his remark about the robot's look.
INVITATION_PHRASINGS: tuple[tuple[str, str], ...] = (
    ("whats_up", rf"^{_LEAD}what's up{_TAIL}$"),
    ("on_my_mind", rf"^{_LEAD}(?:(?:what's|what is|what has|what's been|what has been|"
                   rf"anything|anything else|is there anything|is there anything else|"
                   rf"got anything|have you got anything)\s+)?(?:been\s+)?on your mind\b"),
    ("thinking", rf"^{_LEAD}what (?:are |were |have )?you(?:'ve| have)? (?:been )?"
                 rf"thinking\b"),
    ("up_to", rf"^{_LEAD}what (?:have you been|are you|you're|you are|you been) up to\b"),
    ("been_doing", rf"^{_LEAD}what have you been doing\b"),
    ("talk_about", rf"^{_LEAD}(?:do you have |have you got |you got |is there |got )?"
                   rf"(?:anything|something)(?: (?:you want|you'd like))? to talk about\b"),
    ("curious_about", rf"^{_LEAD}(?:is there )?anything you're curious about\b"),
    ("what_do_you_want", rf"^{_LEAD}what do you want{_TAIL}$"),
    ("something_to_say", r"\byou (?:had|have|got) something to (?:say|tell me)\b"),
)
_COMPILED = tuple((name, re.compile(pattern)) for name, pattern in INVITATION_PHRASINGS)
_CLAUSE = re.compile(r"[.?!,;]+")
_NOT_WORD = re.compile(r"[^a-z0-9' ]+")


def _clauses(text: str) -> list[str]:
    lowered = str(text or "").lower().replace("’", "'").replace("‘", "'")
    out = []
    for part in _CLAUSE.split(lowered):
        clause = " ".join(_NOT_WORD.sub(" ", part).split())
        if clause:
            out.append(clause)
    return out


def invitation(text: str | None) -> str:
    """The phrasing (`INVITATION_PHRASINGS`' name) his turn asks what is on
    the robot's mind by, or "" when it does not. Pure."""
    for clause in _clauses(text or ""):
        for name, pattern in _COMPILED:
            if pattern.search(clause):
                return name
    return ""


def is_invitation(text: str | None) -> bool:
    return bool(invitation(text))


# ------------------------------------------------------------------- the reads


@dataclasses.dataclass(frozen=True)
class InvitedMind:
    """What `read_invited` found: the one item, the findings, the thoughts.

    `item` is `{id, text, mark, origin, store_key}` (`id` the agenda ident) or
    None; `findings` are `(what it looked into, what it found)`; `thoughts` are
    the words, newest first."""

    item: Mapping[str, Any] | None = None
    findings: tuple[tuple[str, str], ...] = ()
    thoughts: tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        return self.item is None and not self.findings and not self.thoughts


def _clip(text: Any, chars: int) -> str:
    words = " ".join(str(text or "").split())
    if len(words) <= chars:
        return words
    return words[:chars].rsplit(" ", 1)[0].rstrip(",;:-") + "…"


def _state(store: Any, key: str) -> Any:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - a row unread is a row absent
        log.debug("invited: state %r unreadable", key, exc_info=True)
        return None
    return None if row is None else row.get("json")


def item_text(store: Any, row: Mapping[str, Any]) -> tuple[str, str]:
    """`(the words, the mark)` of an agenda row: the note its store key
    resolves to (`residents.note_for_key`, the act site's one resolver), a
    `fact.*` row's own words -- marked as the robot's own thought when it
    inferred it (decision 214, `people.THOUGHT_MARK`), as is every note of
    its own (BRIEF 654, `residents.inferred_mark`) -- else its subject."""
    from mind import people, residents

    key = str(row.get("store_key") or "")
    mark = ""
    text = ""
    if key.startswith("fact."):
        payload = _state(store, key)
        #: BRIEF 940 (decision 393): a fact that no longer stands is no item.
        from ..tools.memory import fact_in_force

        if isinstance(payload, Mapping) and fact_in_force(payload):
            text = str(payload.get("fact") or payload.get("text") or "")
            if people.is_thought(payload):
                mark = people.THOUGHT_MARK
    elif key:
        try:
            text = residents.note_for_key(store, key)
            #: BRIEF 654: decision 214's mark on every inference, not only a
            #: `fact.*` row's: a curiosity's question or findings, a goal's
            #: finding (`residents.inferred_mark`).
            mark = residents.inferred_mark(store, key) if text.strip() else ""
        except Exception:  # noqa: BLE001 - an unresolved note is the subject
            text = ""
    if not text.strip():
        text = str(row.get("subject") or "").replace("-", " ")
    return _clip(text, ITEM_CHARS), mark


def _pick(store: Any, now: float) -> Mapping[str, Any] | None:
    from mind import agenda

    raw = _state(store, agenda.STATE)
    if not isinstance(raw, Mapping):
        return None
    row = agenda.invited_pick(raw, now=now)
    if row is None:
        return None
    text, mark = item_text(store, row)
    if not text:
        return None
    return {"id": str(row.get("id") or ""), "text": text, "mark": mark,
            "origin": str(row.get("origin") or ""),
            "store_key": str(row.get("store_key") or "")}


def _findings(store: Any, *, limit: int = FINDINGS_MAX) -> tuple[tuple[str, str], ...]:
    from . import findings as _f

    rows: list[dict[str, Any]] = []
    for source, event in ((_f.CURIOSITY_SOURCE, _f.CURIOSITY_EVENT),
                          (_f.LOOKUP_SOURCE, _f.LOOKUP_EVENT)):
        try:
            got = store.query("ledger", where={"source": source, "event": event},
                              order="id desc", limit=max(FINDINGS_SCAN, 2 * limit))
        except Exception:  # noqa: BLE001 - no findings is an answer
            log.debug("invited: %s unreadable", event, exc_info=True)
            continue
        rows += _f._payloads(got)
    rows.sort(key=lambda p: -int(p.get("_id") or 0))
    goals_state: Mapping[str, Mapping[str, Any]] | None = None
    out: list[tuple[str, str]] = []
    for p in rows:
        if len(out) >= limit:
            break
        if not _f.is_finding(p.get("_source"), p):
            continue
        if p.get("event") == _f.LOOKUP_EVENT and goals_state is None:
            goals_state = _f._goals(store)
        found = _f._finding(store, p, goals_state or {})
        if found is None or not found.text:
            continue
        out.append((_clip(found.about, ABOUT_CHARS), _clip(found.text, FINDING_CHARS)))
    return tuple(out)


#: BRIEF 741 (2): a surface thought's source (`blocks.NOTICED_SOURCE`) as a
#: standing; his words and the camera together read as the camera's, the
#: weaker of the two.
_THOUGHT_STANDING = {"his words": "told", "camera": "seen", "his words and camera": "seen",
                     "overheard": "overheard", "own thought": "thought"}


def thoughts_from(inner: Any, surface: Any, *, now: float) -> tuple[str, ...]:
    """The last few thoughts that were not `nothing`, newest first: the inner
    life's closing line (`state.mind.inner_life.last_thought`) and the
    subconscious's recent lines (`state.mind.subconscious.surface.recent`,
    kept only for a kind other than `nothing`), each inside
    `THOUGHT_MAX_AGE_S`. Pure."""
    from mind import telling

    from ..row_keys import MIND_LAST_THOUGHT
    from .blocks import NOTICED_RECENT, NOTICED_SOURCE, as_epoch

    found: list[tuple[float, str, str]] = []
    last = inner.get(MIND_LAST_THOUGHT) if isinstance(inner, Mapping) else None
    if isinstance(last, Mapping):
        found.append((as_epoch(last.get("at")) or 0.0, str(last.get("text") or ""),
                      telling.THOUGHT))
    recent = surface.get(NOTICED_RECENT) if isinstance(surface, Mapping) else None
    for line in recent if isinstance(recent, list) else ():
        if isinstance(line, Mapping) and str(line.get("kind") or "") != "nothing":
            found.append((as_epoch(line.get("at")) or 0.0, str(line.get("text") or ""),
                          _THOUGHT_STANDING.get(str(line.get(NOTICED_SOURCE) or ""),
                                                telling.THOUGHT)))
    out: list[str] = []
    seen: set[str] = set()
    for at, text, standing in sorted(found, key=lambda t: -t[0]):
        words = _clip(text, THOUGHT_CHARS)
        if not words or now - at > THOUGHT_MAX_AGE_S or words in seen:
            continue
        seen.add(words)
        #: BRIEF 741 (2): each thought says how it is known. 12-01 16:04:10Z
        #: (48035) "just watching you laugh at your screen" came from a
        #: camera-cited thought handed here bare.
        out.append(f"{telling.STANDING_WORDS[standing]}: {words}")
        if len(out) >= THOUGHTS_MAX:
            break
    return tuple(out)


def read_invited(store: Any, *, now: float) -> InvitedMind:
    """BRIEF 641: what the section is made of, read from `store`. For a worker
    thread. Never raises: a read that fails is that part absent."""
    from ..row_keys import MIND_INNER_LIFE_STATE_KEY
    from .blocks import SUBCONSCIOUS_SURFACE_KEY

    if store is None:
        return InvitedMind()
    try:
        item = _pick(store, now)
    except Exception:  # noqa: BLE001
        log.warning("invited: the agenda's pick could not be read", exc_info=True)
        item = None
    try:
        found = _findings(store)
    except Exception:  # noqa: BLE001
        log.warning("invited: the findings could not be read", exc_info=True)
        found = ()
    thoughts = thoughts_from(_state(store, MIND_INNER_LIFE_STATE_KEY),
                             _state(store, SUBCONSCIOUS_SURFACE_KEY), now=now)
    return InvitedMind(item=item, findings=found, thoughts=thoughts)


# ------------------------------------------------------------- the lookup tool

#: BRIEF 641 (3): the `on_my_mind` tool's bounds: what a follow-up ("what
#: else?", "what did you find out about that?") is handed, never the ledgers.
TOOL_QUESTIONS = 5
TOOL_GOALS = 3
TOOL_FINDINGS = 4


def mind_contents(store: Any, *, topic: str | None, now: float) -> dict[str, Any]:
    """BRIEF 641 (3): the open questions, the goals with their last step and
    the recent findings, bounded; with a `topic`, only those on it (the one
    matcher, `mind.subject.turn_on`; the findings by their own search,
    `findings.search`). Read-only. Raises on a store fault (the tool's
    executor turns that into a result)."""
    from mind import goals as _goals
    from mind import residents, subject

    from . import blocks
    from . import findings as _f

    about = " ".join(str(topic or "").split())

    def on(*texts: Any) -> bool:
        return not about or bool(subject.turn_on(about, *(str(t or "") for t in texts)))

    rows = {key: row for key, row in residents.read_curiosities(
        store, status=residents.LIVE_STATUSES) if on(row.get("question"))}
    questions = blocks.on_my_mind_curiosities(rows, now, limit=TOOL_QUESTIONS)
    #: BRIEF 943 (d): the open goals off the standing row, never the archive.
    state = _goals.load_standing(store)
    goals = []
    for goal in state.get("goals") or ():
        if not isinstance(goal, Mapping) or str(goal.get("status") or "") \
                not in _goals.OPEN_STATUSES or not on(goal.get("title"), goal.get("subject")):
            continue
        log_rows = [e for e in goal.get("log") or () if isinstance(e, Mapping)]
        last = str(goal.get("progress_note") or "") or (
            str(log_rows[-1].get("note") or log_rows[-1].get("text") or "") if log_rows else "")
        goals.append({"goal": _clip(goal.get("title"), ITEM_CHARS),
                      "last_step": _clip(last, FINDING_CHARS) or "(none yet)",
                      "next_step": _clip(goal.get("next_step"), FINDING_CHARS) or "(none yet)"})
        if len(goals) >= TOOL_GOALS:
            break
    if about:
        found = [_f.line(f) for f in _f.search(store, about, k=TOOL_FINDINGS)]
    else:
        found = [f"I looked into \"{a}\" and found: {t}" if a else f"I found: {t}"
                 for a, t in _findings(store, limit=TOOL_FINDINGS)]
    out: dict[str, Any] = {"ok": True, "questions": questions, "goals": goals,
                           "findings": [_clip(line, FINDING_CHARS + 80) for line in found]}
    if about:
        out["topic"] = about
    if not (questions or goals or found):
        out["note"] = (f"nothing on my mind is about {about!r}" if about
                       else "no open question, goal or finding is held")
    return out


# ------------------------------------------------------------------ the section


def render_invited(mind: InvitedMind | None,
                   held: Sequence[tuple[str, str]] = (),
                   carried: Sequence[tuple[str, str]] = (), *,
                   shown: str = "") -> tuple[str, dict[str, Any] | None]:
    """`## He asked what is on my mind` and the item it carries.

    The item is the agenda's (`InvitedMind.item`); with none, the first item
    502 held out of the seal (`held`: held items INCLUDED since he asked);
    with none of those, the first the sealed section carries (`carried`,
    `Prelude.on_my_mind_wording`'s pairs), so a mind whose only content is
    sealed is never called empty. Only a mind with none of these and no
    finding or thought gets the honest line. A thought whose words are already
    in `shown` (the tail's own thought slot) is left out. Pure."""
    mind = mind or InvitedMind()
    if shown and mind.thoughts:
        mind = dataclasses.replace(mind, thoughts=tuple(
            t for t in mind.thoughts if t.rstrip("\u2026")[:60] not in shown))
    item = dict(mind.item) if mind.item else None
    for origin, pairs in (("held", held), ("sealed", carried)):
        if item is None and pairs:
            key, text = pairs[0]
            item = {"id": "", "text": _clip(text, ITEM_CHARS), "mark": "",
                    "origin": origin, "store_key": str(key or "")}
    lines = [INVITED_HEADER]
    if item is None and not mind.findings and not mind.thoughts:
        lines.append(INVITED_EMPTY)
        return "\n".join(lines), None
    if item is not None:
        mark = f" ({item['mark']})" if item.get("mark") else ""
        lines.append(f"{ITEM_LEAD}{item['text']}{mark}")
    if mind.findings:
        lines.append(FINDINGS_LEAD)
        lines += [f"- I looked into \"{about}\" and found: {text}" if about
                  else f"- I found: {text}" for about, text in mind.findings]
    if mind.thoughts:
        lines.append(THOUGHTS_LEAD)
        lines += [f"- {t}" for t in mind.thoughts]
    lines.append(INVITED_INSTRUCTION)
    return "\n".join(lines), item


__all__ = ["FINDINGS_MAX", "INVITATION_PHRASINGS", "INVITED_EMPTY", "INVITED_HEADER",
           "INVITED_INSTRUCTION", "InvitedMind", "invitation", "is_invitation",
           "item_text", "mind_contents", "read_invited", "render_invited", "thoughts_from"]
