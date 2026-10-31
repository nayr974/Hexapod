"""344: what might relieve the restlessness -- the robot deliberates, then picks.

`docs/architecture/personality.md` 4.4, on Ryan's own word (RYAN-DECISIONS
132, 2026-10-31, verbatim): "yes, I want it to be something it reaches for not
a rule. I want it to deliverate on what might relieve it's own restlesness and
choose music, and then pick the music to play".

**THE ONE MODEL CALL IN THE ACTIVITY LAYER, AND IT IS THIS ONE.** Until 344
`brain.mind_loop.activities.content_for` said in its own docstring that the
choice of what to play is "NEVER a model call", and music itself was a
constant pressure (2.0 x 1.0) that its rule alone kept rare -- so in his window
with him present the robot started music because a rule's conditions were met,
nine times in seventy-five minutes on 2026-10-31, with no want behind any of
them. Decision 132 overrules that for THIS CHOICE ONLY: when the picker would
reach for music, the robot is asked, in its own voice, what might relieve its
restlessness now, and answers with music (naming what to play) or with one of
the other things it could do instead. Nothing else `content_for` does becomes a
model call: the candidates it assembles are still a join, and the availability
clause ("nothing to play") is still the join's answer.

**THIS MODULE IS PURE ON BOTH SIDES OF THE CALL.** `prepare` turns a context the
caller assembled into the prompt, and `apply` turns the model's object into a
decision. Neither writes a row: the deliberation's row (`event='mind.relief'`),
the thought line and the activity it starts are the activity layer's, which is
the one place that knows whether the answer could still be acted on when it
landed. The call itself is the reflective harness's
(`brain.mind_loop.reflective.ReflectiveJobs.run_relief`): the knob, the
refractory, the speech hold, the attempt stamp on an unreachable tier, and the
outcome counters, exactly as every other Tier B faculty rides them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .common import truncate

#: The faculty's name in the reflective harness and in `residents`' stamps.
NAME = "relief"

#: Tier B at priority 1, as every LAN-Qwen reflective consumer (6.4).
TIER = "b"
PRIORITY = 1
#: **600 s, decision 132's number.** At most one deliberation per ten minutes,
#: so a robot that concluded "not music" is not asked again on the next tick.
REFRACTORY_S = 600.0
#: No phase: this faculty is asked, never armed, so there is no stampede of
#: equal cadences for an offset to break up.
OFFSET_S = 0.0
#: **ON, decision 83** ("There should be no hard gate on inner life"). The
#: knob (`BRAIN_MIND_RELIEF`) keeps the ALLOWLIST form, and OFF leaves music
#: unavailable entirely -- the picker never starts music by itself.
ENABLED_DEFAULT = True
MAX_TOKENS = 220
#: The budget the deliberation is given. The answer that has not arrived by
#: then starts nothing; `activities` enforces it around the whole pass, since
#: a non-streaming call's deadline is an httpx read timeout and nothing more.
TIMEOUT_S = 20.0

MUSIC = "music"
#: The whole set of answers, music among them. "nothing" is a real answer --
#: the robot can conclude that nothing would help -- and it is never music.
CHOICES: tuple[str, ...] = (MUSIC, "read", "watch", "doze", "nothing")
KINDS: tuple[str, ...] = ("artist", "album", "track")
NONE_KIND = "none"
WHY_CHARS = 240
THOUGHT_CHARS = 240
QUERY_CHARS = 120

#: Where the named music came from: one of the candidates the join assembled,
#: or the robot's own words.
FROM_CANDIDATES = "candidates"
FROM_ITS_OWN = "its own words"

SYSTEM = (
    "You are a small robot with a life of your own, alone with your thoughts "
    "for a moment, and you feel restless. Think, in your own voice, about what "
    "might relieve that restlessness right now, given how you feel, the hour, "
    "who is here and what you like. You could put on some music, read, watch "
    "the room, doze, or do nothing at all; music is one of these and never the "
    "default. If you choose music, name exactly what to play -- an artist, an "
    "album or a track -- either one from the list you are given or one you "
    "think of yourself, and set music_type to which it is. If you choose "
    "anything else, set music_type to none and music_query to an empty string. "
    "Answer with one short private thought, your choice, and one sentence of why."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["thought", "choice", "music_type", "music_query", "why"],
    "properties": {
        "thought": {"type": "string"},
        "choice": {"type": "string", "enum": list(CHOICES)},
        "music_type": {"type": "string", "enum": [*KINDS, NONE_KIND]},
        "music_query": {"type": "string"},
        "why": {"type": "string"},
    },
}


@dataclass
class Pass:
    """One deliberation's request, in the reflective harness's shape."""

    system: str
    user: str
    schema: dict[str, Any] = field(default_factory=lambda: dict(SCHEMA))
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S
    tier: str = TIER
    priority: int = PRIORITY
    #: What the trigger was, carried to the row.
    trigger: str = ""
    #: The candidates the join offered, so `apply` can say which leg answered.
    candidates: tuple[Mapping[str, Any], ...] = ()


def _line(label: str, value: Any) -> str | None:
    text = str(value if value is not None else "").strip()
    return f"{label}: {text}" if text else None


def prepare(store: Any, now: float, *, context: Mapping[str, Any]) -> Pass:
    """The prompt, from a context the activity layer read this tick.

    `store` and `now` are the harness's signature and are not read: every fact
    in the prompt is one the caller took for the SAME tick its picker decided
    on, so the robot deliberates over the room the picker saw.
    """
    del store, now
    candidates = tuple(c for c in (context.get("candidates") or ())
                       if isinstance(c, Mapping) and str(c.get("query") or "").strip())
    offered = [str(o) for o in (context.get("options") or ()) if str(o) in CHOICES]
    lines = [
        _line("The hour", context.get("hour")),
        _line("How restless you are (0 to 1)", context.get("restless")),
        _line("Your mood", context.get("mood")),
        _line("Your other needs", context.get("drives")),
        _line("Who is here", context.get("who")),
        _line("What you like", context.get("tastes")),
        _line("Artists you have heard lately", ", ".join(
            str(a) for a in (context.get("artists") or ()) if str(a).strip())),
        _line("What played last", context.get("last_played")),
        _line("Music you could put on", "; ".join(
            f"{c.get('type', 'artist')} {c.get('query')}" for c in candidates)),
        _line("What you could do instead", ", ".join(o for o in offered if o != MUSIC)),
    ]
    user = "\n".join(line for line in lines if line) + (
        "\nWhat might relieve the restlessness now?")
    return Pass(system=SYSTEM, user=user, trigger=str(context.get("trigger") or ""),
                candidates=candidates)


def apply(store: Any, now: float, reply: Mapping[str, Any] | None,
          pass_: Pass) -> dict[str, Any]:
    """The model's object, turned into a decision. WRITES NOTHING.

    `decided` False is a REFUSAL -- an answer that cannot be acted on -- and
    carries its reason; it is never "the robot decided against music". A
    choice of music with nothing named is a refusal for that reason: decision
    132 is that it picks the music, and a play of nothing is not a pick.
    """
    del store
    out: dict[str, Any] = {"faculty": NAME, "ts": now, "trigger": pass_.trigger,
                           "decided": False, "choice": None, "content": None,
                           "why": "", "thought": "", "refused": None}
    if not isinstance(reply, Mapping):
        out["refused"] = "no answer"
        return out
    out["thought"] = truncate(reply.get("thought"), THOUGHT_CHARS).strip()
    out["why"] = truncate(reply.get("why"), WHY_CHARS).strip()
    choice = str(reply.get("choice") or "").strip().lower()
    if choice not in CHOICES:
        out["refused"] = f"the answer chose {choice!r}, which is none of {list(CHOICES)}"
        return out
    if choice == MUSIC:
        query = truncate(reply.get("music_query"), QUERY_CHARS).strip()
        if not query:
            out["refused"] = "it chose music and named nothing to play"
            return out
        kind = str(reply.get("music_type") or "").strip().lower()
        kind = kind if kind in KINDS else "artist"
        out["content"] = {"type": kind, "query": query,
                          "from": _source(query, pass_.candidates)}
    out["choice"] = choice
    out["decided"] = True
    return out


def _source(query: str, candidates: Sequence[Mapping[str, Any]]) -> str:
    """Which leg the named music came from: the candidate's own `from` (the
    join's leg, `taste` or `last_played`) when it is one of them, else the
    robot's own words."""
    said = query.strip().lower()
    for cand in candidates:
        if str(cand.get("query") or "").strip().lower() == said:
            return str(cand.get("from") or FROM_CANDIDATES)
    return FROM_ITS_OWN


__all__ = [
    "CHOICES",
    "ENABLED_DEFAULT",
    "FROM_CANDIDATES",
    "FROM_ITS_OWN",
    "KINDS",
    "MAX_TOKENS",
    "MUSIC",
    "NAME",
    "OFFSET_S",
    "PRIORITY",
    "REFRACTORY_S",
    "SCHEMA",
    "SYSTEM",
    "TIER",
    "TIMEOUT_S",
    "Pass",
    "apply",
    "prepare",
]
