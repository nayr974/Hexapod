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

**354: RESTLESSNESS HAS MORE THAN ONE RELIEF.** Ryan, 2026-10-31 (decision
135, verbatim): "Music should be one option to resolve its restlessness - what
other options are it prompted with? In my mind, it could research a random
topic, go further in depth on a curiosity, reflect on memories, play music,
start a conversation, or perform any other random enrichment activity like
writing a poem or doing something else." So the set is his, each choice is
mapped to a doer that already exists or to one small new one, and the
activity layer names the doer on every `mind.relief` row:

  * `research` -- a topic the robot names, through the inner life's EXISTING
    research pass (`InnerLife.mull`, `research_budget`);
  * `curiosity` -- ONE of the armed curiosities this prompt offered, by its
    id, through the same read path. An id that was not offered is REFUSED
    here (`not_offered`) and never followed;
  * `remember` -- replay or reverie run on demand, inside its own refractory;
  * `music` -- as 344 built it;
  * `converse` -- a BID: one agenda item with origin `relief`. The inner
    voice never speaks and never acts by itself (decision 83);
  * `make` -- a few lines in its own voice, written IN THIS ANSWER (`text`),
    stored as one `mind.made` row and offered to the agenda; never spoken.
    **SUPERSEDED BY 370 (decision 143)**: make, research, curiosity and
    remember now name a GOAL and a plan of two to four steps (`plan`), which
    `mind.goals` mints and the step faculty works one step per pass;
    `mind.made` is written once, when the goal completes;
  * `read`, `watch`, `doze`, `nothing` -- as 344 built them.

**THE ENUM PER TICK.** `schema_for(offered)` is the schema the call carries:
`SCHEMA` itself while music is on offer (344's request arm pins that equality,
unedited), and `SCHEMA` WITHOUT `music` in the `choice` enum while it is not --
so a closed door is not a word the model can answer with. Every other option
the tick did not offer stays in the enum (344's pin forces the full set while
music is offered) and `apply` refuses it as `not_offered`, counted and never
acted on.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import agenda
from .common import spelled, truncate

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
#: 354: 220 until a `make` answer had to carry the piece itself -- a few lines
#: of verse beside the thought and the why. Raised, not removed: the budget
#: below still bounds the call.
MAX_TOKENS = 480
#: The budget the deliberation is given. The answer that has not arrived by
#: then starts nothing; `activities` enforces it around the whole pass, since
#: a non-streaming call's deadline is an httpx read timeout and nothing more.
TIMEOUT_S = 20.0

MUSIC = "music"
READ = "read"
WATCH = "watch"
DOZE = "doze"
NOTHING = "nothing"
#: 354: the choices Ryan named (decision 135).
RESEARCH = "research"
CURIOSITY = "curiosity"
REMEMBER = "remember"
CONVERSE = "converse"
MAKE = "make"
#: BRIEF 928 (a): explore -- read outward from its own ground (`mind.explore`).
EXPLORE = "explore"
#: The whole set of answers, music among them. "nothing" is a real answer --
#: the robot can conclude that nothing would help -- and it is never music.
#: 344's five first, in 344's order; 354's after them; 928's last.
CHOICES: tuple[str, ...] = (MUSIC, READ, WATCH, DOZE, NOTHING,
                            RESEARCH, CURIOSITY, REMEMBER, CONVERSE, MAKE, EXPLORE)
