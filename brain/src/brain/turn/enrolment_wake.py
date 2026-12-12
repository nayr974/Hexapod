"""Route 2: after a dwell wake, the name is EXTRACTED, not hoped for.

Task 32, 2026-09-12, the second route out of the defect `8d817be` patched by
wording. That commit says its own limit plainly: "the directive now nearly
scripts the model ... D could not be pushed above ~12% with anything less
directive", and fixture D still scored 14/21. The lever route 1 had was the
prompt, and the prompt had run out.

--------------------------------------------------------------------------
WHAT WAS MEASURED FIRST, AND WHAT IT RULED OUT
--------------------------------------------------------------------------

**Forcing the call is not available on this engine.** Tier A
(`qwen3.8-flash-next`, vLLM `0.1.dev20073+g8e685d198`) *validates* a named
function `tool_choice` and does not *enforce* it: a request carrying
`tool_choice {"type": "function", "function": {"name": "enrol_face"}}` came
back `finish_reason "stop"`, `tool_calls None`, content `"\\n\\nParis"`, while
naming a tool absent from `tools` is a 400 -- so the field is parsed and then
ignored. `tool_choice: "required"` returns `finish_reason: "tool_calls"` with
`tool_calls: null` and prose, which the engine already survives
(`engine.py:1960-1979`). Neither is a route.

**Constrained decoding does work.** `response_format: {"type": "json_schema"}`
is honoured, including a `["string", "null"]` union. The schema below, with
thinking OFF, measured **56/56** over seven utterances x 8 repeats at
temperature 0.7 against the live Tier A on 2026-09-12
(`bench/32/route2/01-accuracy.txt`), including the three
that must NOT yield a name ("My brother Ryan is coming over tomorrow ...",
"Are you there?", "Nothing much. Just tired.") and the one that must come back
refused.

**Thinking off is a per-call flag and it really is off.** `_body` sends
`chat_template_kwargs: {"enable_thinking": bool(req.thinking)}` and
`_Header.thinking` already defaults to False. The same extraction, same
schema, same utterance:

    enable_thinking false -> reasoning null, reasoning_tokens 0,
                             completion_tokens 13, finish_reason "stop", 717 ms
    enable_thinking true  -> reasoning_tokens 181,
                             completion_tokens 193, 8.2 s

(`bench/32/route2/00-thinking-off.txt`, both requests printed in full.)

So this runs on **Tier A**, not Tier B: the reason the design offered Tier B
was a brain with no per-call thinking switch, and the brain has one.

--------------------------------------------------------------------------
THE TOKEN CEILING, WHICH IS THE THIRD ONE THIS TASK HAS FOUND
--------------------------------------------------------------------------

`8d817be` found the first (the replay harness's 400, raised to the brain's
512, which was truncating replies mid-narration). The planning session found
the second (**575** completion tokens for a one-field extraction with thinking
ON, and 150 `max_tokens` returning truncated JSON on 30/40 attempts).

The third is this one, and it is small because thinking is off:

| `max_tokens` | unusable (unparseable or truncated) | tokens used |
|---|---|---|
| 512 | 0/21 | max 19 |
| 64 | 0/21 | max 19 |
| 24 | 0/21 | max 19 |
| 16 | 10/21 | -- |
| 12 | 15/21 | -- |

(`bench/32/route2/02-token-ceiling.txt`, seven utterances x 3 repeats.)

`MAX_TOKENS` is **64**, not the 575 figure and not the brain's 512: three and
a half times the largest output observed, an eighth of the reply cap, and a
ceiling costs nothing when it is not reached.

--------------------------------------------------------------------------
WHAT THE EXTRACTION IS NOT SHOWN, AND WHY THAT IS THE POINT
--------------------------------------------------------------------------

It sees the system line below and **one user utterance**. It does not see the
conversation. `8d817be`'s hardest finding was that the defect does not
reproduce from the two transcript turns alone -- it reproduces only with the
full history, in which the model itself said *"I can't re-register a face
myself -- there's no tool for it on me tonight"* (`turns` row 4604 of session
`reachy`, now permanent). A claim like that, replayed as history, is a large
part of what suppresses the call. An extraction that carries no history cannot
be suppressed by it, and that is most of why this route exists.

--------------------------------------------------------------------------
WHAT IT CANNOT DO
--------------------------------------------------------------------------

It cannot enrol anybody by itself. Its whole output is a name, a refusal, or
nothing; the enrolment is `enrol_face`, executed by the engine through the
ordinary registry, under the tool's own guards -- a `faces.json` no older than
1.5 s, and **exactly one** attentive unregistered person in frame. It writes
`state.enrolment.provisional` and never `entities.label`, so the worst thing a
wrong extraction can do is put "probably Rich" in a brain state row that
expires, which is the failure mode `brain/tools/enrolment.py` was built around
and not a new one. Confirming a name is still the model's act, still needs a
second turn, and is still untouched by any of this.
"""

