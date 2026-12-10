"""The loop residents of `mind-inner-voice.md` section 1.2 that this part owns:
utterance mining, intent extraction, the need lane, and the idle proposal push.

Section 1.2 lists ten things the RRRobot daemon ran every spin regardless of
presence, and D2 says "each 1.2 row needs a home". Four are here. The other six
are placed and recorded rather than built:

* *drain proposer self-effects* -> `loop.apply_self_effects`. The spool is
  gone: 4.3's port note makes the proposer's writes tool calls, so there is
  nothing to drain, and the grammar lines it still emits are applied
  in-process at parse time.
* *rest transition beats* -> task 15. `route_effects.rest_beat` is the effect
  and exists; its producer is the rest gate's flip, and `moments` is task 15's
  faculty.
* *curiosity decay commit* -> task 15 (`curiosity.py decay`, every 300 s).
* *the five reflective schedulers* -> task 15 (1.3, "one job each").
* *the writeback drain* -> task 15: it "is a query over the store's runs once
  `source_proposal_run` is a column".
* *person-state read* -> perception, which "owns the frame read" (6.3).

**Utterance mining** (`RU:32-34`, `94-150`) is a forward-only cursor over the
store's `turns`, which is exactly what it was over reachyd's `sessions.db`.
The two rules that matter are carried whole: the first sight of the cursor
starts at `MAX(id)` so history is never replayed, and system-shaped lines are
dropped before anything sees them.

**Presence fails open to "present" until Phase 4.** `IV:103-122` returns false
on any failure -- "Blind → False (unknown biases to quiet)" -- because on that
box a missing `room_now.json` meant a dead camera. Here it means perception has
not been built (`REWRITE-PLAN.md` 6.3), and a loop that can never appraise is a
loop that cannot be measured, so a MISSING row reads as present and a row that
exists is judged by the rule. Task 14's brief asks for exactly this
("presence from the store's room row, failing open to 'present' until Phase
4") and it is the one inversion in this module.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    append_ledger,
    as_float,
    as_int,
    cas_update,
    circadian_mult_at,
    epoch,
    iso,
    local_date,
    read_state,
    spelled,
    truncate,
    write_state,
)

from mind import drives as drive_engine
from mind import route as route_engine

from ..gateway import AmbientAborted, AmbientHeld, JsonRequest
from ..room_sight import ROOM_FRESH_S, room_sight
from ..row_keys import HIS_TURN_SOURCES, ROOM_CAMERA_OK, ROOM_UNKNOWNS
from ..scheduler.hold import ask_deferrable
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.residents")

WRITER = "brain.mind_loop"

#: `RU:96-97`: "a 3h-old 'thirsty' must not suddenly surface".
RETAIN_S = 3600.0
RETAIN_ROWS = 200
#: `RU:145-150`: the HEARD window and its item cap.
HEARD_WINDOW_S = 1200.0
HEARD_MAX = 4
#: `RU:32-34`: the tail read per spin.
MINE_LIMIT = 50

#: `RU:42-62`: system-shaped lines and whole-line ASR annotations, dropped.
_SYSTEM_PREFIXES = ("[", "##", "HEARTBEAT", "STAY_SILENT")
_ANNOTATION = re.compile(r"^\s*[\[(][^\])]*[\])]\s*$")

#: `IV:151-163`: at most three `extract_intent` calls per spin (anti-wedge),
#: 80 tokens each, and backchannels are skipped.
INTENT_PER_SPIN = 3
INTENT_MAX_TOKENS = 80
INTENT_TIMEOUT_S = 10.0
INTENT_MIN_CHARS = 12
_BACKCHANNEL = re.compile(
    r"^\s*(?:ok(?:ay)?|yeah|yep|yes|no|nope|sure|thanks|thank you|hi|hey|hello|"
    r"mm+|uh+|huh|right|cool|nice|got it|good|morning|night)\W*$",
    re.IGNORECASE,
)

#: `IV:78-82`: the idle push.
#: BRIEF 486: KEPT. `IDLE_DELIVER_AFTER_S` and `REFLECTIVE_OPEN_SILENCE_S`
#: define the lull (what an opening is), and refuse nothing; the push
#: cooldown and the storm guard (class c) protect the ENGINE from deliver
#: turns spent on one stuck ask ("24 wasted deliver turns/hr").
IDLE_DELIVER_AFTER_S = 25.0
IDLE_DELIVER_COOLDOWN_S = 30.0
REFLECTIVE_OPEN_SILENCE_S = 120.0
#: `IV:1359-1369`, observed live 2026-07-02: one push per spool signature per
#: 300 s -- "24 wasted deliver turns/hr on ONE stuck ask".
IDLE_STORM_GUARD_S = 300.0

UTTERANCE_STATE = "mind.utterances"
NEED_STATE = "mind.need_lane"
DRIVES_STATE = "mind.drives"
PUSH_STATE = "mind.deliver_push"

#: `IV:103-122`: the presence gate's freshness window.
#: TASK 230: `ROOM_FRESH_S` now comes from `brain/room_sight.py` (imported
#: above) so the window and the ordering that reads it have one owner. Three
#: copies of 360.0 existed before 230; `mind_loop/brief.py` still has its own
#: and is recorded in results 230 rather than changed here.


# ------------------------------------------------------------- presence


@dataclass(frozen=True)
class Presence:
    present: bool
    why: str
    people: int = 0
    unknowns: int = 0


def present_now(store: Any, now: float, *, fresh_s: float = ROOM_FRESH_S) -> Presence:
    """`IV:103-122`, with the missing-row branch inverted (module docstring).

    BRIEF 745 (4): `fresh_s` is the caller's bound; the agenda's reader
    (`SayTask.known_present`) passes room-sense's `ROOM_UNKNOWN_AFTER_S`, so a
    row past it is no presence. The sampler and the activities keep 360 s."""
    row = None
    try:
        got = store.get("state", "room_now")
        payload = (got or {}).get("json")
        row = payload if isinstance(payload, dict) else None
    except Exception:  # noqa: BLE001 - a read that fails is not an empty room
        log.warning("presence: state.room_now could not be read", exc_info=True)
        return Presence(True, "room row unreadable (fail open until Phase 4)")
    if row is None:
        return Presence(True, "no room row (fail open until Phase 4)")
    ts = epoch(row.get("ts"))
    age = None if ts is None else now - ts
    #: TASK 230: ONE owner for the age-before-flag ordering (`brain/room_sight.py`).
    #: This reader was already age-first and its VERDICTS are unchanged; what
    #: changes is that the two blind reasons can no longer be confused when they
    #: are read back, because the stale one now names the READER that stopped
    #: rather than only the row that is old. `camera_ok` ABSENT still reads as ok
    #: here -- the opposite of `blocks.render_room`'s default, a disagreement that
    #: predates 230 and is left at each caller, since moving either would move a
    #: live verdict.
    sight = room_sight(has_row=True, age_s=age,
                       camera_ok=row.get(ROOM_CAMERA_OK) is not False,
                       fresh_s=fresh_s)
    if sight.unwatched:
        return Presence(False, "no perception publishing (room row has no ts)"
                        if age is None else
                        f"no perception publishing (room row {age:.0f}s old)")
    if sight.blind:
        return Presence(False, "camera dark")
    people = as_int(row.get("people"))
    unknowns = as_int(row.get(ROOM_UNKNOWNS))
    if people <= 0 and unknowns <= 0:
        return Presence(False, "empty room", people, unknowns)
    return Presence(True, "present", people, unknowns)


# ------------------------------------------------------- utterance mining


def _minable(text: str) -> str | None:
    """`RU:42-62`: drop the system-shaped lines and the ASR annotations."""
    cleaned = str(text or "").strip()
    if not cleaned or cleaned.startswith(_SYSTEM_PREFIXES):
        return None
    if _ANNOTATION.match(cleaned):
        return None
    return cleaned


def mine_utterances(store: Any, now: float, *, limit: int = MINE_LIMIT) -> dict[str, Any]:
    """Tail `turns` above the cursor; first sight starts at `MAX(id)`.

    `RU:94-142`. The cursor only ever moves forward, so a restart replays
    nothing and a store that has been running for a month does not flood the
    brief on the first tick.
    """
    state = read_state(store, UTTERANCE_STATE) or {}
    cursor = as_int(state.get("cursor"), -1)
    items = list(state.get("items") or [])
    fresh_cursor = cursor
    try:
        if cursor < 0:
            #: **THE SEED IS A WATERMARK, NOT A CLAIM ABOUT WHOSE TURN IT IS**,
            #: so it is deliberately left unfiltered where task 220 filtered
            #: the scene's and the response window's reads. First sight starts
            #: at the newest `role='user'` row of ANY source and mines nothing;
            #: the loop below is the reader that means HIS turn and it applies
            #: `HIS_TURN_SOURCES` per row. Filtering here would move the seed
            #: back to his newest row, and the rows in between would then be
            #: read once and dropped by that same filter -- identical output,
            #: one more read. Checked rather than assumed, because the two
            #: readers beside it had the fault.
            rows = store.query("turns", where={"role": "user"}, order="id desc", limit=1)
            fresh_cursor = as_int(rows[0]["id"]) if rows else 0
            new: list[dict[str, Any]] = []
        else:
            rows = store.query(
                "turns",
                where={"role": "user", "id": {">": cursor}},
                order="id asc",
                limit=limit,
            )
            new = []
            for row in rows:
                fresh_cursor = as_int(row.get("id"), fresh_cursor)
                # `docs/rules/mind-inner-voice.md:75`: "tail ... `turns` (role
                # user, VIA VOICE/WEB) above an id cursor". TASK 185 STEP 2:
                # this was a literal `("voice", "web")` -- a THIRD spelling of
                # the pair, beside `row_keys.HIS_TURN_SOURCES` and
                # `tools/quiet_gate.py:RYAN_SOURCES`, and
                # `test_inner_life.py:237` asserts only the other two equal, so
                # a drift here was invisible. `overheard` is another human and
                # is NOT mined: the design carries it on its own channel
                # (`mind-inner-voice.md:148`, `:424`, from `overheard.jsonl`),
                # not through the utterance tail.
                if row.get("source") not in HIS_TURN_SOURCES:
                    continue
                text = _minable(row.get("text") or "")
                if text is None:
                    continue
                new.append(
                    {
                        "id": as_int(row.get("id")),
                        "ts": epoch(row.get("ts")) or now,
                        "speaker": row.get("speaker"),
                        "text": truncate(text, 400),
                        "intent": None,
                        "seen": False,
                    }
                )
    except Exception:  # noqa: BLE001 - mining must never kill a tick
        log.warning("mining: turns could not be read", exc_info=True)
        return state
    items.extend(new)
    items = [i for i in items if now - as_float(i.get("ts")) <= RETAIN_S][-RETAIN_ROWS:]
    payload = {"cursor": fresh_cursor, "items": items, "ts": now, "mined": len(new)}
    write_state(store, UTTERANCE_STATE, payload, writer=WRITER)
    return payload


def heard_window(store: Any, now: float, *, limit: int = HEARD_MAX) -> list[dict[str, Any]]:
    """`RU:145-150`: the last four utterances inside the 1200 s HEARD window."""
    state = read_state(store, UTTERANCE_STATE) or {}
    items = [
        i
        for i in (state.get("items") or [])
        if now - as_float(i.get("ts")) <= HEARD_WINDOW_S
    ]
    return items[-limit:]


def last_utterance_ts(store: Any) -> float | None:
    state = read_state(store, UTTERANCE_STATE) or {}
    items = state.get("items") or []
    return as_float(items[-1].get("ts")) if items else None


# ------------------------------------------------------ intent extraction

#: BRIEF 613: how many things may show an intent was acted on: the schema's
#: `maxItems`, the clip on the reply and the prompt's "up to", read from here.
FULFILLING_MAX = 4

INTENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["intent", "fulfilling"],
    "properties": {
        "intent": {
            "type": "string",
            "description": (
                #: BRIEF 613: the clip is characters (`route.INTENT_TEXT_CHARS`),
                #: so the bound stated is that one; "under ten words" was not kept.
                "What the speaker said they would DO, in at most "
                f"{route_engine.INTENT_TEXT_CHARS} characters, or an "
                "empty string when the utterance states no intention."
            ),
        },
        "fulfilling": {
            "type": "array",
            "maxItems": FULFILLING_MAX,
            "items": {"type": "string"},
            "description": "Things whose appearance would show the intent was acted on.",
        },
    },
}

#: TASK 90. The old prompt led with the positive case and listed the negative
#: one as an aside, and results 89 measured the cost: 9 of 28 utterances that
#: state no intention came back with one, six of them plain instructions
#: addressed to the robot. A false intent is a PENDING-INTENT line for 20
#: minutes and a standing "Holding an intent" line in every prompt's Self block
#: until the nightly, so the robot would assert an intention its speaker never
#: had. This version leads with the negative case and NAMES the shapes that
#: failed. On task 90's tuning set it took false positives from 9/28 to 5/28 on
#: its own, and to 0/28 with the two gates below. Task 90 D.1 added the
#: negation clause: 0/28 on tuning (no regression) and 0/28 on a THIRD,
#: fresh held-out set carrying six negated forms, with recall 12/12 and
#: stems 12/12 -- the bar met on unseen data.
#:
#: The examples are deliberately second-person instructions to a machine, not
#: household speech: no line here is from either scored set, and none could be
#: mistaken for something Ryan said.
INTENT_SYSTEM = (
    "You extract stated intentions, and MOST utterances state none. Answer "
    "with an empty intent and an empty list unless the speaker said that THEY "
    "THEMSELVES will do something.\n"
    "Answer empty for all of these:\n"
    "- an instruction or request addressed to you, the machine "
    "(\"rotate the turret\", \"report the pressure reading\") -- that is the "
    "speaker's instruction to you, not an intention of their own;\n"
    "- a conditional or a maybe (\"if the gauge drops I might recalibrate\");\n"
    "- something a third party said they would do;\n"
    "- something already finished, in the past tense;\n"
    "- a question, a greeting, or an observation;\n"
    # TASK 90 D.1. Results 90's held-out miss was a NEGATED intention: the
    # prompt named every other shape and not that one, and the tuning set's two
    # negated lines passed by luck. Six surface forms are named because a
    # clause covering only "not going to" would pass by luck again.
    "- an intention the speaker REFUSED, dropped or ruled out, however it is "
    "phrased (\"not going to\", \"won't\", \"shan't\", \"decided against\", "
    "\"not planning to\", \"would rather not\") -- a declined action is not an "
    "intention, and saying one aloud does not create it.\n"
    "Only when the speaker states their own future action, answer with that "
    f"action in at most {route_engine.INTENT_TEXT_CHARS} characters, and up to "
    f"{spelled(FULFILLING_MAX)} concrete things whose "
    "appearance in the room would show they did it. Never invent an intention "
    "that was not stated."
)


def extractable(text: str) -> bool:
    """`IV:2475-2493`: skip backchannels; they cannot carry an intention."""
    cleaned = (text or "").strip()
    return len(cleaned) >= INTENT_MIN_CHARS and not _BACKCHANNEL.match(cleaned)


#: TASK 90's deterministic gates. Two shapes of false positive do not need a
#: model call to rule out, and results 89 showed the model gets them wrong: an
#: imperative addressed to the robot, and a third-party report or hedged
#: conditional. Ruling them out here also saves the call.
_ROBOT_ADDRESS = re.compile(
    r"^\s*(please\s+|now\s+|just\s+)*"
    r"(walk|turn|move|stop|stand|sit|crouch|lower|raise|follow|face|point|aim|"
    r"look|watch|listen|tell|show|say|report|remind|wait|hold|come|go|bring|"
    r"take|put|place|find|search|scan|check|count|read|repeat|answer|describe|"
    r"trace|warn|let)\b", re.I)
#: The veto is anchored to the OPENING of the line, not to "I" anywhere in it.
#: An earlier form vetoed on any first person and so let
#: "stand still until I come back" through -- an imperative to the machine whose
#: subordinate clause carries a first person. A stated intention opens with its
#: speaker, so anchoring keeps the guarantee and closes that shape.
_FIRST_PERSON_LEAD = re.compile(r"^\s*(i\b|i'm|i'll|i am|let me|we\b|we'll)", re.I)
_THIRD_PARTY = re.compile(
    r"^\s*(he|she|they|his|her|their)\b.*\b(said|told|mentioned)\b", re.I)
#: Narrow on purpose: an "if" clause with a modal. A plain "if" with a plain
#: future is still an intention.
_CONDITIONAL = re.compile(r"\bif\b.*\b(might|may|could|maybe|perhaps)\b", re.I)


def states_no_intention(text: str) -> str | None:
    """A reason this utterance cannot carry the speaker's own intention, or None.

    Deterministic and narrow. On task 90's tuning set it fires on all eight
    instructions to the robot, on one hedged conditional and on one third-party
    report, and on NONE of the twelve stated intentions -- that last property is
    what makes it safe to run before the model rather than after.
    """
    cleaned = (text or "").strip()
    if not _FIRST_PERSON_LEAD.match(cleaned) and _ROBOT_ADDRESS.match(cleaned):
        return "imperative to the robot"
    if _THIRD_PARTY.match(cleaned):
        return "third-party report"
    if _CONDITIONAL.search(cleaned):
        return "hedged conditional"
    return None


#: TASK 90, on gx10-1's B.5 read: `mind.intent` LEFT NO LEDGER ROW AT ALL.
#: `source='intent'` carried only the scheduler's shape, and no event name
#: containing "intent" existed anywhere in the store, so the live false-positive
#: rate for this consumer was not measurable -- results 89 could score the model
#: on a bench set and say nothing about how often it is wrong in the house. This
#: row is what makes that measurable.
#:
#: LENGTH ONLY. `chars` is the utterance's length; the utterance itself and the
#: extracted intent are never written here. The route's own ledger already
#: carries the intent text under its own rules; this row is for counting.
INTENT_CALL_EVENT = "intent_call"


def _record_intent_call(
    store: Any,
    now: float,
    *,
    chars: int,
    gate: str | None,
    called: bool,
    yielded: bool,
) -> None:
    """One `ledger` row per extraction decision, on every outcome."""
    append_ledger(
        store,
        route_engine.LEDGER_SOURCE,
        {
            "event": INTENT_CALL_EVENT,
            "family": "intent",
            "at": iso(now),
            "chars": int(chars),
            "gate": gate or "",
            "called": bool(called),
            "yielded": bool(yielded),
        },
        writer=WRITER,
    )


def _add_durable(durable: dict[str, Any], **kw: Any) -> None:
    """BRIEF 552: one durable add, as an op on the row (`route.add_durable`)."""
    route_engine.add_durable(durable, **kw)


async def extract_intents(
    store: Any,
    gateway: Any,
    now: float,
    *,
    tier: str = "b",
    per_spin: int = INTENT_PER_SPIN,
    tz: str = DEFAULT_TZ,
) -> dict[str, Any]:
    """At most three unseen utterances per spin, one model call each.

    Each accepted intent goes into the route's live ledger (rule 145, TTL
    1200 s, cap 12) and, when the utterance carries a deferred-time cue, into
    the durable side ledger too (rule 147, cap 30, review #16: a deferred
    commitment "would die there unseen").
    """
    state = read_state(store, UTTERANCE_STATE) or {}
    items = list(state.get("items") or [])
    todo = [i for i in items if not i.get("seen")][:per_spin]
    summary = {"considered": len(todo), "called": 0, "intents": 0, "durable": 0}
    if not todo:
        return summary
    route_state = route_engine.load(store, now)
    #: BRIEF 552: the durable entries this spin adds, as ops. The spin awaits
    #: model calls between its read and its write, and the nightly `intents`
    #: leg (a spawned child) reconciles the same row, so the adds are put on
    #: the row as it is at the write (`common.cas_update`: one read and one
    #: compare-and-set, synchronous and bounded, between awaits), never a
    #: copy read before the calls.
    durable_adds: list[dict[str, Any]] = []
    for item in todo:
        item["seen"] = True
        text = str(item.get("text") or "")
        if not extractable(text):
            continue
        # TASK 90: two shapes of false positive need no model call to rule out.
        gate = states_no_intention(text)
        if gate is not None:
            summary["gated"] = summary.get("gated", 0) + 1
            _record_intent_call(store, now, chars=len(text), gate=gate,
                                called=False, yielded=False)
            continue
        try:
            summary["called"] += 1
            #: BRIEF 599 (decision 216): the call does not start while a reply
            #: is coming or being spoken, and one in flight when a reply
            #: becomes certain is aborted and asked again after its last audio
            #: (`ask_deferrable`); the utterance is extracted then.
            reply = await ask_deferrable(getattr(gateway, "ambient_hold", None), "mind.intent",
                                         lambda text=text: gateway.complete_json(JsonRequest(
                    tier=tier,
                    priority=1,
                    deadline_s=INTENT_TIMEOUT_S,
                    messages=[
                        {"role": "system", "content": INTENT_SYSTEM},
                        {"role": "user", "content": text},
                    ],
                    schema=INTENT_SCHEMA,
                    schema_name="intent",
                    max_tokens=INTENT_MAX_TOKENS,
                    **_sampling.request_kwargs(_sampling.JUDGING),
                    tags={"consumer": "mind.intent"},
                )))
        except (AmbientHeld, AmbientAborted) as exc:
            # Task 18's 2026-09-07 ruling brought Tier B's priority-1 calls
            # under the speech hold, so this call can now be refused by the
            # gateway mid-spin: a reply started between the loop's own
            # `held()` check at the fire and the request leaving. A held call
            # is "not now", not "no": give the utterance back so the next spin
            # extracts it, where a failure marks it seen and moves on.
            item["seen"] = False
            summary["called"] -= 1
            summary["held"] = True
            log.info("intent: extraction held (%s)", exc)
            break
        except Exception as exc:  # noqa: BLE001 - a dead tier is not a lost tick
            log.info("intent: extraction failed (%s: %s)", type(exc).__name__, exc)
            break
        intent = truncate(reply.get("intent"), route_engine.INTENT_TEXT_CHARS).strip()
        _record_intent_call(store, now, chars=len(text), gate=None,
                            called=True, yielded=bool(intent))
        if not intent:
            continue
        fulfilling = [str(f) for f in (reply.get("fulfilling") or [])][:FULFILLING_MAX]
        speaker = str(item.get("speaker") or "someone")
        route_engine.add_intent(
            route_state,
            now=as_float(item.get("ts"), now),
            speaker=speaker,
            text=text,
            intent=intent,
            fulfilling=fulfilling,
        )
        item["intent"] = intent
        summary["intents"] += 1
        cue = route_engine.has_deferred_cue(text)
        if cue:
            durable_adds.append({"now": now, "date": local_date(now, tz), "speaker": speaker,
                                 "text": text, "intent": intent, "when_hint": cue})
            summary["durable"] += 1
    write_state(store, route_engine.STATE, route_state, writer=WRITER)
    if durable_adds:
        cas_update(store, route_engine.DURABLE_STATE,
                   [functools.partial(_add_durable, **kw) for kw in durable_adds],
                   writer=WRITER)
    state["items"] = items
    write_state(store, UTTERANCE_STATE, state, writer=WRITER)
    return summary


# ------------------------------------------------- BRIEF 859b (2): his ask's subject

#: One short line naming what he asked it to think over, resolved from the
#: exchange; his words stay the record (`mind.asked`'s `what`).
ASKED_SUBJECT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["subject"],
    "properties": {"subject": {"type": "string"}},
}
ASKED_SUBJECT_SYSTEM = (
    "He asked a small robot to think something over. His words were often vague "
    "(\"think about it\", \"just think it over\"); the exchange says what he meant. "
    "Name it in ONE short line, about the robot in the third "
    "person, the thing and his reason if he gave one -- for example \"a new name for "
    "itself, since thousands of kits are called Reachy\". Only what the exchange "
    "says; never invent. If it names nothing he asked it to think over, answer an "
    "empty subject."
)
ASKED_SUBJECT_MAX_TOKENS = 60
ASKED_SUBJECT_TIMEOUT_S = 15.0
ASKED_SUBJECT_PER_SPIN = 2


async def derive_asked_subjects(store: Any, gateway: Any, now: float, *, tier: str = "b",
                                limit: int = ASKED_SUBJECT_PER_SPIN, ids: Any = (),
                                apply: bool = True, call: Any = None) -> list[dict[str, Any]]:
    """BRIEF 859b (2): each ask with no subject yet (or, by `ids`, again) gets
    one from ONE ambient Tier B call over the exchange it came in, deferrable
    (decision 216: a reply coming waits it out or aborts it, and it is asked
    again). `apply` False derives and writes nothing (the catch-up's dry run);
    `call` wraps the call (the catch-up's yield to the voice). Returns
    `[{id, subject}]`. A held or failed call ends the spin; the next tries."""
    from mind import asked as mind_asked

    todo = (await asyncio.to_thread(mind_asked.needs_subject, store, ids=tuple(ids or ())))
    out: list[dict[str, Any]] = []
    for item in todo[: max(0, int(limit)) if not ids else None]:
        exchange = await asyncio.to_thread(mind_asked.exchange_around, store, item)
        text = (f"His words: {item.get('what')}\n"
                + (f"His reason: {item.get('why')}\n" if item.get("why") else "")
                + f"The exchange:\n{exchange}")

        request = JsonRequest(
            tier=tier, priority=1, deadline_s=ASKED_SUBJECT_TIMEOUT_S,
            messages=[{"role": "system", "content": ASKED_SUBJECT_SYSTEM},
                      {"role": "user", "content": text}],
            schema=ASKED_SUBJECT_SCHEMA, schema_name="asked_subject",
            max_tokens=ASKED_SUBJECT_MAX_TOKENS,
            **_sampling.request_kwargs(_sampling.JUDGING),
            tags={"consumer": "mind.asked_subject"})

        def make(request: Any = request) -> Any:
            return gateway.complete_json(request)

        try:
            if call is not None:
                reply = await call(make)
            else:
                reply = await ask_deferrable(getattr(gateway, "ambient_hold", None),
                                             "mind.asked_subject", make)
        except (AmbientHeld, AmbientAborted) as exc:
            log.info("asked: the subject call was held (%s)", exc)
            break
        except Exception as exc:  # noqa: BLE001 - a dead tier is not a lost ask
            log.info("asked: the subject call failed (%s: %s)", type(exc).__name__, exc)
            break
        subject = mind_asked.clean_subject((reply or {}).get("subject") if isinstance(
            reply, dict) else "")
        if not subject:
            continue
        out.append({"id": item.get("id"), "subject": subject})
        if apply:
            await asyncio.to_thread(mind_asked.set_subject, store, str(item.get("id")),
                                    subject, now=now)
    if apply and out:
        await merge_asked_repeats(store, gateway, now)
    return out


async def merge_asked_repeats(store: Any, gateway: Any, now: float) -> list[dict[str, Any]]:
    """BRIEF 859d (a): A SUBJECT NAMED LATER CAN SHOW A TWIN. An ask kept from
    his words alone gets its subject after (`derive_asked_subjects`); when the
    held asks' lines then repeat by 854b's check (`mind.asked.repeat_pairs`),
    the newer joins the older (`mind.asked.merge`: one ledger row naming both,
    nothing deleted). The merges made. Never raises."""
    from mind import asked as mind_asked

    from . import line_repeat

    try:
        state = await asyncio.to_thread(mind_asked.load, store)
        lines = mind_asked.embed_lines(
            line for item in state[mind_asked.ITEMS]
            if item.get("state") in (mind_asked.OPEN, mind_asked.HAS)
            for line in mind_asked.item_lines(item))
        if len(lines) < 2:
            return []
        vectors = await line_repeat.text_vectors(gateway, lines)
        out = []
        for newer, older, _score in mind_asked.repeat_pairs(state, vectors):
            got = await asyncio.to_thread(mind_asked.merge, store, newer, older, now=now,
                                          vectors=vectors)
            if got is not None:
                out.append(got)
        return out
    except Exception:  # noqa: BLE001 - a twin unmerged is merged at the next subject
        log.warning("asked: the held asks were not compared", exc_info=True)
        return []


# ------------------------------------------------------------ the need lane


def band(level: float, was: str | None) -> str:
    """The high band's hysteresis: on at 0.7, off at 0.65 (`IV:1644`)."""
    if level >= drive_engine.BAND_HIGH_ON:
        return "high"
    if was == "high" and level >= drive_engine.BAND_HIGH_OFF:
        return "high"
    if level >= drive_engine.LANE_ELECT_FLOOR:
        return "moderate"
    return "low"


def elect_lane(
    levels: dict[str, float],
    previous: dict[str, Any],
    now: float,
) -> dict[str, Any]:
    """`IV:1731-1792`: floor, hold, steal margin, dwell, and the act cooldown.

    The discounted level elects the lane; the route receives the RAW levels
    (`IV:2793`), which is why both are on the row.
    """
    acted_at = dict(previous.get("acted_at") or {})
    lane_levels: dict[str, float] = {}
    discounted: dict[str, float] = {}
    for drive, lane in drive_engine.LANE_OF_DRIVE.items():
        raw = as_float(levels.get(drive))
        lane_levels[lane] = raw
        since = now - as_float(acted_at.get(lane), float("-inf"))
        cool = min(1.0, max(0.0, since / drive_engine.DRIVE_ACT_COOLDOWN_S))
        discounted[lane] = raw * (cool if acted_at.get(lane) is not None else 1.0)

    held = previous.get("lane")
    held_since = as_float(previous.get("lane_since"), 0.0)
    best = max(discounted, key=lambda k: discounted[k]) if discounted else None
    lane = held
    why = "held"
    if held is None or discounted.get(held, 0.0) < drive_engine.LANE_HOLD_UNTIL:
        lane, why = (best, "elected") if (
            best is not None and discounted[best] >= drive_engine.LANE_ELECT_FLOOR
        ) else (None, "below floor")
        held_since = now
    elif best is not None and best != held:
        dwelt = now - held_since >= drive_engine.LANE_DWELL_S
        margin = discounted[best] - discounted.get(held, 0.0)
        if dwelt and margin >= drive_engine.LANE_STEAL_MARGIN:
            lane, why, held_since = best, "stolen", now
    bands = {
        name: band(value, (previous.get("bands") or {}).get(name))
        for name, value in lane_levels.items()
    }
    return {
        "ts": now,
        "lane": lane,
        "why": why,
        "lane_since": held_since,
        "levels": lane_levels,
        "discounted": discounted,
        "bands": bands,
        "acted_at": acted_at,
        "routed": bool(lane) and bands.get(lane or "", "low") == "high",
    }


def need_lane(store: Any, now: float) -> dict[str, Any]:
    """Re-elect from the drives row and write `mind.need_lane`."""
    levels = dict((read_state(store, DRIVES_STATE) or {}).get("levels") or {})
    previous = read_state(store, NEED_STATE) or {}
    row = elect_lane(levels, previous, now)
    write_state(store, NEED_STATE, row, writer=WRITER)
    return row


def mark_lane_acted(store: Any, lane: str | None, now: float) -> None:
    """`IV:2887-2889`: `need_acted_at[lane] = now` on an act."""
    if not lane:
        return
    row = read_state(store, NEED_STATE) or {}
    acted = dict(row.get("acted_at") or {})
    acted[lane] = now
    row["acted_at"] = acted
    write_state(store, NEED_STATE, row, writer=WRITER)


def drives_tick(
    store: Any, now: float, *, tz: str = DEFAULT_TZ, circadian: bool = False
) -> dict[str, Any]:
    """The drives engine's job: levels now, chronic over seven days.

    `drives.tick` writes nothing (rule 97: the engine owns no state), so the
    job's durable output is this row -- the need lane's input, re-elected every
    ten seconds by `need_lane` above without re-walking twelve hours of
    presence samples and a week of mood history.

    `circadian` is `BRAIN_REST_CIRCADIAN`'s live state, arriving as a parameter
    from `MindLoop.tick_drives` because `mind` must not read the brain's env
    (task 212).

    **`circadian_mult` ON THE ROW ANSWERS "WHAT IS IT NOW", AND ONLY THAT.**
    This is a `state` row keyed by name and overwritten every ten minutes, so
    it keeps no history and a night's series cannot be read from it -- the
    `state`-row rule CLAUDE.md states ("a state row answers what is it now,
    never how long has it been"). The series lives on the append-only
    `mood_history` ledger rows, which already carry the three levels and now
    carry this multiplier beside them (`mood.history_row`, read through from
    this very field so the number on a history row is literally the multiplier
    those levels grew under, not one recomputed at the mood tick's own clock).
    1.0 with the knob off, which is the honest reading and not a placeholder.

    **`growth_sources` IS THE GROWTH NEED'S DENOMINATOR** (task 338). It is a
    `state` field for the same reason `circadian_mult` is -- "what is it now"
    -- and it is read through onto the append-only `mood_history` row by
    `mood.read_inputs`, because a `state` row keeps no history and "did the
    growth need ever have anything to read" is a question about a series.
    """
    #: **TASK 338: THE GROWTH LEDGER, GATHERED ONCE AND USED TWICE.** The
    #: stamps go to `drive_engine.tick` (which handed `levels` an empty tuple
    #: until 338, so `competence` read rule 103's missing-ledger branch on
    #: every tick the robot has run) and the counts go on the row beside the
    #: levels. One read, so the level and the `goals`/`curiosities`/`newest_at`
    #: trio beside it describe the SAME instant of the store -- a second read
    #: inside `tick` would put a number on the row that the level was not
    #: computed from.
    growth = drive_engine.read_growth(store)
    #: BRIEF 705: the presence samples, read once and used twice, growth's rule.
    samples = drive_engine.read_presence_samples(store, now)
    levels = drive_engine.tick(store, now, tz=tz, circadian=circadian, growth=growth,
                               samples=samples)
    chronic = drive_engine.chronic(drive_engine.read_history(store, now), now)
    mult = circadian_mult_at(now, tz=tz) if circadian else 1.0
    row = {"ts": now, "levels": levels, "chronic": chronic, "circadian_mult": mult,
           #: BRIEF 919 (2): the curve the levels grew under, so an easing
           #: (`mood.relieve`) reads the level the need actually has.
           "circadian": bool(circadian), "tz": tz,
           #: **THE DENOMINATOR BESIDE THE LEVEL**, which is the whole reason
           #: this trio exists: `competence` 0.0 means "nothing to read" OR
           #: "progressed just now", and rule 103 makes those two the same
           #: number on purpose. `{goals: 0, curiosities: 0, newest_at: null}`
           #: is the empty read; anything else is a measurement. The same
           #: distinction 335 had to publish an `enabled` flag for.
           "growth_sources": growth.as_row(),
           #: BRIEF 705: THE CONNECTION NEED'S DENOMINATOR. `social` 0.0 with
           #: `samples: 0` is an empty read (no presence evidence), never "he
           #: was just here"; the level read 0.0 for eleven weeks and no surface
           #: could tell the two apart.
           "social_sources": drive_engine.presence_sources(samples)}
    write_state(store, DRIVES_STATE, row, writer=WRITER)
    return row


#: BRIEF 705: at least one presence sample a minute while nothing changes, and
#: one at once on a change of presence or of the camera. The residents' tick is
#: ten seconds (`loop.TICK_S`), so a flip is on the ledger within ten seconds.
PRESENCE_SAMPLE_S = 60.0

#: `present_now`'s reasons that are NO EVIDENCE: no room row, an unreadable one,
#: or perception not publishing. No sample is written for them -- a gap in the
#: samples is "not evidence of anything" (rule 100's thirty-minute cap) -- so a
#: dead perception neither fills the need as an absence nor discharges it.
NO_EVIDENCE_PREFIXES = ("no room row", "room row unreadable", "no perception publishing")


def _last_sample(store: Any) -> dict[str, Any] | None:
    try:
        rows = store.query("ledger", where={"source": drive_engine.PRESENCE_SAMPLE_SOURCE,
                                            "event": drive_engine.PRESENCE_SAMPLE_EVENT},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - a read that fails writes a fresh sample
        log.warning("presence sample: the last one could not be read", exc_info=True)
        return None
    payload = (rows[0].get("json") if rows else None)
    return payload if isinstance(payload, dict) else None


def sample_presence(store: Any, now: float) -> dict[str, Any] | None:
    """BRIEF 705: the connection need's presence sample, or None when none is due.

    `mind/drives.py:read_presence_samples` is the reader (rule 100) and nothing
    wrote what it reads: gx10-1 held no perception row with `present` in
    2,857,410. The verdict is `present_now`'s -- the one the brain already
    gates on -- over `state.room_now`; a blind camera is `present: False` with
    `camera_ok: False` (the robot cannot see him, which is what it believes).
    """
    presence = present_now(store, now)
    if presence.why.startswith(NO_EVIDENCE_PREFIXES):
        return None
    camera_ok = presence.why != "camera dark"
    last = _last_sample(store)
    if last is not None:
        same = (last.get(drive_engine.PRESENCE_SAMPLE_PRESENT) is presence.present
                and last.get(ROOM_CAMERA_OK) is camera_ok)
        last_at = epoch(last.get("ts"))
        if same and last_at is not None and 0.0 <= now - last_at < PRESENCE_SAMPLE_S:
            return None
    row = {"event": drive_engine.PRESENCE_SAMPLE_EVENT, "ts": iso(now),
           drive_engine.PRESENCE_SAMPLE_PRESENT: presence.present,
           ROOM_CAMERA_OK: camera_ok, "why": presence.why,
           "people": presence.people, ROOM_UNKNOWNS: presence.unknowns}
    append_ledger(store, drive_engine.PRESENCE_SAMPLE_SOURCE, row, writer=WRITER)
    return row


# ------------------------------------------------------------ curiosities


def read_curiosities(store: Any, limit: int = 40) -> list[dict[str, Any]]:
    """The `curiosity.<slug>` rows `brain.tools.memory.note_curiosity` writes."""
    try:
        rows = store.query(
            "state", where={"key": {"like": "curiosity.%"}}, order="updated_at desc", limit=limit
        )
    except Exception:  # noqa: BLE001
        log.warning("curiosities could not be read", exc_info=True)
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                continue
        if isinstance(payload, dict):
            out.append({"id": row.get("key"), **payload})
    return out


# -------------------------------------------------------- the idle push


def last_turn_at(store: Any, session_id: str, now: float) -> float | None:
    """When either party last said anything on the voice session."""
    try:
        rows = store.query(
            "turns", where={"session_id": session_id}, order="id desc", limit=1
        )
    except Exception:  # noqa: BLE001
        return None
    if not rows:
        return None
    return epoch(rows[0].get("ts"))


def reflective_open(store: Any, session_id: str, now: float) -> bool:
    """`ivp:372-383`, the ONE predicate (it is implemented twice in RRRobot).

    "A voice turn that BREAKS a long silence is exactly the natural opening; a
    mid-thread turn is not." Engagement is perception's (6.3) and absent, and
    a stale engagement read is open (`ivp:50-53`), so its clause is true here.
    """
    last = last_turn_at(store, session_id, now)
    return last is None or (now - last) >= REFLECTIVE_OPEN_SILENCE_S


def idle_push_due(
    store: Any,
    now: float,
    *,
    rows: dict[str, dict[str, Any]],
    session_id: str,
) -> tuple[bool, str]:
    """`IV:1323-1369`: the per-row gate, the cooldown and the storm guard."""
    if not rows:
        return False, "spool empty"
    push = read_state(store, PUSH_STATE) or {}
    last_push = as_float(push.get("last_at"), float("-inf"))
    signature = ",".join(sorted(str(p.get("id")) for p in rows.values()))
    if "ritual" in rows:
        return True, "ritual pushes at once"
    if now - last_push < IDLE_DELIVER_COOLDOWN_S:
        return False, "push cooldown"
    if (
        signature == push.get("signature")
        and now - as_float(push.get("signature_at"), float("-inf")) < IDLE_STORM_GUARD_S
    ):
        return False, "storm guard: same spool signature"
    last_turn = last_turn_at(store, session_id, now)
    if "moment" in rows:
        if last_turn is None or now - last_turn >= IDLE_DELIVER_AFTER_S:
            return True, "lull"
        return False, "mid-conversation"
    if "reflective" in rows:
        if reflective_open(store, session_id, now):
            return True, "reflective open"
        return False, "reflective not open"
    return False, "no row gated open"


def record_push(store: Any, now: float, rows: dict[str, dict[str, Any]]) -> None:
    signature = ",".join(sorted(str(p.get("id")) for p in rows.values()))
    previous = read_state(store, PUSH_STATE) or {}
    write_state(
        store,
        PUSH_STATE,
        {
            "last_at": now,
            "signature": signature,
            "signature_at": (
                as_float(previous.get("signature_at"), now)
                if previous.get("signature") == signature
                else now
            ),
        },
        writer=WRITER,
    )


__all__ = [
    "derive_asked_subjects",
    "merge_asked_repeats",
    "DRIVES_STATE",
    "NEED_STATE",
    "PUSH_STATE",
    "UTTERANCE_STATE",
    "Presence",
    "band",
    "drives_tick",
    "elect_lane",
    "extract_intents",
    "extractable",
    "heard_window",
    "idle_push_due",
    "last_turn_at",
    "mark_lane_acted",
    "mine_utterances",
    "need_lane",
    "sample_presence",
    "present_now",
    "read_curiosities",
    "record_push",
    "reflective_open",
]