#: 344's four that are not music, which the prompt's "instead" line lists.
BASIC: tuple[str, ...] = (READ, WATCH, DOZE, NOTHING)
#: The choices whose answer must carry a `topic`, and why each needs one.
NEEDS_TOPIC: Mapping[str, str] = {
    RESEARCH: "named no topic to look into",
    CURIOSITY: "named no curiosity",
    MAKE: "named nothing it was making",
    CONVERSE: "named nothing it wanted to talk about",
}
KINDS: tuple[str, ...] = ("artist", "album", "track")
NONE_KIND = "none"
WHY_CHARS = 240
THOUGHT_CHARS = 240
QUERY_CHARS = 120
TOPIC_CHARS = 200
#: 354: the most a `make` answer keeps -- a short poem, a few lines.
TEXT_CHARS = 800
#: 354: how many armed curiosities one prompt offers.
CURIOSITY_OFFER = 3
#: **BRIEF 370: THE CHOICES THAT BECOME GOALS** (decision 143). Make, research,
#: go deeper and reflect are no longer one call each: with no enrichment goal
#: open the answer names what it wants to make or find out (`topic`), why it
#: appeals now (`why`) and a plan of two to four steps (`plan`), and the
#: activity layer mints the goal; with one open, any of the four goes back to
#: it -- one step, through the step faculty -- and creates none.
GOAL_CHOICES: tuple[str, ...] = ("make", "research", "curiosity", "remember")
#: A goal's plan is two to four steps; one, or more than four, is refused.
#: Spelled here, beside the schema the plan arrives in, and read by
#: `mind.goals` (this module imports nothing but the agenda: 364's pin).
PLAN_MIN = 2
PLAN_MAX = 4
PLAN_STEP_CHARS = 160


def plan_of(raw: Any) -> list[str]:
    """The plan's steps as the model named them, blanks dropped, each bounded."""
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, (list, tuple)):
        return []
    return [truncate(str(s).strip(), PLAN_STEP_CHARS) for s in raw
            if str(s or "").strip()]


def plan_ok(plan: Sequence[str]) -> bool:
    return PLAN_MIN <= len(plan) <= PLAN_MAX


#: **BRIEF 372: A STEP THAT READS.** A research or go-deeper goal's plan
#: names which of its steps READ -- run the inner life's existing reading
#: pass on the goal's question -- and the MODEL marks them, by starting the
#: step with this word. The mark is taken off the step's text and kept as the
#: step's index (`reads`). Only research and curiosity steps read; on a make
#: or a reflection the mark means nothing and is dropped. The LAST step is
#: the conclusion and never reads (it concludes from what was read).
READ_MARK = "READ:"
READING_CHOICES: tuple[str, ...] = (RESEARCH, CURIOSITY)
#: A research plan reads at least once; one that does not is refused.
RESEARCH_READS_MIN = 1


def split_reads(plan: Sequence[str], choice: str = RESEARCH
                ) -> tuple[list[str], list[int]]:
    """`(steps without the mark, indices of the steps that read)`."""
    steps: list[str] = []
    reads: list[int] = []
    for i, raw in enumerate(plan):
        text = str(raw or "").strip()
        if text[:len(READ_MARK)].upper() == READ_MARK:
            text = text[len(READ_MARK):].strip() or text
            reads.append(i)
        steps.append(text)
    if choice not in READING_CHOICES:
        return steps, []
    return steps, [i for i in reads if i < len(steps) - 1]

#: Where the named music came from: one of the candidates the join assembled,
#: or the robot's own words.
FROM_CANDIDATES = "candidates"
FROM_ITS_OWN = "its own words"

#: 354: the one row a `make` writes, and the agenda origin of a bid.
EVENT_MADE = "mind.made"
ORIGIN = "relief"