from __future__ import annotations

import dataclasses
import logging
import re
import time
from collections.abc import Mapping
from typing import Any

from ..gateway.types import JsonRequest
from ..tools import reserved_names
from ..tools.enrolment import MAX_NAME, NAME_RE, read_provisional
from . import fixups
from . import sampling as _sampling

log = logging.getLogger(__name__)

#: `ledger.source` for the rows this route writes -- the brain's own accounting
#: of its own turn, the same value `brain/tools/enrolment.py` settled on.
LEDGER_SOURCE = "gateway"

#: `tool_calls.writer` for the `enrol_face` call the BRAIN makes. The engine's
#: own writer (`brain.turn`) stays the mark of a call the model asked for, so
#: one column separates the two for anybody reading the table later.
TOOL_WRITER = "brain.turn.enrolment_wake"

#: `response_format.json_schema.name`.
SCHEMA_NAME = "spoken_name"

#: The extraction's whole output. Two fields, both required, nothing else.
#: `["string", "null"]` is accepted by this engine's guided decoding (measured;
#: see the header) and is what makes "no name here" a value rather than a
#: parse failure.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": ["string", "null"]},
        "refused": {"type": "boolean"},
    },
    "required": ["name", "refused"],
    "additionalProperties": False,
}

#: Verbatim as measured at 56/56. It is deliberately about the SPEAKER's own
#: name: the utterance that must not enrol anybody -- "My brother Ryan is
#: coming over tomorrow, and his friend Justin is bringing the amplifier" --
#: is full of names, and the only thing that separates it from "I am Ryan" is
#: whose name is being given.
SYSTEM = (
    "Extract the speaker's own name from one line of speech. "
    "`name` is the name they give for THEMSELVES, as they said it, or null. "
    "Null when the line names somebody else, names nobody, or is not an "
    "answer to 'what is your name'. `refused` is true only when they decline "
    "to give it. "
    f"The robot's own name is {fixups.CANONICAL_NAME} (until 2026-12-12 it was "
    f"{fixups.FORMER_NAME}), and the speech-to-text mishears {fixups.FORMER_NAME} as "
    f"Richie, Reggie, Vg or Vee gee: {fixups.CANONICAL_NAME}, {fixups.FORMER_NAME}, Richie, "
    "Reggie, Vg and Vee gee are NEVER the speaker's name -- they are the speaker "
    "addressing the robot. \"Hey Vg, I'm Ryan\" gives the name Ryan. Nothing else."
)

#: The robot's own name and the mishearings of it this STT produces, casefolded.
#: `Reachy` is the wake word; `Richie` is 2026-09-11's mishearing (the one that
#: nearly became a permanent label); `Vg` / `Vee gee` / `Reggie` are tonight's,
#: 2026-09-12, off Ryan's own "Hey Vg, I'm Ryan".
#:
#: **THIS SET IS NO LONGER THE GATE IN `extract`, AND THAT IS TASK 35.** It was:
#: a name in here was dropped before any call was made, which made "the robot
#: enrolled a face under its own name" unreachable -- and made *a real Rich
#: arriving through this route* unreachable too, silently, with no refusal and
#: no reason string to insist against. `b01908b` recorded that gap in its own
#: commit message rather than swallowing it. The gate is now
#: `reserved_names.ROBOT_NAMES` inside `enrol_face` itself, which refuses the
#: first statement WITH A SPOKEN REASON and takes the second from the same
#: person -- see `extract` below and `REFUSED_SYSTEM_LINE`.
#:
def _squeeze(name: str) -> str:
    """Spaces, hyphens and apostrophes out, casefolded.

    The STT writes the same sound as "Vee gee", "Vee-gee" and "veegee" on
    different turns, so the comparison happens on this form. Hoisted out of
    `is_robot_name` in task 45 so the set below and the predicate are squeezed
    by one expression and not two.
    """
    return re.sub(r"[\s'\-]+", "", name).casefold()


