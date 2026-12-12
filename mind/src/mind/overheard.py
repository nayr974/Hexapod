"""BRIEF 858: WHICH OF HIS LINES ON A DAY GATED BEFORE 843 THE LANDED RULE
READS AS OVERHEARD -- for the digest (853's `turn_line`), personality.md
3.2 and 7.3.

`becoming.refused_by_843` replayed 843's rule, which 843b removed (the
one-answer limit, a cut reply keeping no window, `not_an_answer`). This is
the landed rule, replayed from the day's rows:

* a canned or fault line, a withheld or silent run open and renew nothing:
  the reply window runs from the robot's last REAL line (845: its audio's
  end, the Pi's `body.speaker` drain, else the gateway's
  `speech_outcome_set`, else the row's own sum), a reply he cut off
  included, its window running from the cut (843b);
* inside an open conversation his line is admitted unless a KNOWN person is
  called by name, or a second diarizer tag speaks in a room of more than
  one (843b), or the conversation's DOUBT reaches its level (843c: each line
  off the robot's subject by 506's matcher adds one, eased by quiet over
  one reply window; a fitting line or anything direct clears it; at the
  level it closes, and that line and what follows are overheard until
  something direct opens it again);
* past the window the conversation is closed, and a line opens it again
  only on its own evidence: the question floor (`question` always, `spoke`
  inside the robot's line's window and not after a doubt close), or what
  the live gate admitted it on besides the window (its name, a reply to an
  opening, the unmute, a wake).

mind imports no part of brain (`dependencies = []`), so the pieces of the
rule this needs are copies, each held to its owner by
`tests/rules/test_858_the_digest_marks_by_the_landed_rule.py`, which also
drives brain's own `addressing` over the same rows and asserts the two
agree: `REPLY_WINDOW_S` (`social.addressing`), the doubt's arithmetic
(`social.doubt`), who it knows (`social.known_names.from_rows`), the calling
positions (`social.addressing.other_call`), and the floor's reading
(`social.question_floor.floor`). `bench/843/replay_his_lines.py` is the
same rule run through brain's code; the two are compared there too.

WHAT A ROW CANNOT SAY, AND WHAT IS DONE INSTEAD: a voice line with no gate
row is judged as a line admitted on the window alone (`open`); a missing
room count is a room of one (no second voice); a robot line with no audio
row ends at its row's own sum; his gaze and the unmute are read from the
gate row's floor and addressing detail where present, else absent. A line
the live gate already refused (`source` overheard) stays overheard and is
not re-judged, and a gate row carrying `renewal` was gated by 843 or after
it: such a day is replayed only up to that row.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any

from . import robot_name as _robot_name
from .common import epoch

#: `brain.social.addressing.REPLY_WINDOW_S` (296's measured edge), held equal
#: by test 858.
REPLY_WINDOW_S = 94.344
#: `brain.social.doubt`: one unfitting line adds one; the close is half a
#: line short of the level; the default level (`hearing.doubt_lines`).
DOUBT_LINE = 1.0
DOUBT_HALF_LINE = 0.5
DOUBT_LINES = 4
DOUBT_LINES_MIN = 2
#: `brain.social.question_floor`: rows read back, the conversation-end edges
#: that shut the floor, and the words a line needs to be judged off subject.
FLOOR_SCAN = 60
ENDED_EDGES = 2
SUBJECT_TURN_WORDS = 3
#: `brain.turn.gates.GateConfig().addressing_openers`: the robot's names.
#: BRIEF 971: derived from `mind.robot_name` (both names, then the former
#: name's mishearings, then the `robot` token), as the gate's defaults are.
ROBOT_NAMES: tuple[str, ...] = tuple(dict.fromkeys((
    *_robot_name.NAMES_LOWER, _robot_name.WAKE_MISHEARING.lower(),
    *(h.lower() for h in _robot_name.MISHEARD_AS_FORMER), "robot")))
#: The gate row's word for a line admitted on the open window alone.
WHY_OPEN = "open"
#: How far a gate row's stamp may lie from its turn's (853's join).
GATE_MATCH_S = 1.5
#: The outcomes of a robot line that played (whole or cut).
PLAYED = ("spoken", "cut", "cancelled")
SPEAKER_TAG = "speaker_"
#: `brain.social.addressing.ROSTER_CANNOT_TELL`: a roster the gate could not
#: read admits a line in a closed conversation without opening it.
ROSTER_CANNOT_TELL = frozenset({"stale", "no-row", "no-ts"})
#: The live gate's reasons the replay re-reads rather than trusts: the
#: question floor's, which before 843 read the lost line as a question.
FLOOR_WHYS = frozenset({"question", "spoke"})

_TAG = re.compile(r"\[[A-Z_]+(?::[^\]]*)?\]")
_CAPITAL_WORD = r"([A-Z][a-z][\w'’\-]*)"
_OTHER_CLOSING_RE = re.compile(r"[,;:\-–—]\s*" + _CAPITAL_WORD + r"\s*[.?!…]*\s*$")
_OTHER_OPENING_RE = re.compile(
    r"^\s*(?i:hey|hi|hello|hiya|yo|oi|okay|ok|thanks|thank you|sorry|bye|goodbye)"
    r"[\s,]+" + _CAPITAL_WORD + r"\b(?!['’]s)")
#: `brain.social.addressing.OTHER_CALL_NOT_NAMES` and `CALL_OPENERS`' words.
OTHER_CALL_NOT_NAMES: frozenset[str] = frozenset({
    "i", "man", "dude", "bro", "buddy", "mate", "sir", "guys", "everyone",
    "everybody", "all", "folks", "yeah", "yes", "no", "right", "too",
    "then", "now", "though", "anyway", "again", "here", "there", "please",
    "lol", "haha", "god", "jesus", "christ",
})
CALL_OPENER_WORDS: frozenset[str] = frozenset({
    "hey", "hi", "hello", "hiya", "howdy", "yo", "oi", "oy", "okay", "ok", "oh", "ah",
    "um", "uh", "er", "listen", "look", "please", "sorry", "excuse", "me", "pardon",
    "thanks", "thank", "you", "morning", "good", "afternoon", "evening", "night",
    "goodnight", "bye", "goodbye",
})


# ------------------------------------------------------------- the readings


def name_in(text: Any, names: Sequence[str] = ROBOT_NAMES) -> bool:
    """Does the line carry one of the robot's names (`name_token`'s word
    match)? Pure."""
    words = {w.lower() for w in re.findall(r"[^\W_][\w'’\-]*", str(text or ""))}
    return any(n in words for n in names)


def other_call(text: Any, names: Sequence[str] = ROBOT_NAMES) -> str | None:
    """`addressing.other_call`: a capitalised name in a calling position
    that is not the robot's. Pure."""
    text = str(text or "")
    robot = {n.lower() for n in names}
    for pattern in (_OTHER_CLOSING_RE, _OTHER_OPENING_RE):
        found = pattern.search(text)
        if found is None:
            continue
        word = found.group(1)
        low = word.lower()
        if low in robot or low in CALL_OPENER_WORDS or low in OTHER_CALL_NOT_NAMES:
            continue
        return word
    return None