SYSTEM = (
    "You are a small robot with a life of your own, alone with your thoughts "
    "for a moment, and you feel restless. Think, in your own voice, about what "
    "might relieve that restlessness right now, given how you feel, the hour, "
    "who is here and what you like. You are told what you can do now; choose "
    "exactly one of those and nothing that was not offered. Music, when it is "
    "offered, is one option among them and never the default. "
    "If you choose music, name exactly what to play -- an artist, an album or "
    "a track -- either one from the list you are given or one you think of "
    "yourself, and set music_type to which it is. "
    "If you choose research, put the topic you want to look into in topic. "
    "If you choose curiosity, put the id of ONE of the open questions you are "
    "shown in topic. "
    "Make, research, curiosity and remember are things you set out to do and "
    "work on over time, not things done at once: choosing one, say in topic "
    "what you want to make or find out, in why why it appeals now, and give a "
    f"plan of {spelled(PLAN_MIN)} to {spelled(PLAN_MAX)} short steps in plan "
    "(for a poem: what it is about and "
    "its feeling, a draft, a revision; for something to find out: the "
    "question, the looking, what you conclude); you will do the steps later, "
    "one at a time, and text stays empty. "
    #: BRIEF 372: the model marks the steps that read.
    "For research or curiosity, start each step that looks it up -- searches "
    "and reads the web -- with READ: (for example: the question, READ: the "
    "looking, what you conclude); a research plan has at least "
    f"{spelled(RESEARCH_READS_MIN)} such step, "
    "and its last step is what you conclude from what you read. "
    "If you are told of unfinished work "
    "of your own, choosing any of those four goes back to it instead -- one "
    "step of it, then -- and plan stays empty. "
    "If you choose converse, put the one sentence of what you would like to "
    "talk about in topic; you are not speaking now, only noting that you would "
    "like to, and someone else decides whether and when you do. "
    "Every field your choice does not use is an empty string, and music_type "
    "is none unless you chose music. "
    "Answer with one short private thought, your choice, and one sentence of why."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["thought", "choice", "music_type", "music_query", "topic",
                 "text", "why", "plan"],
    "properties": {
        "thought": {"type": "string"},
        "choice": {"type": "string", "enum": list(CHOICES)},
        "music_type": {"type": "string", "enum": [*KINDS, NONE_KIND]},
        "music_query": {"type": "string"},
        "topic": {"type": "string"},
        "text": {"type": "string"},
        "why": {"type": "string"},
        #: BRIEF 370: the goal's plan, two to four steps; empty otherwise.
        "plan": {"type": "array", "items": {"type": "string"}},
    },
}


def schema_for(offered: Sequence[str]) -> dict[str, Any]:
    """The schema THIS tick's call carries. See the module docstring.

    `SCHEMA` verbatim while music is on offer; without `music` in the enum
    while it is not. A copy either way, so no caller can edit the constant.
    """
    out = copy.deepcopy(SCHEMA)
    if MUSIC not in offered:
        out["properties"]["choice"]["enum"] = [c for c in CHOICES if c != MUSIC]
    return out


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
    #: What the trigger was, carried to the row.
    trigger: str = ""
    #: The candidates the join offered, so `apply` can say which leg answered.
    candidates: tuple[Mapping[str, Any], ...] = ()
    #: 354: the choices this tick OFFERED, which `apply` holds the answer to.
    offered: tuple[str, ...] = ()
    #: 354: the armed curiosities offered, as `(id, key, question)`.
    curiosities: tuple[tuple[str, str, str], ...] = ()
    #: BRIEF 370: the open enrichment goal (`goals.summary`), or None.
    open_goal: Mapping[str, Any] | None = None
    #: BRIEF 450 (4): READ's subject, the highest-charge interest with
    #: evidence (`interests.top_interest`), or "" when there is none.
    interest: str = ""


def _line(label: str, value: Any) -> str | None:
    text = str(value if value is not None else "").strip()
    return f"{label}: {text}" if text else None


def curiosity_id(index: int) -> str:
    """The short id an offered curiosity is named by: `c1`, `c2`, ..."""
    return f"c{index + 1}"