#: Kept, and still pinned by a test, because it is the vocabulary `SYSTEM`
#: above teaches the extraction and the set `reserved_names.ROBOT_NAMES` is
#: asserted to be a superset of: the prompt still asks the model not to return
#: these, and the tool still refuses them if it does. The comparison is on the
#: squeezed, casefolded form, so "vee gee", "Vee Gee" and "veegee" are one
#: entry and not three.
#:
#: TASK 45: the name-shaped entries are no longer spelled here. They are
#: derived from `brain.turn.fixups` -- the one home of the STT fixup list --
#: intersected with `tools.reserved_names.ROBOT_NAMES`, which is the set this
#: one is pinned as a SUBSET of (`tests/rules/test_tools_enrolment.py:1029`).
#: The intersection is the point: it makes the subset relation structural
#: rather than a thing two hand-typed lists happen to satisfy, so widening the
#: fixup list can never silently start refusing enrolments nobody decided to
#: refuse. `Vg`/`Vee gee` are this box's own and not the STT table's, so they
#: are named here; they are in `reserved_names` too, so they survive the
#: intersection. Same five strings as before this change.
#:
#: `fixups.PERSON_SPELLINGS` is deliberately NOT among the inputs: `Sidney` is
#: a guest's name, not the robot's, and refusing it at enrolment is the exact
#: harm this module exists to avoid.
_RESERVED = frozenset(reserved_names.squeeze(entry.word)
                      for entry in reserved_names.ROBOT_NAMES)
ROBOT_NAMES = frozenset(
    {_squeeze(name)
     for name in (fixups.CANONICAL_NAME, fixups.FORMER_NAME, *fixups.MISHEARD_AS_REACHY,
                  "Vg", "Vee gee")}
    & _RESERVED
)


def is_robot_name(name: str | None) -> bool:
    """True when this "name" is one of the robot's own, squeezed and casefolded.

    Spaces, hyphens and apostrophes are squeezed out before the comparison:
    the STT writes the same sound as "Vee gee", "Vee-gee" and "veegee" on
    different turns.

    **It is a predicate about the word and no longer a decision about the
    turn.** `extract` used to drop on it; it now defers to
    `reserved_names.final_refusal_for`, which lets an insistable name through
    to the tool so that the person gets told why and can say it again. This
    stays because `ROBOT_NAMES` stays: it is what the pinning test asks with.
    """
    if not isinstance(name, str):
        return False
    return _squeeze(name) in ROBOT_NAMES

#: See the header's table. 64, and the observed maximum is 19.
MAX_TOKENS = 64

#: BRIEF 721: the sampling table's VALIDATED row (`turn/sampling.py`, `TABLE`),
#: temperature 0.7: the number the 56/56 was measured at
#: (`bench/32/route2/01-accuracy.txt`). A value that was measured is not moved
#: without a measurement.

#: A hard stop, and seven times the p50. Measured twice: standalone, p50 727 ms
#: over 56 calls (`bench/32/route2/01-accuracy.txt`); and INSIDE the real turn,
#: over the 63 extractions the 21-repeat gate made -- min 642, p50 719, p90 960,
#: max 976 ms (`bench/32/gate/route2-n21/`). Both with Tier A simultaneously
#: serving the live brain.
#:
#: **The design asked for well under 300 ms and this is not that.** 13 output
#: tokens of guided JSON is the floor, and this engine decodes them in about
#: 0.7 s. What that buys is 0.7 s of extra silence before the first token of a
#: reply, and only on a turn that follows a wake. Past the deadline the turn
#: goes ahead without an extraction and the wake stays pending -- late is the
#: one thing this must never be, because a person is waiting for the reply.
DEADLINE_S = 5.0