def known_from(*, labelled: Iterable[Mapping[str, Any]] = (),
               people: Mapping[str, Any] | None = None,
               robot_names: Sequence[str] = ROBOT_NAMES) -> frozenset[str]:
    """`known_names.from_rows` without the room: who it knows by name. Pure."""
    def low(name: Any) -> str:
        return " ".join(str(name or "").split()).strip().lower()

    robot = {low(n) for n in robot_names}
    out = {low(r.get("label")) for r in labelled if low(r.get("label"))}
    records = (people or {}).get("people") if isinstance(people, Mapping) else None
    if isinstance(records, Mapping):
        for key, record in records.items():
            names = [low(key)]
            if isinstance(record, Mapping):
                names.append(low(record.get("display")))
                names += [low(a) for a in (record.get("aliases") or ()) if isinstance(a, str)]
            names = [n for n in names if n]
            if not any(n in robot for n in names):
                out.update(names)
    return frozenset(n for n in out if n and n not in robot
                     and n not in ("someone", "somebody", "nobody"))


def eased(doubt: float, since: float | None, now: float,
          window_s: float = REPLY_WINDOW_S) -> float:
    """`doubt.eased`. Pure."""
    if doubt <= 0.0 or since is None:
        return max(0.0, doubt)
    return max(0.0, doubt * (1.0 - max(0.0, now - since) / max(window_s, 1e-9)))


