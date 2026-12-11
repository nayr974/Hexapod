"""TASK 300: the taste verdict miner's classifier. TASK 314: and its target.

`mind/taste.py`'s `tick` has taken a `classify` callable since task 14 and
never had one -- "the model call is Part C's" -- so the robot has had a taste
store for 44 nights and has never liked or disliked anything (results 263).
This module is the producer, and it lives in `brain/` rather than in `mind/`
for the reason `mind/pyproject.toml` states: `dependencies = []`, so `mind`
can import neither `brain` nor `perception` and cannot reach a model client.
The loop hands the callable down; the miner stays dependency-free.

**TASK 314: ONE CALL ASKS FOR THE VERDICT AND ITS TARGET, AND IT GOES TO THE
MODEL GATEWAY RATHER THAN TO THE DECISION SERVICE.** Results 306 part 8: the
robot's verdicts are about situations, its own condition and abstractions and
almost never about an object in the room's candidate list (`resolve_target`
hit 3 of 20), so 300's CONSTRAINED target was the wrong design rather than a
broken classifier. A target "in the robot's own words" is GENERATED TEXT, and
the decision service cannot carry it by its own shape: `client.Question`
admits 2 to 6 closed options and `client.py` says "nothing is sampled and
nothing is generated". Measured on this box over the nine lines named plainly
verdict-bearing in `bench/300/store-lines-verdicts.json` before anything was
built (2026-10-30 00:4xZ, `bench/314/ask_verdict_target.py`'s two predecessors
in the scratchpad):

  * the decision service, VERDICT's five options with the candidate
    constraint taken OUT of the wording -- 6 of 9 minting, and no target at
    all, so the brief's "at least seven" is not reachable on that service at
    any wording;
  * Tier B's engine, one `complete_json` with `{verdict, target}` -- 9 of 9
    minting with a target at 393-610 ms a call, BUT 3 of arm A's twenty
    `neither` lines minted too ("the beans are winning", "like a kid with a
    wrapped present"), which is the brief's "the twenty mint NONE" failing;
  * Tier A's engine, the same call -- 9 of 9 on the nine AND 20 of 20
    `neither` on arm A's twenty, at 1.28-2.01 s a call.

So the question's five options stay declared exactly once
(`questions.VERDICT`, still 253's shape, still what the shadow row is grouped
by) and the ASK moves.

**`TIER` IS "a" AGAINST THE CONVENTION, AND THE READING IS WHY.** Every other
model call `mind/` makes is Tier B (`mind/predict.py`, `loom.py`, `replay.py`,
`reverie.py`, `preoccupation.py` all declare `TIER = "b"`), and a per-line
ambient classification would belong there on cost alone. It is here because
Tier B cannot tell a voiced verdict from an implied one on this box's own
lines and Tier A can: the twenty of arm A are the robot's ordinary speech, and
a classifier that mints on three of them writes feelings the robot never
voiced into a store that decays over three weeks. The cost is paid where it
can be seen: ~1.3-2.0 s an ambient call on the engine that carries his voice,
up to `VERDICT_BATCH` of them a tick, every call refusable by the speech hold
(`AmbientHeld` below) and every refusal a stopped scan rather than a skipped
line.

**THE FLOOR IS GONE RATHER THAN SET TO ZERO.** A generated answer carries no
distribution, so there is nothing for `consume` to compare against and no
`min_p` on this classifier. `DEFAULT_MIN_P["verdict"]` keeps its 0.0 for the
reason the map's own comment gives for the three in `NOT_USABLE` -- a caller
with something to compare against -- and nothing reads it here. The counter
that replaces `not_consumed` is `malformed`: an answer whose verdict word is
not one of the five.

**THREE STATES, AND THE THIRD DOES NOT COLLAPSE INTO THE SECOND.**

  1. `likes` / `dislikes`   -- an answer that mints. Cursor advances.
  2. `neither` / `not_sincere` -- an answer that declines. Cursor advances.
  3. `unclear`              -- the engine CANNOT TELL. Cursor advances, and
     the shadow row says `unclear`, not `neither`. A reply that parsed but
     named no option of the question lands here too, counted as `malformed`.
  4. NO ANSWER (no gateway, a timeout, a speech hold, bad JSON) --
     `VerdictUnavailable`, which `taste.tick` catches as rule 125's "stop the
     scan without advancing the cursor". It is not an option of the question
     and can never be read as one.

**A SPEECH HOLD IS NOT AN ANSWER.** The gateway refuses an ambient call while
the robot is speaking (`AmbientHeld`). BRIEF 580: the loop's ask
(`gateway_ask_async`) sleeps on the hold's release and asks again; only a hold
that outlasts the job's next fire arrives here as state 4, the cursor stays
and the next tick reads the same line. That is `mind.intent`'s own rule ("a
held call is 'not now', not 'no'") expressed through rule 125.

**NOTHING THE ROBOT SAID LEAVES THIS MODULE IN A LOG LINE.** The spoken line
goes to the engine as the question's state and nowhere else; the counters
below carry classes and lengths. (The repo has no privacy rule -- decision 107
-- so results may quote a line when a finding needs it; this is the token
rule, not a privacy one.)
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from mind.position import cap_of
from mind.taste import Verdict

from mind import taste_origin as _origin

from ..decision import questions as _q
from ..gateway import JsonRequest
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.taste_verdict")

#: How many candidate spellings are shown with the line. The miner's list is
#: up to 40 slugs (`taste.VERDICT_CANDIDATES`); the cap exists so one
#: pathological taste store cannot push the prompt's hint past the line it is
#: a hint about.
STATE_CANDIDATES_MAX = 40

#: Tier A, against `mind/`'s convention, for the measured reason in the module
#: docstring: Tier B minted on three of arm A's twenty non-verdict lines.
TIER = "a"
#: Ambient priority, the same number `mind.intent` sends.
PRIORITY = 1
#: The wall deadline for one ask, on both sides of the bridge. Measured 1.28
#: to 2.01 s a call on Tier A over the nine lines, so this is ~5x the slowest
#: sample and not a guess; a line that cannot be classified inside it stops
#: the scan rather than advancing past an unread turn.
DEADLINE_S = 10.0
#: The reply is `{"verdict": <one of five>, "target": "<a short phrase>"}`.
#: The longest target the nine produced was 70 characters; 96 tokens leaves
#: the JSON and a long noun phrase room without paying for an essay.
MAX_TOKENS = 96
#: The target is cut here, by the same reasoning `OPINION_SUMMARY_CHARS` is:
#: a taste row's key is a subject, not a sentence.
TARGET_CHARS = 60

ANSWER_KEY = "verdict"
TARGET_KEY = "target"

#: The engine's reply shape. The enum is `VERDICT.options` and NOT a second
#: list of the five words: 253's "declared once" is what keeps the shadow
#: row's `answer` column groupable by the same vocabulary the question has.
VERDICT_SCHEMA: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        ANSWER_KEY: {"type": "string", "enum": list(_q.VERDICT.options)},
        TARGET_KEY: {"type": "string"},
    },
    "required": [ANSWER_KEY, TARGET_KEY],
    "additionalProperties": False,
}

#: The target half of the question, beside the five options' own instructions
#: rather than inside them: `VERDICT.instructions` is what the five words
#: mean, and this is what the second field is for.
TARGET_ASK = (
    "When the robot does voice a liking or a disliking, also name WHAT the "
    "verdict was about, as a short noun phrase in the robot's own words. It "
    "may be a thing in the room, a situation, the robot's own condition or an "
    "idea, and it does not have to be on any list. Spellings for some "
    "subjects are given with the sentence: use one of those when the thing is "
    "one of them, and the robot's own words otherwise. Leave the target an "
    "empty string for any other answer. "
    #: TASK 339: THE ONE LINE THAT KEEPS THIS A FIX RATHER THAN A MUTE. The
    #: robot's own sentence usually says what its pronoun stands for ("I love
    #: that smell"), so the engine is asked to resolve it here, where the
    #: sentence is -- `mind.taste.accept_verdict` can only refuse a pronoun
    #: afterwards, never recover the thing it stood for. The no-target answer
    #: is named too: a model that cannot resolve the pronoun and has nothing
    #: else to send will send the pronoun unless the empty string is offered.
    "If the robot's verdict is about a pronoun -- \"that\", \"it\", \"this "
    "one\" -- name the thing it stands for from the robot's own sentence (\"I "
    "love that smell\" is about the smell). If the sentence does not say what "
    "it stands for, leave the target an empty string: never answer with the "
    "pronoun itself."
)

SYSTEM = f"{_q.VERDICT.instructions} {TARGET_ASK}"


class VerdictUnavailable(Exception):
    """The engine gave no answer. Rule 125: stop the scan, keep the cursor.

    Raised INTO `taste.tick`, which catches it, logs and breaks -- so it never
    reaches the scheduler and never raises into the mind loop. The brief's
    "writes one countable row" is `VerdictClassifier.counters()`, written by
    `MindLoop.tick_taste` once per tick whatever happened.
    """


def build_state(text: str, candidates: Sequence[str]) -> str:
    """The question's state: the spoken line, then the spelling hint. TASK 314.

    Its own function so a test can byte-compare it, the way
    `client.request_body` is. The candidate list is a HINT AND NOT A
    VOCABULARY from 314: the robot's verdicts are mostly not about anything on
    it, and a list presented as the answer's options is what made the service
    answer `neither` on seven of the nine lines it should have minted.
    """
    shown = [str(c).strip() for c in candidates[:STATE_CANDIDATES_MAX]
             if str(c).strip()]
    return (
        f"The robot said out loud: {text}\n"
        f"Spellings for things in the room and subjects the robot has had "
        f"feelings about: {', '.join(shown) if shown else '(none)'}"
    )


def verdict_of(chosen: str, target: Any) -> Verdict:
    """One answer, mapped onto the type the miner already has.

    The mapping is HERE and not at the call site for the reason
    `RESPONSE_TO_VERDICT` is in `questions.py`: it is part of the question's
    meaning. `answer` carries the engine's own word onto the shadow row, which
    is what keeps `unclear` from reading as `neither` to anybody counting.

    TASK 314: the target is the engine's own phrase, trimmed and cut, and it
    is kept ONLY for the two answers that mint -- a target under polarity 0
    would read as a verdict dropped for its polarity rather than one that was
    never made. `accept_verdict` is what decides whether the phrase is usable.
    """
    polarity = int(_q.VERDICT_POLARITY.get(chosen, 0))
    phrase = str(target or "").strip()[:TARGET_CHARS].strip()
    return Verdict(
        target=phrase or None if chosen in _q.VERDICT_MINTING else None,
        polarity=polarity,
        #: `not_sincere` is the only option that says so. `unclear` is NOT
        #: insincere -- it is unknown -- and it declines on polarity 0
        #: instead, so the two reasons stay apart in `accept_verdict` too.
        sincere=chosen != _q.VERDICT_NOT_SINCERE,
        kind="topic",
        answer=chosen,
    )


def gateway_ask(gateway: Any, loop: Any, *, tier: str = TIER,
                deadline_s: float = DEADLINE_S) -> Callable[[str], Any]:
    """The SYNC ask the classifier takes, bridged onto the loop's gateway.

    TASK 314, and the shape is `reflective._preoccupation_recheck`'s: the
    miner runs in `asyncio.to_thread`, the model call is a coroutine on the
    captured loop, and there is no loop under the worker to hand it to, so the
    bridge is explicit and the deadline is applied on BOTH sides -- as the
    request's own and as the wait on the future -- so a gateway that never
    answers cannot pin the miner's thread open.

    One function, used by `MindLoop._verdict_classifier` and by
    `bench/314/ask_verdict_target.py`, so the bench arm drives the production
    call and not a second spelling of it.
    """
    def ask(state: str) -> Any:
        async def call() -> Mapping[str, Any]:
            return await gateway.complete_json(_request(state, tier, deadline_s))

        future = asyncio.run_coroutine_threadsafe(call(), loop)
        return future.result(timeout=deadline_s)

    return ask


#: BRIEF 580: the longest a verdict ask sleeps on the speech hold when nothing
#: better is known: the cron's own period, after which the next quarter's fire
#: takes the same lines up (the cursor did not move past them). The loop passes
#: the real gap to the next fire (`MindLoop._taste_hold_bound`).
HOLD_WAIT_S = 900.0


def gateway_ask_async(gateway: Any, *, tier: str = TIER, deadline_s: float = DEADLINE_S,
                      hold_bound: Callable[[], float] | None = None
                      ) -> Callable[[str], Any]:
    """BRIEF 580: the verdict ask ON THE LOOP, waiting out a speech hold.

    The same request `gateway_ask` sends, awaited where the mind's job runs
    rather than bridged from a worker thread, so the job's meter sees the call
    (its tier's turn, `ModelGateway._job_turn`) and the job's cancel reaches
    it. A held call (`AmbientHeld`, the gateway giving his turn the model) is
    ONE SLEEPING WAIT on the hold's own release (`scheduler.hold.
    until_released`, the brain-loop twin of 561's wait), bounded by the next
    fire of the job (`hold_bound`), and then the call again; no counter caps
    it. A hold that outlasts the bound raises the hold, which the classifier
    turns into rule 125's stop with the cursor kept."""
    from ..gateway.errors import AmbientHeld
    from ..scheduler.hold import until_released

    async def ask(state: str) -> Any:
        while True:
            try:
                return await gateway.complete_json(_request(state, tier, deadline_s))
            except AmbientHeld:
                bound = float(hold_bound()) if hold_bound is not None else HOLD_WAIT_S
                if not await until_released(getattr(gateway, "ambient_hold", None), bound):
                    raise

    return ask


def _request(state: str, tier: str, deadline_s: float) -> JsonRequest:
    return JsonRequest(
        tier=tier,
        priority=PRIORITY,
        deadline_s=deadline_s,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": state},
        ],
        schema=VERDICT_SCHEMA,
        schema_name=_q.VERDICT.kind,
        max_tokens=MAX_TOKENS,
        **_sampling.request_kwargs(_sampling.JUDGING),
        tags={"consumer": "mind.taste_verdict"},
    )


class VerdictClassifier:
    """The callable `taste.tick` takes as `classify`. One call per line.

    Constructed ONLY behind `BRAIN_MIND_TASTE_VERDICTS`
    (`MindLoop._verdict_classifier`), which is what makes the knob's liveness a
    constructor the child's log names, rather than a field nobody reads.

    `ask` is a SYNC callable taking the state and returning the engine's
    parsed object -- `gateway_ask` in production, a stub in a test. Anything it
    raises, and anything that is not a mapping, is state 4.
    """

    def __init__(self, ask: Callable[[str], Any],
                 aask: Callable[[str], Any] | None = None) -> None:
        self._ask = ask
        #: BRIEF 580: the ask on the loop (`gateway_ask_async`), which
        #: `ajudge` awaits; None, and `ajudge` runs `ask` in a worker thread.
        self._aask = aask
        #: Calls attempted, answers received, and the per-option tally. Four
        #: numbers that discriminate rather than one that cannot fail: a tick
        #: with `asked=12, answered=0` and a tick with `asked=12,
        #: answered=12, neither=12` are the same "nothing minted" and
        #: completely different faults.
        self.asked = 0
        self.answered = 0
        self.unavailable = 0
        self.malformed = 0
        self.by_answer: dict[str, int] = {}

    def counters(self) -> dict[str, Any]:
        """The countable row's payload. Classes and counts, never a line."""
        return {
            "asked": self.asked,
            "answered": self.answered,
            "unavailable": self.unavailable,
            "malformed": self.malformed,
            "by_answer": dict(self.by_answer),
        }

    def __call__(self, text: str, candidates: Sequence[str]) -> Verdict:
        self.asked += 1
        state = build_state(text, candidates)
        try:
            reply = self._ask(state)
        except Exception as exc:  # noqa: BLE001 - every failure is state 4
            self.unavailable += 1
            raise VerdictUnavailable(
                f"the engine did not answer ({type(exc).__name__})") from exc
        return self._verdict(reply)

    async def ajudge(self, text: str, candidates: Sequence[str]) -> Verdict:
        """BRIEF 580: `__call__` awaited on the loop, for `MindLoop.tick_taste`.

        Same counters, same four states; a cancel (the job's cap) is not a
        state at all and leaves this as it found it."""
        self.asked += 1
        state = build_state(text, candidates)
        try:
            if self._aask is not None:
                reply = await self._aask(state)
            else:
                reply = await asyncio.to_thread(self._ask, state)
        except Exception as exc:  # noqa: BLE001 - every failure is state 4
            self.unavailable += 1
            raise VerdictUnavailable(
                f"the engine did not answer ({type(exc).__name__})") from exc
        return self._verdict(reply)

    def _verdict(self, reply: Any) -> Verdict:
        if not isinstance(reply, Mapping):
            self.unavailable += 1
            raise VerdictUnavailable("the engine's reply was not an object")
        self.answered += 1
        chosen = str(reply.get(ANSWER_KEY) or "").strip()
        if chosen not in _q.VERDICT.options:
            #: The schema is `strict`, so this is the reply a server that
            #: ignored it would send. It is an ANSWER -- the cursor advances
            #: past the line rather than stopping the scan -- and it is
            #: `unclear` rather than `neither`, because "the engine said
            #: something this question has no word for" is not the robot
            #: voicing no verdict.
            self.malformed += 1
            chosen = _q.VERDICT_UNCLEAR
        self.by_answer[chosen] = self.by_answer.get(chosen, 0) + 1
        return verdict_of(chosen, reply.get(TARGET_KEY))


# ------------------------------------------------- BRIEF 930: the origin


#: BRIEF 930: the origin judgement's cap, from its schema's bounds (927).
#: BRIEF 930b: reckoned on the reply INDENTED as the engine writes it
#: (`taste_origin.INDENT`), so a reply at every bound is never cut.
def _origin_cap(schema: Mapping[str, Any] | None = None) -> int:
    from mind.position import cap_of
    from mind.taste_origin import INDENT, SCHEMA

    return cap_of(SCHEMA if schema is None else schema, indent=INDENT)


ORIGIN_SCHEMA_NAME = "taste_origin"
#: Evidence rows make a longer prompt than one line; the reply is bounded.
ORIGIN_DEADLINE_S = 20.0


def origin_request(messages: Sequence[Mapping[str, str]], *, tier: str = TIER,
                   deadline_s: float = ORIGIN_DEADLINE_S,
                   tags: Mapping[str, str] | None = None,
                   schema: Mapping[str, Any] | None = None) -> JsonRequest:
    """BRIEF 930: the one structured Tier A call that decides a liking's
    origin. Presence 0 is the request type's own (924); `max_tokens` is
    `cap_of` the schema. BRIEF 930b: `schema` is the write path's `SCHEMA`
    unless given (the cull tool's `TOOL_SCHEMA`)."""
    from mind.taste_origin import SCHEMA

    schema = SCHEMA if schema is None else schema
    return JsonRequest(
        tier=tier, priority=PRIORITY, deadline_s=deadline_s,
        messages=list(messages), schema=schema, schema_name=ORIGIN_SCHEMA_NAME,
        max_tokens=_origin_cap(schema), **_sampling.request_kwargs(_sampling.JUDGING),
        tags=dict(tags or {"consumer": "mind.taste_origin"}))


async def judge_origin(ask: Callable[[Any], Any], evidence: Sequence[Mapping[str, Any]], *,
                       target: str, polarity: int, line: str,
                       tags: Mapping[str, str] | None = None,
                       names: bool = False,
                       deadline_s: float = ORIGIN_DEADLINE_S) -> dict[str, Any]:
    """BRIEF 930b: the origin asked, and a judgement the cite check refused
    (a row not shown, or the wrong kind) asked again ONCE with the cite rule
    restated. Refused twice, it stays UNDECIDED (`undecided` True): refused,
    so neither written nor retired. `names` (the cull tool's 930b mode) asks
    `names_a_thing` too under `TOOL_SCHEMA`. `ask` raising is the caller's.

    BRIEF 945: the write path's `SCHEMA` also asks the target's kind and
    `own_ground_found`; own or shared with it "no" (`ground_fault`, THE
    RIDER) is asked again once too, with the ground rule restated, then
    undecided. `ground_refused` counts the attempts refused that way (the
    cull's count of what the new check would have refused). `deadline_s`:
    the request's (945's tool passes its `--deadline`)."""
    from mind import taste_origin

    schema = taste_origin.TOOL_SCHEMA if names else None
    refused, ground, ground_refused = "", False, 0
    for attempt in (1, 2):
        messages = taste_origin.messages(target=target, polarity=polarity, line=line,
                                         evidence=evidence, names=names, refused=refused,
                                         ground=ground)
        reply = await ask(origin_request(messages, tags=tags, schema=schema,
                                         deadline_s=deadline_s))
        result = taste_origin.check(reply, evidence, whole=not names)
        ground_refused += 1 if result.get("ground_fault") else 0
        result["asked"] = attempt
        result["ground_refused"] = ground_refused
        if not result["cite_fault"] and not result.get("ground_fault"):
            return result
        refused, ground = result["refused"], bool(result.get("ground_fault"))
    result["undecided"] = True
    return result


class OriginJudge:
    """BRIEF 930 (a): before the miner writes a liking, its origin. `ajudge`
    gathers the evidence (a store read, off the loop), asks once, and returns
    `taste_origin.check`'s result; no answer raises `VerdictUnavailable`
    (rule 125: the scan stops, the cursor stays on the line)."""

    def __init__(self, store: Any, ask: Callable[[Any], Any], *, session_id: str) -> None:
        self.store = store
        self._ask = ask
        self.session_id = session_id
        self.by_origin: dict[str, int] = {}
        self.refused = 0

    async def ajudge(self, row: Mapping[str, Any], text: str, verdict: Verdict
                     ) -> dict[str, Any]:
        from mind import taste_origin

        evidence = await asyncio.to_thread(
            taste_origin.gather, self.store, target=str(verdict.target),
            session_id=self.session_id, ref=row.get("id"))
        try:
            #: BRIEF 930b: a refused cite is asked again once.
            result = await judge_origin(self._ask, evidence, target=str(verdict.target),
                                        polarity=verdict.polarity, line=text)
        except Exception as exc:  # noqa: BLE001 - every failure is no answer
            raise VerdictUnavailable(
                f"the origin was not judged ({type(exc).__name__})") from exc
        key = "undecided" if result.get("undecided") else \
            "refused" if result["refused"] else str(result["origin"])
        self.by_origin[key] = self.by_origin.get(key, 0) + 1
        return result

    def counters(self) -> dict[str, Any]:
        return {"by_origin": dict(self.by_origin)}


# ------------------------------------------- BRIEF 946 (1): the sign read


#: BRIEF 946 (1): THE MINER READS THE SIGN FROM THE EXCHANGE, NOT ONE LINE.
#: The line call above is the trigger (cheap, one line, most lines mint
#: nothing); a line it reads as a verdict is read again across its exchange
#: (`taste_origin.exchange_turns`, the shape the origin judge is shown): the
#: robot's lines on the target, his around them, one call answering what the
#: exchange shows. The stored sign is the shown one; mixed and none write no
#: taste. The butter exchange ("Please don't smear butter on my joints." ...
#: "so it must be good") is a disliking, not the last line's liking.
SIGN_KEY = "sign"
SIGN_SCHEMA_NAME = "taste_sign"
#: The answers are `taste_origin.SIGNS`, declared once. ROOM FOR ONE MORE
#: FIELD (brief 947's strength, in this same call): the cap is `cap_of` this
#: schema reckoned indented, so a field added here moves the cap with it.
SIGN_SCHEMA: Mapping[str, Any] = {
    "type": "object",
    "properties": {SIGN_KEY: {"type": "string", "enum": list(_origin.SIGNS)}},
    "required": [SIGN_KEY],
    "additionalProperties": False,
}
SIGN_MAX_TOKENS = cap_of(SIGN_SCHEMA, indent=_origin.INDENT)
#: The exchange is longer than one line (at most 16 turns, whole).
SIGN_DEADLINE_S = 20.0
#: BRIEF 946 REWORK (planning, after the bar's miss): the marker's question
#: in its own words, with planning's four clarifications. Not fitted to the
#: bar's items (never read).
SIGN_SYSTEM = (
    "What reaction to the TARGET do the ROBOT's lines show across the "
    "exchange? liking; disliking; mixed: clear lines both ways; none: no "
    "reaction to the target, a joke or turn of phrase, or losing the thread. "
    "Read the robot's lines in sequence; a closing joke does not undo earlier "
    "clear refusals. His lines are context only. "
    "Whose reaction: the robot's, from its own lines; his preference or his "
    "joke is not the robot's reaction. "
    "Toward what: the target as named, so preferring the target over "
    "something else is a liking of the target. "
    "none also covers a punchline, a turn of phrase, or a report with no "
    "feeling in it. "
    "A habit of its own that the robot wants less of is a disliking of the "
    "habit."
)
ROBOT_ROLES = frozenset({"assistant", "robot"})


def sign_messages(*, target: str, exchange: Sequence[Mapping[str, Any]]
                  ) -> list[dict[str, str]]:
    """The sign read's messages. Pure. `exchange` is oldest first, each
    `{role, text}` (`exchange_turns`' shape; `role` "assistant" is the
    robot), every line whole."""
    shown = "\n".join(
        f"{'Robot' if str(t.get('role') or '') in ROBOT_ROLES else 'Ryan'}: "
        f"{' '.join(str(t.get('text') or '').split())}" for t in exchange) or "(no lines)"
    return [{"role": "system", "content": SIGN_SYSTEM},
            {"role": "user", "content": f"The target: {target}\nThe exchange:\n{shown}"}]


def sign_request(messages: Sequence[Mapping[str, str]], *, tier: str = TIER,
                 deadline_s: float = SIGN_DEADLINE_S,
                 tags: Mapping[str, str] | None = None) -> JsonRequest:
    """BRIEF 946 (1): the one structured call that reads the sign."""
    return JsonRequest(
        tier=tier, priority=PRIORITY, deadline_s=deadline_s, messages=list(messages),
        schema=SIGN_SCHEMA, schema_name=SIGN_SCHEMA_NAME, max_tokens=SIGN_MAX_TOKENS,
        **_sampling.request_kwargs(_sampling.JUDGING),
        tags=dict(tags or {"consumer": "mind.taste_sign"}))


async def read_sign(ask: Callable[[Any], Any], *, target: str,
                    exchange: Sequence[Mapping[str, Any]],
                    deadline_s: float = SIGN_DEADLINE_S,
                    tags: Mapping[str, str] | None = None) -> str:
    """THE MINER'S SIGN READ, one call: liking / disliking / mixed / none.
    The write path (`SignReader`) and the bar's replay (the cull tool's
    `--sign-replay`) both come here. A reply with no answer of the four is
    `none` (it shows nothing that can be written); `ask` raising is the
    caller's."""
    reply = await ask(sign_request(sign_messages(target=target, exchange=exchange),
                                   deadline_s=deadline_s, tags=tags))
    got = str((reply or {}).get(SIGN_KEY) or "").strip().lower() \
        if isinstance(reply, Mapping) else ""
    return got if got in _origin.SIGNS else "none"


def signed_verdict(verdict: Verdict, sign: str) -> Verdict:
    """The verdict as the exchange shows it: liking +1, disliking -1; mixed
    and none polarity 0 (`accept_verdict` refuses it: no taste), the target
    kept so the shadow row says what was not written, the answer
    `shown_<sign>` so it never reads as the line's `neither`."""
    from dataclasses import replace

    if sign == "liking":
        return replace(verdict, polarity=1, answer=_q.VERDICT_LIKES)
    if sign == "disliking":
        return replace(verdict, polarity=-1, answer=_q.VERDICT_DISLIKES)
    return replace(verdict, polarity=0, answer=f"shown_{sign}")


class SignReader:
    """BRIEF 946 (1): before a minted verdict is judged for its origin, its
    sign is read across the exchange (`exchange_turns`, a store read off the
    loop). No answer raises `VerdictUnavailable` (rule 125)."""

    def __init__(self, store: Any, ask: Callable[[Any], Any], *, session_id: str) -> None:
        self.store = store
        self._ask = ask
        self.session_id = session_id
        self.by_sign: dict[str, int] = {}
        self.turned = 0

    async def ajudge(self, row: Mapping[str, Any], text: str, verdict: Verdict) -> Verdict:
        exchange = await asyncio.to_thread(
            _origin.exchange_turns, self.store, session_id=self.session_id,
            ref=row.get("id"), target=str(verdict.target))
        if not exchange:
            exchange = [{"id": row.get("id"), "role": "assistant", "text": text}]
        try:
            sign = await read_sign(self._ask, target=str(verdict.target), exchange=exchange)
        except Exception as exc:  # noqa: BLE001 - every failure is no answer
            raise VerdictUnavailable(
                f"the sign was not read ({type(exc).__name__})") from exc
        self.by_sign[sign] = self.by_sign.get(sign, 0) + 1
        got = signed_verdict(verdict, sign)
        self.turned += 1 if got.polarity not in (0, verdict.polarity) else 0
        return got

    def counters(self) -> dict[str, Any]:
        return {"by_sign": dict(self.by_sign), "sign_turned": self.turned}


def gateway_ask_request(gateway: Any, *, hold_bound: Callable[[], float] | None = None
                        ) -> Callable[[Any], Any]:
    """BRIEF 930: `gateway_ask_async`'s hold wait, for a built request."""
    from ..gateway.errors import AmbientHeld
    from ..scheduler.hold import until_released

    async def ask(request: Any) -> Any:
        while True:
            try:
                return await gateway.complete_json(request)
            except AmbientHeld:
                bound = float(hold_bound()) if hold_bound is not None else HOLD_WAIT_S
                if not await until_released(getattr(gateway, "ambient_hold", None), bound):
                    raise

    return ask


def objects_in_room(room: Mapping[str, Any] | None) -> list[str]:
    """Rule 123's `objects`: the labels in `state.room_now.objects`.

    `room_now` is read by the loop through `turn/gates.read_room` (CLAUDE.md:
    "read the room through `turn/gates.read_room`"), and this takes the
    payload rather than the store so it has no second read of its own. An
    absent row, an absent key and a malformed entry are all the empty list:
    the miner then runs on the taste store's own labels, which is a smaller
    candidate set and never a wrong one.

    TASK 314: this list is also `tick`'s discriminator between `note` and
    `note_concept`, so an empty room sends every minted target to the concept
    store -- which is the right way round: a target cannot be a thing in a
    room nobody can see.
    """
    if not isinstance(room, Mapping):
        return []
    out: list[str] = []
    for entry in room.get("objects") or ():
        if isinstance(entry, Mapping):
            label = entry.get("label") or entry.get("key")
        else:
            label = entry
        text = str(label or "").strip()
        if text:
            out.append(text)
    return out


__all__ = [
    "DEADLINE_S",
    "OriginJudge",
    "gateway_ask_request",
    "judge_origin",
    "origin_request",
    "MAX_TOKENS",
    "PRIORITY",
    "SIGN_KEY",
    "SIGN_MAX_TOKENS",
    "SIGN_SCHEMA",
    "SIGN_SCHEMA_NAME",
    "SignReader",
    "read_sign",
    "sign_messages",
    "sign_request",
    "signed_verdict",
    "STATE_CANDIDATES_MAX",
    "SYSTEM",
    "TARGET_CHARS",
    "TIER",
    "VERDICT_SCHEMA",
    "VerdictClassifier",
    "VerdictUnavailable",
    "build_state",
    "gateway_ask",
    "gateway_ask_async",
    "objects_in_room",
    "verdict_of",
]
