"""364: what it wants to say is deliberated, and goes on the agenda.

`docs/architecture/personality.md` 3.4 (motives and the agenda: deliberation
as an agenda writer), with 4.1. The agenda is the one path from wanting to
speech, and until 364 every item on it was RESIDUE of other work -- the nightly
faculties, intentions, rituals, expectation, activities, mulling's ideas.
Nothing asked the robot the direct question, so on a day with no residue it
had nothing of its own to bring up to the person in front of it. This faculty
asks it: "what, if anything, do I want to say to this person, and when?"

**A NEW FACULTY, NOT A WIDENED RELIEF.** 354's `relief` already writes ONE
agenda item (its `converse` choice), and it was read first, as the brief says.
It is not this question: relief is asked when the robot is RESTLESS and the
item is one of ten ways out of that feeling, about nobody in particular;
this is asked when a KNOWN PERSON is here (or has just arrived) and the
question is about THEM. Widening relief would have put a person, a roster and
an addressing state into a deliberation whose trigger is a drive level, and
made a NOTHING to "what relieves you" mean the same as a NOTHING to "what do
you want to tell Ryan". So the question is its own module, and everything that
is NOT the question is relief's, shared: the reflective harness's
`_pass_once` (knob, refractory stamp, the speech hold at the tier call, the
attempt stamp on an unreachable tier, the outcome counters) through
`ReflectiveJobs.run_asked` and `asked_due`, which `run_relief` and
`relief_due` now ride too, and the one agenda writer `agenda.offer`, which
relief's bid now goes through as well.

**THIS MODULE IS PURE ON BOTH SIDES OF THE CALL**, relief's shape: `prepare`
turns a context the caller assembled into the prompt, and `apply` turns the
model's object into a decision. Neither writes a row. The writer is
`brain.mind_loop.say`, which owns the triggers, the duplicate rules (the
agenda's own `ident` and `spent_today`, and its `key_for` topic identity) and
the one `agenda.add` -- and nothing else: no act, no gate, no speech.

**THE ITEM IS A WANT, NEVER A LINE.** The schema's field is `want`, and the
prompt says what relief's `converse` says: you are not speaking now, and the
moment and the one turn that raise it write the words.

**A SOURCE IS AN ID THE PROMPT OFFERED, AND NOTHING ELSE.** Each moment,
curiosity, made piece and reading shown to the model is given a short id that
maps to a row the caller READ this tick (so it exists); an answer citing an
id that was not offered is REFUSED (`unknown_source`), counted, and never
written.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import agenda
from .common import truncate

#: The faculty's name in the reflective harness and in `residents`' stamps.
NAME = "say"
#: Tier B at priority 1, as every LAN-Qwen reflective consumer (6.4).
TIER = "b"
PRIORITY = 1
#: **1800 s, the brief's number**, overridable by `BRAIN_MIND_SAY_REFRACTORY_S`
#: (`brain.mind_loop.say.refractory_from_env`). One ask per half hour at most,
#: and a NOTHING starts it exactly as an item does: "nothing" is an answer.
REFRACTORY_S = 1800.0
REFRACTORY_ENV = "BRAIN_MIND_SAY_REFRACTORY_S"
#: Asked, never armed: there is no stampede for a phase to break up.
OFFSET_S = 0.0
MAX_TOKENS = 360
#: The budget the deliberation is given, enforced around the whole pass by
#: `ReflectiveJobs.run_asked` (relief's reason: a non-streaming deadline is an
#: httpx read timeout and nothing more).
TIMEOUT_S = 20.0

#: The agenda origin. Declared in `agenda.SHELF_LIFE_S` and `VALUE_BY_ORIGIN`.
ORIGIN = "deliberation"
#: The ledger row the writer appends for every ask, whatever it answered.
EVENT = "mind.say"

NOTHING = "nothing"
ONE = "one"
ANSWERS: tuple[str, ...] = (NOTHING, ONE)

#: The shelf life the answer may ask for, in hours, and what it is clamped to.
#: The floor is half an hour (the agenda's `collect` runs every ten minutes,
#: so a shorter item could expire between the ticks that could raise it); the
#: ceiling is a day, which is also the table's entry for the origin.
SHELF_MIN_H = 0.5
SHELF_MAX_H = 24.0

WANT_CHARS = 200
WHY_CHARS = 240
THOUGHT_CHARS = 240
#: How many of each kind of thing one prompt offers as a source.
MOMENT_OFFER = 6
CURIOSITY_OFFER = 3
MADE_OFFER = 2
READ_OFFER = 3
AGENDA_SHOWN = 6

#: The refusal reasons, one spelling each: the row's `refused` and the
#: `/health.mind.say.refused_by` keys.
REFUSED_NOT_OBJECT = "not an object"
REFUSED_ANSWER = "bad answer"
REFUSED_NO_WANT = "one item and no want"
REFUSED_MOMENT = "bad moment"
REFUSED_SHELF = "bad shelf"
REFUSED_SOURCES = "bad sources"
REFUSED_UNKNOWN_SOURCE = "unknown_source"
REFUSALS: tuple[str, ...] = (REFUSED_NOT_OBJECT, REFUSED_ANSWER, REFUSED_NO_WANT,
                             REFUSED_MOMENT, REFUSED_SHELF, REFUSED_SOURCES,
                             REFUSED_UNKNOWN_SOURCE)

SYSTEM = (
    "You are a small robot with a life of your own. Someone you know is here. "
    "Think, privately and in your own voice, about whether there is anything YOU "
    "want to bring up with them: something from today, something you have been "
    "turning over, a question you have for them, something you made or read. "
    "Nothing is a good answer when there is nothing you genuinely want to say, "
    "and you should give it then. "
    "You are not speaking now and you are not writing a line to say: if there is "
    "one thing, write the WANT in your own words -- what you would like to talk "
    "about, never the sentence you would say -- and someone else decides whether "
    "and when it is raised, and finds the words then. "
    "Choose the moment that would suit it from the list you are given, how many "
    #: BRIEF 613: the range is the clamp's own (`decide` clamps shelf_hours).
    f"hours it stays worth raising (between {SHELF_MIN_H:g} and {SHELF_MAX_H:g}), "
    "and the ids of the things "
    "you were shown that it draws on -- only ids you were shown, or none. "
    "Do not repeat something already on your list for them. "
    "If your answer is nothing, want is an empty string, moment is any, "
    "shelf_hours is 0 and sources is empty. "
    "Answer with one short private thought, your answer, and one sentence of why."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["thought", "answer", "want", "moment", "shelf_hours", "sources", "why"],
    "properties": {
        "thought": {"type": "string"},
        "answer": {"type": "string", "enum": list(ANSWERS)},
        "want": {"type": "string"},
        #: BRIEF 376: the moments a raiser asks at, and no others.
        "moment": {"type": "string", "enum": list(agenda.RAISE_MOMENTS)},
        "shelf_hours": {"type": "number"},
        "sources": {"type": "array", "items": {"type": "string"}},
        "why": {"type": "string"},
    },
}


@dataclass
class Pass:
    """One deliberation's request, in the reflective harness's shape."""

    system: str
    user: str
    schema: dict[str, Any] = field(default_factory=lambda: copy.deepcopy(SCHEMA))
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S
    tier: str = TIER
    priority: int = PRIORITY
    trigger: str = ""
    #: The person, as the roster keys them (`id:<Name>`), and the name.
    target: str = ""
    name: str = ""
    #: `{offered id: (kind, the row's own key)}`: the ONLY ids an answer may
    #: cite. Each was read from the store by the caller this tick.
    offered: dict[str, tuple[str, str]] = field(default_factory=dict)


def _line(label: str, value: Any) -> str | None:
    text = str(value if value is not None else "").strip()
    return f"{label}: {text}" if text else None


def _offer(kind: str, prefix: str, rows: Sequence[Mapping[str, Any]], limit: int,
           offered: dict[str, tuple[str, str]]) -> list[str]:
    """`<id>: <text>` lines for up to `limit` rows, recording each id offered.

    A row with no key or no text is not offered: an id that maps to nothing
    is exactly the fabricated source this faculty refuses.
    """
    lines: list[str] = []
    for row in rows:
        key = str(row.get("key") or "").strip()
        text = str(row.get("text") or "").strip().replace("\n", " ")
        if not key or not text:
            continue
        sid = f"{prefix}{len(lines) + 1}"
        offered[sid] = (kind, key)
        lines.append(f"{sid}: {truncate(text, 200)}")
        if len(lines) >= limit:
            break
    return lines


def prepare(store: Any, now: float, *, context: Mapping[str, Any]) -> Pass:
    """The prompt, from a context the brain-side tick read THIS tick.

    `store` and `now` are the harness's signature and are not read (relief's
    rule): every fact is one the caller took for the same tick it decided to
    ask on. The context's lists are `[{"key": <row key>, "text": ...}]`.
    """
    del store, now
    offered: dict[str, tuple[str, str]] = {}
    moments = _offer("moment", "m", context.get("moments") or (), MOMENT_OFFER, offered)
    curiosities = _offer("curiosity", "c", context.get("curiosities") or (),
                         CURIOSITY_OFFER, offered)
    made = _offer("made", "w", context.get("made") or (), MADE_OFFER, offered)
    read = _offer("read", "r", context.get("read") or (), READ_OFFER, offered)
    agenda_now = [truncate(str(s), 120) for s in (context.get("agenda") or ())
                  if str(s).strip()][:AGENDA_SHOWN]
    name = str(context.get("name") or "").strip()

    def block(head: str, lines: Sequence[str]) -> str | None:
        return f"{head}:\n" + "\n".join(f"- {x}" for x in lines) if lines else None

    parts = [
        _line("Who is here", name),
        _line("How they came to be here", context.get("trigger")),
        _line("The hour", context.get("hour")),
        _line("Your mood", context.get("mood")),
        _line("How your last conversation with them ended", context.get("last_close")),
        block("What happened today (moments)", moments),
        block("Your open questions (curiosities)", curiosities),
        block("What you made today", made),
        block("What you read or thought about today", read),
        block("Already on your list to bring up with them", agenda_now),
        _line("The moments a want can wait for", ", ".join(agenda.RAISE_MOMENTS)),
    ]
    user = "\n".join(p for p in parts if p) + (
        f"\nWhat, if anything, do you want to say to {name or 'them'}, and when?")
    return Pass(system=SYSTEM, user=user, trigger=str(context.get("trigger") or ""),
                target=str(context.get("target") or ""), name=name, offered=offered)


def apply(store: Any, now: float, reply: Mapping[str, Any] | None,
          pass_: Pass) -> dict[str, Any]:
    """The model's object, turned into a decision. WRITES NOTHING.

    `decided` is `NOTHING`, `ONE`, or None for a REFUSAL, which carries its
    reason (one of `REFUSALS`) and is never a NOTHING: the robot that answered
    garbage did not conclude it had nothing to say.
    """
    del store
    out: dict[str, Any] = {"faculty": NAME, "ts": now, "trigger": pass_.trigger,
                           "target": pass_.target, "decided": None, "refused": None,
                           "thought": "", "why": "", "want": "", "moment": None,
                           "shelf_s": None, "sources": [],
                           "offered": sorted(pass_.offered)}
    if not isinstance(reply, Mapping):
        out["refused"] = REFUSED_NOT_OBJECT
        return out
    out["thought"] = truncate(reply.get("thought"), THOUGHT_CHARS).strip()
    out["why"] = truncate(reply.get("why"), WHY_CHARS).strip()
    answer = str(reply.get("answer") or "").strip().lower()
    if answer not in ANSWERS:
        out["refused"] = REFUSED_ANSWER
        out["detail"] = f"answer {answer!r} is none of {list(ANSWERS)}"
        return out
    if answer == NOTHING:
        out["decided"] = NOTHING
        return out
    want = truncate(reply.get("want"), WANT_CHARS).strip()
    if not want:
        out["refused"] = REFUSED_NO_WANT
        return out
    moment = str(reply.get("moment") or "").strip()
    if moment not in agenda.RAISE_MOMENTS:
        out["refused"] = REFUSED_MOMENT
        out["detail"] = f"moment {moment!r} is none of {list(agenda.RAISE_MOMENTS)}"
        return out
    hours = reply.get("shelf_hours")
    if isinstance(hours, bool) or not isinstance(hours, (int, float)) or hours <= 0:
        out["refused"] = REFUSED_SHELF
        out["detail"] = f"shelf_hours {hours!r} is not a positive number"
        return out
    cited = reply.get("sources")
    if not isinstance(cited, list) or not all(isinstance(s, str) for s in cited):
        out["refused"] = REFUSED_SOURCES
        return out
    unknown = sorted({s.strip() for s in cited} - set(pass_.offered))
    if unknown:
        out["refused"] = REFUSED_UNKNOWN_SOURCE
        out["detail"] = f"cited {unknown}, which were not offered"
        out["unknown_sources"] = unknown
        return out
    out["want"] = want
    out["moment"] = moment
    out["shelf_s"] = round(min(max(float(hours), SHELF_MIN_H), SHELF_MAX_H) * 3600.0, 1)
    out["sources"] = [{"id": s, "kind": pass_.offered[s][0], "key": pass_.offered[s][1]}
                      for s in dict.fromkeys(c.strip() for c in cited)]
    out["decided"] = ONE
    return out


def agenda_item(decided: Mapping[str, Any]) -> agenda.Item:
    """THE ONE agenda item a deliberation offers: its want, its moment, its
    shelf, for its person. A want, never a line -- nothing here speaks."""
    target = str(decided.get("target") or "") or None
    return agenda.Item(subject=str(decided.get("want") or ""), origin=ORIGIN,
                       target=target,
                       best_moment=str(decided.get("moment") or agenda.MOMENT_ANY),
                       shelf_life_s=float(decided.get("shelf_s") or 0.0) or None,
                       why=truncate(decided.get("why"), WHY_CHARS))


#: BRIEF 380 (3): the reaction's origin, the agenda's own constant. A
#: reaction is a want about what he JUST did, written by the inner life's scene
#: pass through this faculty's writer (`brain.mind_loop.say.offer_reaction`).
REACTION_ORIGIN = agenda.REACTION_ORIGIN


def reaction_item(want: str, *, event_text: str, event_id: Any,
                  target: str | None = None, immediate: str = "",
                  immediate_match: str = "", now: float | None = None,
                  voice: str = "") -> agenda.Item:
    """THE ONE agenda item a scene pass offers: what the robot would say about
    what he just did, bound to the scene event (its text and ledger id), at
    `any`, on the reaction's own shelf and value. A want, never a line.

    BRIEF 382: an IMMEDIATE reaction (`immediate` one of
    `agenda.IMMEDIATE_KINDS`, `now` its instant) carries a `must_by` at the end
    of its shelf -- the decider's existing immediacy -- and nothing else
    changes: the same subject, moment, shelf and binding.
    """
    if immediate and immediate not in agenda.IMMEDIATE_KINDS:
        raise ValueError(f"immediate {immediate!r} is not one of {agenda.IMMEDIATE_KINDS}")
    if immediate and now is None:
        raise ValueError("an immediate reaction needs its instant for its must_by")
    text = truncate(event_text, agenda.EVENT_TEXT_CHARS).strip()
    return agenda.Item(subject=truncate(want, WANT_CHARS).strip(),
                       origin=REACTION_ORIGIN, target=target,
                       best_moment=agenda.MOMENT_ANY,
                       shelf_life_s=agenda.REACTION_SHELF_S,
                       must_by=(float(now) + agenda.REACTION_SHELF_S
                                if immediate and now is not None else None),
                       why=truncate(f"what just happened: {text}", WHY_CHARS),
                       event_id=str(event_id), event_text=text,
                       immediate=immediate,
                       immediate_match=str(immediate_match or "") if immediate else "",
                       #: BRIEF 740 (4): its voice class (`agenda.voice_class`).
                       voice=voice if voice in agenda.VOICE_CLASSES else "")


__all__ = [
    "REACTION_ORIGIN",
    "reaction_item",
    "ANSWERS",
    "EVENT",
    "MAX_TOKENS",
    "NAME",
    "NOTHING",
    "OFFSET_S",
    "ONE",
    "ORIGIN",
    "PRIORITY",
    "REFRACTORY_ENV",
    "REFRACTORY_S",
    "REFUSALS",
    "SCHEMA",
    "SHELF_MAX_H",
    "SHELF_MIN_H",
    "SYSTEM",
    "TIER",
    "TIMEOUT_S",
    "Pass",
    "agenda_item",
    "apply",
    "prepare",
]