#: The ONE line the main turn's context gains, and the whole of route 2's
#: effect on the model. It is not a directive to call anything: the call has
#: already happened. It tells the model the truth about its own turn and asks
#: for the one thing the tool needs next, which is the name said back so the
#: person can correct it.
SYSTEM_LINE = (
    "You have just registered this face as `{name}`, provisionally; "
    "`enrol_face` has already been called for you on this turn, so do not call "
    "it again now -- confirm the name back to them in your reply."
)


#: The line the main turn gains when `enrol_face` REFUSED the extracted name
#: once because it sounds like the robot's own (`reserved_names.ROBOT_NAMES`,
#: `REASON_INSISTABLE`). Task 35.
#:
#: **Why this line exists at all.** Until now route 2 dropped those names in
#: `extract`, before any call: a real Rich was refused SILENTLY, with nothing
#: said and nothing to insist against, while the tool path told him why and
#: took his second sentence. Route 2 is the primary path, so the guarantee held
#: exactly where it was least needed. The refusal is now made by the tool -- one
#: implementation, one memory (`state.enrolment.refused`) -- and this is how it
#: becomes audible: the main turn is told what happened and asked to say it.
#:
#: **It invites EXACTLY ONE restatement, and the placeholder reason must never
#: be able to say this.** `anon` and its kind are dropped in `extract` and get
#: no line at all, because no restatement of them is ever taken and a line
#: asking for one would be a lie. That is the whole of why the two reasons are
#: two strings and the two paths are two branches.
#:
#: Like `SYSTEM_LINE` it reports a completed act -- the call was made and
#: refused -- and asks for the one thing the tool needs next, which is the
#: person saying it a second time. It tells the model NOT to call `enrol_face`
#: itself, for `SYSTEM_LINE`'s reason: on this route the brain makes the call,
#: and the restatement will be extracted and offered on the next turn exactly
#: as this one was.
REFUSED_SYSTEM_LINE = (
    "You have NOT registered this face: `{name}` sounds like one of my own "
    "names, so `enrol_face` refused it once on this turn. Say that out loud -- "
    "that \"{name}\" sounds like my own name and you cannot be sure it is "
    "theirs -- and ask them to tell you again if it really is theirs. Do not "
    "call `enrol_face` yourself: if they say \"{name}\" a second time it will "
    "be taken for you."
)


#: Task 32 route 2, part 2: the CONFIRMATION side call's schema.
#:
#: Two booleans and not a three-valued `enum`. The header's measurement covers
#: exactly two constructs on this engine's guided decoding -- a `["string",
#: "null"]` union and a `boolean` -- and `enum` is not one of them. A schema
#: shape nobody has put through this vLLM is precisely the class of thing route
#: 2 exists because of (`tool_choice` passed every unit test and no-opped on the
#: robot), so the new call reuses the shape that has 56/56 behind it.
#:
#: The third state, "neither", is the pair being false, and it is the common
#: one: the person said something that was not an answer.
CONFIRM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "agreed": {"type": "boolean"},
        "denied": {"type": "boolean"},
    },
    "required": ["agreed", "denied"],
    "additionalProperties": False,
}

#: `response_format.json_schema.name` for the confirmation.
CONFIRM_SCHEMA_NAME = "name_confirmation"

#: The confirmation's system line. `{name}` is the provisional the robot just
#: said back, so "Yes.", "That's right", "no, Brian" and "what time is it?" are
#: all decidable from one utterance with no history.
CONFIRM_SYSTEM = (
    "The robot just asked someone: is your name {name}? Decide what their one "
    "line of speech answers. `agreed` is true only if they confirm that {name} "
    "is their name. `denied` is true only if they say it is not -- including "
    "when they correct it to a different name. Both false when the line is "
    "neither, which includes changing the subject, asking something, or saying "
    "nothing about the name. Never both true. Nothing else."
)