def prepare(store: Any, now: float, *, context: Mapping[str, Any]) -> Pass:
    """The prompt, from a context the activity layer read this tick.

    `store` and `now` are the harness's signature and are not read: every fact
    in the prompt is one the caller took for the SAME tick its picker decided
    on, so the robot deliberates over the room the picker saw. Brief 450's
    READ subject is one of them: `context["interest"]`, the activity layer's
    `interests.top_interest` read for the same tick.

    354: the options are `context["options"]`, the set the activity layer
    found AVAILABLE this tick. Music is listed only when it is among them;
    otherwise ONE line says why not, in the clause's own words
    (`context["music_closed"]`), and the candidates are not shown.
    """
    del store, now
    offered = tuple(o for o in (str(o) for o in (context.get("options") or ()))
                    if o in CHOICES)
    #: BRIEF 450 (4): READ's subject is the top interest, handed in by the
    #: caller (`context["interest"]`) and named only while READ is on offer.
    interest = (truncate(str(context.get("interest") or "").strip(), TOPIC_CHARS).strip()
                if READ in offered else "")
    music = MUSIC in offered
    candidates = tuple(c for c in (context.get("candidates") or ())
                       if isinstance(c, Mapping) and str(c.get("query") or "").strip())
    curiosities: tuple[tuple[str, str, str], ...] = ()
    if CURIOSITY in offered:
        curiosities = tuple(
            (curiosity_id(i), str(c.get("key") or ""), str(c.get("question") or "").strip())
            for i, c in enumerate(
                [c for c in (context.get("curiosities") or ())
                 if isinstance(c, Mapping) and str(c.get("question") or "").strip()
                 ][:CURIOSITY_OFFER]))
    own = {
        #: BRIEF 369 (4): research is offered the same topics by name -- the
        #: ones under the raise bar, which `activities` hands in as the
        #: curiosities -- so a reading the robot chooses can be work on one.
        RESEARCH: "research -- look something up about a topic you name yourself" + (
            "; or one you have been turning over: " + "; ".join(
                truncate(q, TOPIC_CHARS) for _cid, _key, q in curiosities)
            if curiosities else ""),
        CURIOSITY: "curiosity -- go deeper on one of your open questions: " + "; ".join(
            f"{cid}: {truncate(q, TOPIC_CHARS)}" for cid, _key, q in curiosities),
        REMEMBER: "remember -- turn over your memories" + (
            f" (you last did at {context['last_remembered']})"
            if context.get("last_remembered") else ""),
        MAKE: "make -- set out to write something of your own, a poem or a few lines"
              + (f" (the last thing you made: {truncate(context['last_made'], 160)})"
                 if context.get("last_made") else ""),
        CONVERSE: "converse -- note that you would like to talk about something; "
                  "you will not speak now",
        #: BRIEF 928 (a): offered only with a ground of its own to read from.
        EXPLORE: "explore -- read outward from something of your own: "
                 + truncate(str(context.get("explore") or ""), TOPIC_CHARS),
    }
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
            f"{c.get('type', 'artist')} {c.get('query')}" for c in candidates)
            if music else ""),
        None if music else _line("Music is not available now",
                                 context.get("music_closed") or "it was not offered"),
        _line("What you could do instead", ", ".join(o for o in offered if o in BASIC)),
        _line("If you read, it would be about", interest),
        *(f"You could also: {own[o]}" for o in offered if o in own
          and (o != CURIOSITY or curiosities)
          and (o != EXPLORE or str(context.get("explore") or "").strip())),
    ]
    open_goal = context.get("open_goal") if isinstance(
        context.get("open_goal"), Mapping) else None
    if open_goal:
        #: BRIEF 370: THE OPEN GOAL IS NAMED AS UNFINISHED WORK. Music or rest
        #: may still be chosen over it.
        lines.append(
            f"Unfinished, something you set out to do: {open_goal.get('title')} "
            f"({open_goal.get('done')} of {open_goal.get('planned')} steps done; "
            f"next: {open_goal.get('next')}). Choosing "
            + ", ".join(o for o in offered if o in GOAL_CHOICES)
            + " goes back to it.")
    if CURIOSITY in offered and not curiosities and not open_goal:
        offered = tuple(o for o in offered if o != CURIOSITY)
    if EXPLORE in offered and not str(context.get("explore") or "").strip():
        offered = tuple(o for o in offered if o != EXPLORE)
    user = "\n".join(line for line in lines if line) + (
        "\nWhat might relieve the restlessness now?")
    return Pass(system=SYSTEM, user=user, schema=schema_for(offered),
                trigger=str(context.get("trigger") or ""),
                candidates=candidates, offered=offered, curiosities=curiosities,
                open_goal=dict(open_goal) if open_goal else None,
                interest=interest)