def at_level(doubt: float, lines: float) -> bool:
    """`doubt.at_level`. Pure."""
    return doubt >= max(float(DOUBT_LINES_MIN), float(lines)) - DOUBT_HALF_LINE


def _robots_line(row: Mapping[str, Any], canned: Any) -> bool:
    return (row.get("role") == "assistant" and row.get("speech_outcome") == "spoken"
            and not canned(row.get("text")))


def _his(row: Mapping[str, Any]) -> bool:
    return row.get("role") == "user" and row.get("source") in ("voice", "web")


def floor(rows: Sequence[Mapping[str, Any]], *, text: str, speaker: str | None,
          speaker_epoch: str | None, n_present: int, ended: Sequence[float],
          age_s: float | None, lexicon: Any, canned: Any,
          window_s: float = REPLY_WINDOW_S) -> tuple[bool, str]:
    """`question_floor.floor` without the mute, the told-silent clause and
    the room emptying (rows before 843 cannot say them): `(open, why)`. Pure."""
    from . import subject

    at = next((i for i in range(len(rows) - 1, -1, -1) if _robots_line(rows[i], canned)),
              None)
    if at is None:
        return False, "no_question"
    asked = rows[at]
    question = "?" in _TAG.sub("", str(asked.get("text") or ""))
    before, after = rows[:at], rows[at + 1:]
    last = next((t for t in reversed(before) if _his(t)), None)
    if any(_his(t) for t in after):
        return False, "answered"
    if not question and age_s is not None and age_s >= window_s:
        return False, "window"
    if (last is not None and speaker and last.get("speaker") and n_present > 1
            and speaker_epoch and last.get("speaker_epoch") == speaker_epoch
            and last.get("speaker") != speaker):
        return False, "other_speaker"
    if len(ended) >= ENDED_EDGES:
        return False, "conversation"
    about = subject.words(asked.get("text"))
    heard = [t for t in after if t.get("role") == "user" and speaker
             and t.get("speaker") == speaker and not _his(t)]

    def off(said: Any) -> bool:
        mine = subject.words(said)
        return (len(mine) >= SUBJECT_TURN_WORDS
                and not subject.turn_on_words(mine, about, lexicon))

    if any(off(t.get("text")) for t in (*heard, {"text": text})):
        return False, "subject"
    return True, ("question" if question else "spoke")


# ------------------------------------------------------------- the replay


def _addressing(gate: Mapping[str, Any] | None) -> Mapping[str, Any]:
    detail = (gate or {}).get("detail")
    value = detail.get("addressing") if isinstance(detail, Mapping) else None
    return value if isinstance(value, Mapping) else {}


def _floor_detail(gate: Mapping[str, Any] | None) -> Mapping[str, Any]:
    detail = (gate or {}).get("detail")
    value = detail.get("floor") if isinstance(detail, Mapping) else None
    return value if isinstance(value, Mapping) else {}


def _match_gates(turns: Sequence[Mapping[str, Any]],
                 gates: Sequence[Mapping[str, Any]]) -> dict[int, Mapping[str, Any]]:
    """Each heard line of his to its gate row: the nearest within
    `GATE_MATCH_S`, one each (853's join)."""
    pool = sorted((g for g in gates if g.get("at") is not None
                   and g.get("trigger") == "voice"), key=lambda g: g["at"])
    used: set[int] = set()
    out: dict[int, Mapping[str, Any]] = {}
    for row in turns:
        if row.get("role") != "user" or row.get("source") not in ("voice", "overheard"):
            continue
        at = epoch(row.get("ts"))
        if at is None:
            continue
        best, gap = None, GATE_MATCH_S
        for i, gate in enumerate(pool):
            if i in used or gate.get("speaker") not in (None, row.get("speaker")):
                continue
            d = abs(float(gate["at"]) - at)
            if d <= gap:
                best, gap = i, d
        if best is not None:
            used.add(best)
            out[int(row["id"])] = pool[best]
    return out