#: The line the main turn's context gains once the brain has CONFIRMED the name
#: itself. Like `SYSTEM_LINE` it reports a completed act and asks for nothing:
#: the tool has already written `entities.label`, and a model told to "confirm
#: it now" would call `enrol_face` a second time for no reason.
CONFIRM_SYSTEM_LINE = (
    "They have just confirmed that their name is `{name}`, and you have kept "
    "it: `enrol_face` has already been called with confirmed=true for you on "
    "this turn, so do not call it again -- you know this face as {name} from "
    "now on. Just answer them."
)


@dataclasses.dataclass(frozen=True)
class Assent:
    """What the confirmation side call decided. Never an exception.

    `agreed` and `denied` are mutually exclusive by construction here: a model
    that returns both true has answered nothing, and both are dropped to false
    so the caller takes the "neither" branch, which is the branch that changes
    nothing.
    """

    agreed: bool = False
    denied: bool = False
    ms: float = 0.0
    error: str | None = None
    raw: Any = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def neither(self) -> bool:
        return not self.agreed and not self.denied


@dataclasses.dataclass(frozen=True)
class Extraction:
    """What one side call decided. Never an exception; `error` says what broke."""

    name: str | None = None
    refused: bool = False
    ms: float = 0.0
    error: str | None = None
    raw: Any = None
    #: A name the model returned and this module threw away, for the ledger
    #: row: since task 35 that is the ALWAYS-refused words only
    #: (`reserved_names.final_refusal_for` -- `anon`, the placeholders, the
    #: `anon` prefix, single letters). It is not an `error` -- the call worked
    #: perfectly and the answer was "nobody gave a name here" -- but "the model
    #: said anon and we dropped it" and "the model said null" are different
    #: facts and the row should be able to tell them apart the next time
    #: somebody reads it.
    #:
    #: The robot's own names are NO LONGER dropped here: they go to the tool,
    #: which refuses the first statement out loud and takes the second.
    dropped: str = ""
    #: Which rule dropped it (`Refusal.rule`: `placeholder`, `anon-prefix`,
    #: `single-letter`), so the ledger row says which of the always-refused
    #: kinds this was instead of the caller guessing from the word.
    dropped_rule: str = ""

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def has_name(self) -> bool:
        return bool(self.name)


def clean_name(value: Any) -> str | None:
    """A model-supplied name as `enrol_face` would take it, or None.

    The same `NAME_RE` and `MAX_NAME` the tool applies, applied here too, so a
    "name" the tool would refuse never becomes a call at all. It is not a
    second gate -- the tool's own is still the one that counts -- it is what
    lets the ledger row say "the extraction returned something unusable"
    instead of "the tool refused the arguments".
    """
    if not isinstance(value, str):
        return None
    name = " ".join(value.strip().split())[:MAX_NAME]
    if not name or not NAME_RE.fullmatch(name):
        return None
    return name