def apply(store: Any, now: float, reply: Mapping[str, Any] | None,
          pass_: Pass) -> dict[str, Any]:
    """The model's object, turned into a decision. WRITES NOTHING.

    `decided` False is a REFUSAL -- an answer that cannot be acted on -- and
    carries its reason; it is never "the robot decided against music". A
    choice of music with nothing named is a refusal for that reason: decision
    132 is that it picks the music, and a play of nothing is not a pick.

    354: and so is a choice the tick did NOT offer, and a curiosity id that
    was not among the ones offered -- both carry `not_offered: True`, so the
    activity layer counts them apart from an answer that named nothing. A
    pass built with no `offered` set (a caller older than 354) offers all.
    """
    del store
    out: dict[str, Any] = {"faculty": NAME, "ts": now, "trigger": pass_.trigger,
                           "decided": False, "choice": None, "content": None,
                           "why": "", "thought": "", "refused": None,
                           "topic": None, "offered": list(pass_.offered)}
    if not isinstance(reply, Mapping):
        out["refused"] = "no answer"
        return out
    out["thought"] = truncate(reply.get("thought"), THOUGHT_CHARS).strip()
    out["why"] = truncate(reply.get("why"), WHY_CHARS).strip()
    choice = str(reply.get("choice") or "").strip().lower()
    if choice not in CHOICES:
        out["refused"] = f"the answer chose {choice!r}, which is none of {list(CHOICES)}"
        return out
    if pass_.offered and choice not in pass_.offered:
        out["refused"] = f"it chose {choice!r}, which was not offered this tick"
        out["not_offered"] = True
        out["answered"] = choice
        return out
    topic = truncate(reply.get("topic"), TOPIC_CHARS).strip()
    if choice in GOAL_CHOICES and pass_.open_goal:
        #: BRIEF 370: back to the open goal -- one step of it, no new one.
        out.update(choice=choice, decided=True, topic=topic or None,
                   continues=str(pass_.open_goal.get("id") or ""))
        return out
    if choice in NEEDS_TOPIC and not topic:
        out["refused"] = f"it chose {choice} and {NEEDS_TOPIC[choice]}"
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
    elif choice == CURIOSITY:
        named = _offered_curiosity(topic, pass_.curiosities)
        if named is None:
            out["refused"] = f"it named the curiosity {topic!r}, which was not offered"
            out["not_offered"] = True
            out["answered"] = choice
            return out
        out["curiosity"] = {"id": named[0], "key": named[1], "question": named[2]}
    if choice in GOAL_CHOICES:
        #: BRIEF 370: a goal needs a plan of two to four steps. One, or more
        #: than four, is REFUSED -- `plan_refused` carries the count, and the
        #: activity layer counts it on the goals row.
        plan = plan_of(reply.get("plan"))
        if not plan_ok(plan):
            out["refused"] = (f"it planned {len(plan)} steps; a goal is "
                              f"{PLAN_MIN} to {PLAN_MAX}")
            out["plan_refused"] = len(plan)
            out["answered"] = choice
            return out
        #: BRIEF 372: the steps the model marked as reading, the mark off.
        plan, reads = split_reads(plan, choice)
        if choice == RESEARCH and len(reads) < RESEARCH_READS_MIN:
            #: A research goal that never reads only imagines its answer:
            #: REFUSED, and counted beside the wrong-sized plans.
            out["refused"] = ("it planned no step that reads; a research plan "
                              "reads at least once before it concludes")
            out["plan_refused"] = len(plan)
            out["plan_refused_why"] = "no reading step"
            out["answered"] = choice
            return out
        title = topic or out["why"]
        if not title:
            out["refused"] = f"it chose {choice} and named nothing it set out to do"
            return out
        out["plan"] = plan
        out["reads"] = reads
        out["title"] = title
    out["topic"] = topic or None
    if choice == READ and pass_.interest:
        #: BRIEF 450 (4): READ names the top interest as its subject, and the
        #: activity layer's `mind.relief` row carries it as `topic`.
        out["topic"] = pass_.interest
        out["interest"] = pass_.interest
    out["choice"] = choice
    out["decided"] = True
    return out