def line_ends(ledger: Iterable[Mapping[str, Any]]) -> dict[str, float]:
    """845's `line_end` per run: the Pi's `body.speaker` drain, else the
    gateway's `speech_outcome_set` (the newest of each). Pure."""
    speaker: dict[str, float] = {}
    gateway: dict[str, float] = {}
    for row in ledger:
        data = row.get("json") if isinstance(row.get("json"), Mapping) else row
        run = data.get("run_id") if isinstance(data, Mapping) else None
        at = epoch(row.get("ts"))
        if not run or at is None:
            continue
        if data.get("event") == "body.speaker":
            speaker[str(run)] = at
        elif data.get("event") == "speech_outcome_set":
            gateway[str(run)] = at
    return {**gateway, **speaker}


def refused(turns: Sequence[Mapping[str, Any]], gates: Sequence[Mapping[str, Any]], *,
            ends: Mapping[str, float] | None = None, ended: Sequence[float] = (),
            known: Collection[str] = (), lexicon: Any = None, canned: Any = None,
            doubt_lines: float = DOUBT_LINES,
            window_s: float = REPLY_WINDOW_S) -> frozenset[int]:
    """The ids of his voice lines admitted live that the landed rule reads
    as overheard, on the day's live-session `turns` (oldest first) and its
    voice gate rows (`{"at": epoch, **json}`). A refused line's reply is
    taken out of what follows (it would not have been said). PURE."""
    canned = canned or (lambda _t: False)
    ends = ends or {}
    known_low = {str(k).lower() for k in known}
    gate_of = _match_gates(turns, gates)
    stop = min((float(g["at"]) for g in gates if "renewal" in _addressing(g)
                and g.get("at") is not None), default=None)
    prompt_of = {str(t.get("run_id")): int(t["id"]) for t in turns
                 if t.get("role") == "user" and t.get("run_id")}
    events: list[tuple[float, int, str, Mapping[str, Any]]] = []
    end_of: dict[int, float] = {}
    for t in turns:
        at = epoch(t.get("ts"))
        if at is None:
            continue
        if t.get("role") == "user":
            events.append((at, 2, "his", t))
        elif t.get("role") == "assistant":
            end = ends.get(str(t.get("run_id") or ""))
            if end is None:
                end = at + max(0.0, float(t.get("spoken_ms") or 0) / 1000.0)
            end_of[int(t["id"])] = end
            played = t.get("speech_outcome") in PLAYED and not canned(t.get("text"))
            if played:
                start = max(at - 60.0, end - float(t.get("spoken_ms") or 0) / 1000.0)
                events.append((start, 1, "start", t))
                events.append((end, 1, "end", t))
            else:
                events.append((at, 1, "noreply", t))
    events.sort(key=lambda e: (e[0], e[1]))

    out: set[int] = set()
    seen: list[Mapping[str, Any]] = []
    state = {"open": False, "who": None, "spoke_at": None, "speaking": None,
             "doubt": 0.0, "doubt_at": None, "doubt_closed": False, "end_of": end_of}

    def close(now: float, by_doubt: bool = False) -> None:
        state.update(open=False, who=None, spoke_at=None, doubt_at=now,
                     doubt_closed=by_doubt)
        if not by_doubt:
            state["doubt"] = 0.0

    def opened(who: Any) -> None:
        state.update(open=True, who=who, spoke_at=None, doubt=0.0, doubt_at=None,
                     doubt_closed=False)

    for at, _o, kind, row in events:
        if stop is not None and at >= stop - GATE_MATCH_S:
            break
        if kind != "his":
            prompt = prompt_of.get(str(row.get("run_id") or ""))
            if prompt is not None and prompt in out:
                continue
        speaking = state["speaking"]
        if (state["open"] and state["spoke_at"] is not None and speaking is None
                and at - state["spoke_at"] >= window_s):
            close(state["spoke_at"] + window_s)
        if kind == "start":
            state["speaking"] = at
            continue
        if kind == "end":
            seen.append(row)
            state["speaking"] = None
            if state["open"]:
                state["spoke_at"] = at
            continue
        if kind == "noreply":
            seen.append(row)
            if state["open"] and state["spoke_at"] is None:
                state["spoke_at"] = at
            continue
        gate = gate_of.get(int(row["id"]))
        ad = _addressing(gate)
        why = str(ad.get("why") or (WHY_OPEN if row.get("source") == "voice" else ""))
        if row.get("source") != "voice":
            seen.append(row)
            continue
        verdict = _judge(row, at, why, ad, _floor_detail(gate), state, seen, known_low,
                         lexicon, canned, ended, doubt_lines, window_s, close, opened)
        if verdict:
            seen.append(row)
        else:
            out.add(int(row["id"]))
            seen.append({**row, "source": "overheard"})
    return frozenset(out)