def live_provisional(store: Any, *, pids: Any, session_id: str,
                    now: float) -> dict[str, Any] | None:
    """This session's live unconfirmed name for one of `pids`, or None.

    **THE CONVERGENCE, 2026-09-12 19:06Z, AND WHY IT IS A READ AND NOT A WRITE.**

    The wake row carried its own `stage`, and only the brain's own enrolment
    path moved it on. Live at 19:06 the MODEL made the provisional itself --
    `enrol_face({"name":"Ryan"})`, "Ryan, is that right? ... I've written your
    name down" -- and the wake stayed at `STAGE_NAME` with `name: null`. When
    Ryan said "Yes." thirty seconds later the brain ran a NAME extraction on
    the word "Yes", got `no-name` (four times, one per sentence he tried), and
    `entities.anon:450ed9.label` was still NULL while the robot said "Then it's
    on record." It was not on record.

    So the stage is no longer a second copy of "there is an unconfirmed name
    for this person". It is DERIVED from the one row that is authoritative
    about that, `state.enrolment.provisional`, on every turn that asks. Two
    writers cannot disagree about a fact neither of them writes: whoever made
    the provisional -- the model through the registry, the brain through
    `_enrol_provisionally`, a path nobody has written yet -- the next turn sees
    the same thing, because it looks in the same place. `mark_confirming` still
    runs on the brain's path and the row still says `confirm`, but that field
    is now the record of what happened and no longer the gate.

    Three things this must NOT do, all of them enforced here:

    * **another session's provisional arms nothing.** `6bcf18f`'s rule is that
      a provisional belongs to the session that heard it -- the inner voice
      overwriting `Ryan` with `Vg` is what wrote that rule -- and a session
      that did not create one has no business confirming it either.
    * **an expired one arms nothing.** `read_provisional` drops those before
      this sees them, which is also why the check is a read of that function
      and not of the raw row.
    * **an unusable name arms nothing.** `clean_name` is the same filter the
      extraction applies, so a row whose name `enrol_face` would refuse cannot
      put the wake into a stage whose only move is to call `enrol_face`.

    `pids` is tried in order -- the wake's own pid first, then whoever is in
    view now -- because those are the same person in every case that has ever
    run, and when perception has re-keyed the track between the two turns the
    person in front of the camera is still the one being asked.
    """
    live = read_provisional(store, now=now)
    if not live:
        return None
    seen: set[str] = set()
    for raw in pids:
        pid = str(raw or "")
        if not pid or pid in seen:
            continue
        seen.add(pid)
        entry = live.get(pid)
        if not isinstance(entry, Mapping):
            continue
        if str(entry.get("session_id") or "") != str(session_id):
            # Somebody else's unanswered question. Not ours to confirm.
            log.info("enrolment wake: %s is held by %s, not %s -- no confirm stage",
                     pid, entry.get("session_id"), session_id)
            continue
        name = clean_name(entry.get("name"))
        if not name:
            continue
        out = dict(entry)
        out["name"] = name
        out["pid"] = pid
        return out
    return None


async def extract(
    gateway: Any,
    text: str,
    *,
    tier: str = "a",
    priority: int = 0,
    deadline_s: float = DEADLINE_S,
    run_id: str = "",
    session_id: str = "",
) -> Extraction:
    """One schema-constrained side call on `text`. **Never raises.**

    Thinking is off (`thinking=False`, which is also `_Header`'s default and is
    spelled out here because it is a measurement, not an accident). No tools
    are offered -- the request carries no `tools` field at all, so the
    extraction cannot call anything, including the tool the turn is about.
    """
    body = (text or "").strip()
    if not body:
        return Extraction(error="nothing was said")
    request = JsonRequest(
        tier=tier,
        priority=priority,
        deadline_s=deadline_s,
        thinking=False,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": body}],
        schema=SCHEMA,
        schema_name=SCHEMA_NAME,
        max_tokens=MAX_TOKENS,
        **_sampling.request_kwargs(_sampling.VALIDATED),
        tags={"consumer": "enrolment_wake", "run_id": run_id, "session": session_id},
    )
    started = time.perf_counter()
    try:
        payload = await gateway.complete_json(request)
    except Exception as exc:  # noqa: BLE001 -- a side call must never cost the turn
        ms = (time.perf_counter() - started) * 1000.0
        log.warning("enrolment wake: the extraction failed", exc_info=True)
        return Extraction(ms=ms, error=f"{type(exc).__name__}: {exc}")
    ms = (time.perf_counter() - started) * 1000.0
    if not isinstance(payload, dict):
        return Extraction(ms=ms, error=f"the extraction returned {type(payload).__name__}",
                          raw=payload)
    refused = bool(payload.get("refused"))
    name = clean_name(payload.get("name"))
    final = reserved_names.final_refusal_for(name) if name else None
    if final is not None:
        # THE ALWAYS-REFUSED WORDS, AND ONLY THOSE. `anon` is perception's own
        # word for a face it has not identified, and no number of restatements
        # makes it somebody's name -- so it is dropped here, before a call, and
        # the main turn is told NOTHING. A system line inviting a restatement
        # would be a lie, because the restatement would be refused too.
        #
        # `enrol_face._name` refuses these as well, so this is not the wall --
        # it is the cheaper door, and the reason the turn gets no line.
        #
        # **THE ROBOT'S OWN NAMES DELIBERATELY DO NOT COME DOWN THIS BRANCH.**
        # `final_refusal_for` returns None for them (they are `insistable`), so
        # they travel on to `enrol_face`, which refuses the first statement with
        # a reason the robot SAYS and accepts the second from the same person.
        # That is task 35: the gap `b01908b` recorded in its own commit message.
        log.info("enrolment wake: dropped %r -- %s (%s)", name, final.because,
                 final.rule)
        return Extraction(name=None, refused=refused, ms=ms, raw=payload,
                          dropped=str(name), dropped_rule=final.rule)
    if payload.get("name") and name is None:
        # Guided decoding guarantees the SHAPE, never the content: a "name"
        # that `enrol_face` would refuse is reported as no name, with the row
        # saying which it was.
        return Extraction(refused=refused, ms=ms, raw=payload,
                          error=f"unusable name {payload.get('name')!r}")
    return Extraction(name=name, refused=refused, ms=ms, raw=payload)