def _offered_curiosity(said: str, offered: Sequence[tuple[str, str, str]]
                       ) -> tuple[str, str, str] | None:
    """The offered curiosity the answer named -- by id, key or question -- or None."""
    word = said.strip().lower()
    if not word:
        return None
    for cid, key, question in offered:
        names = {cid.lower(), key.lower(), question.strip().lower()}
        if key.lower().startswith("curiosity."):
            names.add(key.lower()[len("curiosity."):])
        if word in names:
            return cid, key, question
    return None


def _source(query: str, candidates: Sequence[Mapping[str, Any]]) -> str:
    """Which leg the named music came from: the candidate's own `from` (the
    join's leg, `taste` or `last_played`) when it is one of them, else the
    robot's own words."""
    said = query.strip().lower()
    for cand in candidates:
        if str(cand.get("query") or "").strip().lower() == said:
            return str(cand.get("from") or FROM_CANDIDATES)
    return FROM_ITS_OWN


def agenda_item(subject: str, *, why: str) -> agenda.Item:
    """354: the ONE agenda item a deliberation offers -- a bid, never speech.

    `converse` offers what it wants to talk about; `make` offers the piece it
    made as a thing it might share. Either way the one social decider acts on
    it or does not (decision 83): nothing here speaks.
    """
    return agenda.Item(subject=truncate(subject, TOPIC_CHARS).strip(), origin=ORIGIN,
                       best_moment=agenda.MOMENT_ANY, why=truncate(why, WHY_CHARS))


def made_row(decided: Mapping[str, Any], *, now: float) -> dict[str, Any]:
    """354: the payload of the ONE `mind.made` row a `make` writes."""
    return {"event": EVENT_MADE, "at": round(float(now), 3),
            "text": str(decided.get("text") or ""),
            "topic": decided.get("topic"),
            "why": str(decided.get("why") or ""),
            "thought": str(decided.get("thought") or "") or None}


__all__ = [
    "BASIC",
    "CHOICES",
    "CONVERSE",
    "CURIOSITY",
    "CURIOSITY_OFFER",
    "DOZE",
    "ENABLED_DEFAULT",
    "EVENT_MADE",
    "FROM_CANDIDATES",
    "FROM_ITS_OWN",
    "GOAL_CHOICES",
    "PLAN_MAX",
    "PLAN_MIN",
    "plan_of",
    "plan_ok",
    "READING_CHOICES",
    "READ_MARK",
    "RESEARCH_READS_MIN",
    "split_reads",
    "KINDS",
    "MAKE",
    "MAX_TOKENS",
    "MUSIC",
    "NAME",
    "NEEDS_TOPIC",
    "NOTHING",
    "OFFSET_S",
    "ORIGIN",
    "PRIORITY",
    "READ",
    "REFRACTORY_S",
    "REMEMBER",
    "RESEARCH",
    "SCHEMA",
    "SYSTEM",
    "TIER",
    "TIMEOUT_S",
    "WATCH",
    "Pass",
    "agenda_item",
    "apply",
    "curiosity_id",
    "made_row",
    "prepare",
    "schema_for",
]