def _judge(row, at, why, ad, fl, state, seen, known, lexicon, canned, ended,
           doubt_lines, window_s, close, opened) -> bool:
    """One live-admitted line of his under the landed rule: True admitted."""
    text = str(row.get("text") or "")
    speaker = row.get("speaker")
    n_present = int(fl.get("n_present") or 1)
    if name_in(text):
        opened(speaker or state["who"])
        return True
    other = other_call(text)
    if other is not None and other.lower() in known:
        return False
    if why == "in_flight" or why.startswith("cannot_tell"):
        #: A fragment already being answered, or a blind room: admitted, no
        #: state moved (`step_voice`'s first and fifth clauses).
        return True
    if why == "dismissal":
        close(at)
        return True
    if why != WHY_OPEN and why not in FLOOR_WHYS:
        #: The live gate admitted it on something besides the window and the
        #: floor (a reply to an opening, a wake, an arrival's window).
        opened(speaker or state["who"])
        return True
    gaze = bool(fl.get("gaze"))
    unmuted = bool((ad.get("unmute") or {}).get("admits"))
    rows = [r for r in seen][-FLOOR_SCAN:]
    asked = next((r for r in reversed(rows) if _robots_line(r, canned)), None)
    age = None
    edges: list[float] = []
    if asked is not None:
        asked_at = epoch(asked.get("ts")) or at
        end = state["end_of"].get(int(asked["id"])) if asked.get("id") is not None else None
        age = at - (end if end is not None else asked_at)
        edges = [e for e in ended if asked_at < e <= at]
    fopen, fwhy = floor(rows, text=text, speaker=speaker,
                        speaker_epoch=row.get("speaker_epoch"), n_present=n_present,
                        ended=edges, age_s=age, lexicon=lexicon, canned=canned,
                        window_s=window_s)
    if not state["open"]:
        by = ("question" if fopen and fwhy == "question" else
              "spoke" if fopen and fwhy == "spoke" else "unmute" if unmuted else None)
        if by is None or (state["doubt_closed"] and by == "spoke"):
            roster = str(ad.get("roster") or "").strip().lower()
            return roster in ROSTER_CANNOT_TELL and not state["doubt_closed"]
        opened(speaker)
        return True
    who = str(state["who"] or "").lower()
    mine = str(speaker or "").lower()
    if (n_present > 1 and who.startswith(SPEAKER_TAG) and mine.startswith(SPEAKER_TAG)
            and who != mine):
        return False
    fits = True if (fopen and fwhy in ("spoke", "question")) else (
        False if fwhy == "subject" else None)
    direct = gaze or unmuted or (fopen and fwhy == "question") or other is not None
    if direct or fits is True:
        state.update(doubt=0.0, doubt_at=at if state["doubt"] else state["doubt_at"])
        return True
    doubt = eased(state["doubt"], state["doubt_at"], at, window_s)
    if fits is False:
        doubt += DOUBT_LINE
        state.update(doubt=doubt, doubt_at=at)
    elif doubt != state["doubt"]:
        state.update(doubt=doubt, doubt_at=at)
    if at_level(doubt, doubt_lines):
        close(at, by_doubt=True)
        state["doubt"] = doubt
        return False
    return True


__all__ = [
    "DOUBT_LINES", "DOUBT_LINES_MIN", "DOUBT_HALF_LINE", "DOUBT_LINE", "REPLY_WINDOW_S",
    "ROBOT_NAMES", "at_level", "eased", "floor", "known_from", "line_ends", "name_in",
    "other_call", "refused",
]