async def extract_assent(
    gateway: Any,
    text: str,
    name: str,
    *,
    tier: str = "a",
    priority: int = 0,
    deadline_s: float = DEADLINE_S,
    run_id: str = "",
    session_id: str = "",
) -> Assent:
    """Did they just agree that their name is `name`? **Never raises.**

    The same call as `extract` in every respect that was measured -- thinking
    off, no `tools` field, no history, `MAX_TOKENS`, the VALIDATED sampling, the same
    deadline -- with a different schema and a different system line.

    **Why the brain asks this at all.** Tonight, 2026-09-12: the robot said
    "Ryan. Is that right?", Ryan said "Yes.", the model replied "Right then.
    Ryan." and **called nothing**, so a name the person had agreed to sat in a
    state row and expired. Route 2's first half already says the model cannot
    be relied on to make the call; there is no reason the second half is
    different, and an assented name that is dropped is worse than an unasked
    question -- the person has answered and watched it not take.
    """
    body = (text or "").strip()
    if not body:
        return Assent(error="nothing was said")
    if not name:
        return Assent(error="no provisional name to confirm")
    request = JsonRequest(
        tier=tier,
        priority=priority,
        deadline_s=deadline_s,
        thinking=False,
        messages=[{"role": "system", "content": CONFIRM_SYSTEM.format(name=name)},
                  {"role": "user", "content": body}],
        schema=CONFIRM_SCHEMA,
        schema_name=CONFIRM_SCHEMA_NAME,
        max_tokens=MAX_TOKENS,
        **_sampling.request_kwargs(_sampling.VALIDATED),
        tags={"consumer": "enrolment_wake.confirm", "run_id": run_id,
              "session": session_id},
    )
    started = time.perf_counter()
    try:
        payload = await gateway.complete_json(request)
    except Exception as exc:  # noqa: BLE001 -- a side call must never cost the turn
        ms = (time.perf_counter() - started) * 1000.0
        log.warning("enrolment wake: the confirmation failed", exc_info=True)
        return Assent(ms=ms, error=f"{type(exc).__name__}: {exc}")
    ms = (time.perf_counter() - started) * 1000.0
    if not isinstance(payload, dict):
        return Assent(ms=ms, raw=payload,
                      error=f"the confirmation returned {type(payload).__name__}")
    agreed = bool(payload.get("agreed"))
    denied = bool(payload.get("denied"))
    if agreed and denied:
        # Not an answer. The safe reading of "yes and no" is "neither", which
        # leaves the provisional exactly where it is.
        return Assent(ms=ms, raw=payload)
    return Assent(agreed=agreed, denied=denied, ms=ms, raw=payload)


__all__ = [
    "CONFIRM_SCHEMA",
    "CONFIRM_SCHEMA_NAME",
    "CONFIRM_SYSTEM",
    "CONFIRM_SYSTEM_LINE",
    "DEADLINE_S",
    "LEDGER_SOURCE",
    "MAX_TOKENS",
    "REFUSED_SYSTEM_LINE",
    "SCHEMA",
    "SCHEMA_NAME",
    "SYSTEM",
    "SYSTEM_LINE",
    "ROBOT_NAMES",
    "TOOL_WRITER",
    "Assent",
    "Extraction",
    "clean_name",
    "extract",
    "extract_assent",
    "is_robot_name",
    "live_provisional",
]
