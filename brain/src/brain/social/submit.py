"""TASK 137, plan E2: the proactive submitter -- the robot saying something first.

WHAT THIS IS. One function that turns "the gate chose to raise something" into a
turn on Ryan's own session, with the four pre-checks in front of it and a reason on
every refusal. It carries NO WORDS of its own beyond a fixed directive that is
OURS: what the robot actually says is the model's at that moment, and choosing the
words is E3's job (L4 with caps), not this one's.

**THE KNOB IS OFF AND NOTHING SPEAKS UNTIL gx10-1 ARMS IT.** `BRAIN_SOCIAL_SPEECH`
in the allowlist form (only 1/true/yes/on), so a typo leaves it off -- the opposite
of every older `BRAIN_*` flag, which are denylists that a typo turns ON.

**`state.mute` IS NOT A PRE-CHECK, and that is a deviation from the plan's list
with a ruling behind it.** Plan E2 says "before submitting: `state.mute` false";
RYAN-DECISIONS 27 says "muting should not silence speech" -- mute means stop
LISTENING only. D2 already carries mute as the 1800 s post-unmute damper on the
gate's own drive, which is the quieter-not-silent reading, and a second mute check
here would be the veto Ryan ruled against. A muted robot may remark.

THE FOUR THAT ARE PRE-CHECKS, each driven as a SHUT/OPEN pair through the entry
point:

1. **rest depth** -- the gain clamps at ANY depth (RYAN-DECISIONS 26.2 and 33, and
   D2's own clamp), so a resting robot initiates nothing. This is the act's door,
   the same clamp applied a second time, which is deliberate: the gate's decision
   and the act can be separated by time.
2. **the speech hold** -- `SpeechHold.held()` is TRUE WHEN SHUT, which reads
   backwards and is the shape of the live bug this nearly became: the check is
   `not hold.held()`. `app.py` sets `hold.admission = voice_admission.busy`, so a
   voice turn in flight closes it.
3. **no active run on `reachy`** -- the LATEST state per `run_id`, never a count of
   rows: `runs` holds one row per state TRANSITION and every finished run leaves
   PENDING and STREAMING behind for ever (the quiet gate's first clause, task 71).
4. **TTS answering** -- one request, injected as a callable. A remark the robot
   cannot say is worse than silence: the run would burn a Tier A call, write a
   turn Ryan never hears, and leave a reply hanging in the history.

THE CALL IS AMBIENT AND THEREFORE ABORTABLE, with nothing to register: the
gateway's ambient registry keys on `tier == "a"` and `priority >=
AMBIENT_PRIORITY` ("a consumer written next week is abortable without registering
anywhere", `gateway.py:666`), so `wire_priority=AMBIENT_PRIORITY` IS the
registration, and a voice turn cancels the remark before its first token.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from . import rows

log = logging.getLogger("brain.social.submit")

WRITER = "brain.social.submit"

#: The knob, ALLOWLIST form (`app._on`): only 1, true, yes and on turn it on.
SPEECH_ENV = "BRAIN_SOCIAL_SPEECH"

#: The trigger, which is also what makes the user row's `source` read `social`
#: (`turn/engine.py`'s `_persist_user_turn`). It is declared in
#: `brain/turn/states.py` beside its admission priority of 20 so there is ONE
#: spelling and the engine does not import this package.
from ..turn.states import SOCIAL_TRIGGER  # noqa: E402  (after the constants it names)

TRIGGER = SOCIAL_TRIGGER

#: How far back the in-flight read looks. The scene's own window
#: (`scene.SceneTask.RUNS_WINDOW_S`), because a run older than this with no
#: terminal row is a lost run rather than a live one, and treating it as live
#: would mute the robot for ever.
RUNS_WINDOW_S = 900

#: **THE DIRECTIVE IS OURS AND MAY BE RECORDED VERBATIM** (the brief's own line).
#: It is not Ryan's words and it is not the robot's reply: it is the instruction
#: that stands where a person's turn would be, and it says so in the first clause
#: so a reader of the history cannot mistake it for something he said.
#: BRIEF 728: IN THE FIRST PERSON, WITH HIM IN THE THIRD. It read "(nothing was
#: said to you — you are choosing to speak first. Say the one thing you have
#: been meaning to say ...)", and on 12-01 the model turned it onto him ("you
#: were going to say something about Alec, I think. I'm listening.").
DIRECTIVE = (
    "(nobody said anything to me just now — I am choosing to speak first, with "
    "one thing of my own for him, in my own words, in a sentence or two. If it no "
    "longer seems worth saying, I stay silent.)"
)

#: BRIEF 646 (planning's ruling): AN AFTERTHOUGHT'S OWN DIRECTIVE. It is not
#: the robot speaking first: it has just answered him and continues that
#: answer. `DIRECTIVE` above is every other remark's, byte for byte.
#: BRIEF 660: speaking to him, said once, never of checking or its memory.
AFTERTHOUGHT_DIRECTIVE = (
    "(you have just finished answering him -- continue that answer now, speaking "
    "to him as \u201cyou\u201d, never \u201che\u201d, with the one thing to "
    "add, in a sentence or two, said once; never speak of checking, looking "
    "anything up or your memory. If it is no longer worth adding, stay silent.)"
)

#: BRIEF 670 (2): AN UNDONE ACT'S CONTINUATION. Its reply said an act was done
#: that no call did; the main model now makes that call itself, with the
#: arguments it chooses, or says it has not. The one remark turn that is NOT
#: read-only (`remark_turn`): the act is his own asked-for act, put right.
UNDONE_ACT_DIRECTIVE = (
    "(you have just told him something was done that you did not do: no call was "
    "made. Make that call now and then say it is done, or say plainly that you "
    "have not done it. One or two sentences.)"
)

#: Every refusal this module can return, so a census can enumerate them rather
#: than discovering them. The order is the order they are checked in.
REFUSALS: tuple[str, ...] = (
    "knob_off", "no_engine", "resting", "his_turn", "speaking", "run_in_flight",
    "tts_down", "busy", "dropped", "withdrawn",
)
#: BRIEF 693b: `his_turn` is the hold shut by HIS voice turn (the task-57
#: admission: his onset, his run in flight), named apart from `speaking` (the
#: robot's own audio). Every live `speaking` refusal of an afterthought since
#: 693 was his onset (11-30 00:50:11.5, 04:42:41.1, 04:43:00.5Z: 0.19, 0.04
#: and 0.10 s after his first voiced frame, the reply's audio over 3.4 to
#: 4.4 s before). `withdrawn`: a follow-up that waited for the robot's own
#: audio and whose offer his onset withdrew meanwhile.


def runs_in_flight(store: Any, *, session_id: str = "reachy",
                   window_s: int = RUNS_WINDOW_S, now: float | None = None) -> list[str]:
    """Run ids on ONE session whose latest state is not terminal.

    `console/api.py:_runs_in_flight` is the canonical shape and is deliberately
    cross-session; the brief asks about `reachy`, so this is that query with the
    session predicate added rather than a filter applied afterwards -- the inner
    voice's own runs on `reachy-iv` must not mute a remark on Ryan's session.

    The cutoff is built as an ISO string to the precision the column carries and
    with no trailing `Z`: `ts` is ISO text, and an epoch compared against it
    returns EVERY row (any text sorts above any integer in SQLite) while a `Z`
    suffix drops the boundary second (`'…41.475Z' < '…41Z'`).
    """
    at = time.time() if now is None else float(now)
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at - float(window_s)))
    try:
        found = store.read_sql(
            "SELECT run_id, state FROM runs r WHERE ts >= ? AND session_id = ? AND id = "
            "(SELECT MAX(id) FROM runs WHERE run_id = r.run_id)",
            (cutoff, session_id))
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("submit: runs read failed", exc_info=True)
        #: FAIL CLOSED: a read that failed is not evidence the session is quiet,
        #: and the cost of being wrong here is the robot talking over Ryan.
        return ["unreadable"]
    terminal = {"final", "silent", "aborted", "error"}
    return [str(row[0]) for row in found if str(row[1]).lower() not in terminal]


def pre_checks(store: Any, *, enabled: bool, engine: Any, asleep: bool = False,
               hold: Any = None, tts_ok: Callable[[], bool] | None = None,
               session_id: str = "reachy", now: float | None = None,
               correction: bool = False) -> dict[str, Any]:
    """Every pre-check, as a dict, with the FIRST refusal named.

    BRIEF 660 (planning's ruling): `correction` -- the want is an afterthought
    CORRECTION (`afterthought.is_correction_offer`, read by `l4.words`) -- is
    the one remark the `speaking` door lets through: its words are written
    while the reply plays, so they are ready when it ends. Every other remark
    still waits for the robot to finish.

    Returns all of them rather than short-circuiting, so a census and a results
    table can say which door was shut -- "it did not speak" is not a measurement
    and "`tts_down` 14 times today" is. The checks themselves are ordered cheapest
    first, and `tts_ok` is only CALLED when everything else is open: a probe is a
    request on the voice box and asking it while resting would be traffic nobody
    needed.
    """
    shut = hold is not None and _held(hold)
    his = shut and _his_turn(hold)
    checks: dict[str, bool] = {
        #: True means OPEN (this door is not in the way).
        "knob_off": bool(enabled),
        "no_engine": engine is not None,
        #: **TASK 171, DECISION 69: THE ONE PREDICATE, NOT A SECOND
        #: EXPRESSION OVER THE FACTOR.** This read `float(rest_factor) >= 1.0`
        #: under a comment saying "the gain clamps to <= 0 at ANY depth, so
        #: `factor < 1.0` is resting" -- and it never shut once, because
        #: `rest_factor()` was 1.0 at every depth for the life of the box. So
        #: the any-depth semantics were never executed, and decision 69 ruled
        #: the line at `resting` (full sleep) instead. It arrives as the
        #: PREDICATE rather than as arithmetic here, because two expressions
        #: over one quantity is how `bid.py` and this file came to disagree
        #: about the same robot. `rest_factor` still travels for the ROW.
        "resting": not asleep,
        #: `held()` IS TRUE WHEN SHUT. Inverted here, once, with the name saying
        #: which way it reads. BRIEF 693b: shut by HIS turn it is `his_turn`,
        #: and no remark passes it, a correction included; shut by the robot's
        #: own audio it is `speaking`, which a correction passes (660).
        "his_turn": not his,
        "speaking": bool(correction) or not (shut and not his),
        "run_in_flight": not runs_in_flight(
            store, session_id=session_id, now=now),
    }
    first = next((name for name, open_ in checks.items() if not open_), None)
    if first is None:
        #: LAST, and only here: one request on the voice box, and only when the
        #: remark would otherwise go.
        checks["tts_down"] = _tts_ok(tts_ok)
        first = None if checks["tts_down"] else "tts_down"
    else:
        #: Not called, and recorded as not called rather than as False -- which
        #: would read as "TTS is down" in a census.
        checks["tts_down"] = True
    return {"open": first is None, "refusal": first, "checks": checks}


def _his_turn(hold: Any) -> bool:
    """BRIEF 693b: is the hold shut by his voice turn (`SpeechHold.holder`)?
    A hold that cannot say is the robot's own (today's reading)."""
    holder = getattr(hold, "holder", None)
    if not callable(holder):
        return False
    try:
        from ..scheduler.hold import HOLDER_HIS_TURN

        return str(holder() or "") == HOLDER_HIS_TURN
    except Exception:  # noqa: BLE001 - an unreadable holder names nobody
        return False


def _held(hold: Any) -> bool:
    try:
        return bool(hold.held())
    except Exception:  # noqa: BLE001
        log.warning("submit: the speech hold could not be read", exc_info=True)
        #: FAIL CLOSED, for the same reason as the runs read: an unreadable hold
        #: is not an open one.
        return True


def _tts_ok(probe: Callable[[], bool] | None) -> bool:
    if probe is None:
        #: NO PROBE IS NOT A PASS. The app wires the real one; a caller that
        #: wires none is refused rather than allowed to speak into a voice path
        #: nobody checked.
        return False
    try:
        return bool(probe())
    except Exception:  # noqa: BLE001
        log.warning("submit: the TTS probe raised", exc_info=True)
        return False


def remark_turn(*, session_id: str = "reachy", agenda_id: str = "",
                system_context: str | None = None, directive: str = DIRECTIVE,
                recall_text: str | None = None, recalled: Any = None) -> Any:
    """The turn a remark is. `trigger` 20, wire priority ambient, no speaker.

    `via` stays None, as the inner voice's does: `via` names the channel a PERSON
    arrived on, and nobody arrived. The user row's `source` reads `social` from the
    TRIGGER instead (`engine.py`'s `_persist_user_turn`), which is why that is a
    trigger comparison there and not a widened `via` tuple.
    """
    from ..gateway import AMBIENT_PRIORITY
    from ..turn.turns import Turn

    return Turn(
        text=directive,
        session_id=session_id,
        trigger=TRIGGER,
        via=None,
        system_context=system_context,
        #: THE WIRE PRIORITY, not the admission one, and it is what makes the call
        #: abortable (module docstring): the ambient registry keys on it, so there
        #: is nothing to register and a voice turn cancels this before its first
        #: token. Leaving it at the engine's default 0 would put the robot's
        #: remark on equal footing with Ryan's own voice in vLLM's queue.
        wire_priority=AMBIENT_PRIORITY,
        #: BRIEF 670: an undone act's continuation may make the call it claimed.
        read_only=directive != UNDONE_ACT_DIRECTIVE,
        #: BRIEF 398: the preamble is an instruction, never a line to say.
        directives=(directive,),
        #: BRIEF 728 (3): the raise's recall, queried with its note and read
        #: once by `l4.words`; None on every other remark.
        recall_text=recall_text,
        recalled=recalled,
    )


async def submit(engine: Any, store: Any, *, enabled: bool, rest_factor: float,
                 #: TASK 171 / DECISION 69: the DECISION. `rest_factor` beside
                 #: it is the TELEMETRY, written to the row and read by nothing
                 #: -- the number that was missing when this door's documented
                 #: behaviour went four weeks without executing.
                 asleep: bool = False,
                 hold: Any = None, tts_ok: Callable[[], bool] | None = None,
                 session_id: str = "reachy", agenda_id: str = "", why: str = "",
                 system_context: str | None = None,
                 now: float | None = None,
                 #: BRIEF 646: an afterthought's own (`AFTERTHOUGHT_DIRECTIVE`).
                 directive: str = DIRECTIVE,
                 #: BRIEF 660: an afterthought correction (`pre_checks`).
                 correction: bool = False,
                 #: BRIEF 693b: an afterthought's follow-up WAITS for the
                 #: robot's own audio to end instead of being refused
                 #: `speaking`: up to `wait_s` (its offer's shelf), `waiting()`
                 #: called once as it starts, and refused `withdrawn` when
                 #: `stands()` says its offer is gone after the wait.
                 wait_s: float = 0.0, waiting: Callable[[], Any] | None = None,
                 stands: Callable[[], bool] | None = None,
                 #: BRIEF 728 (3): the note's recall (`remark_turn`).
                 recall_text: str | None = None, recalled: Any = None) -> dict[str, Any]:
    """Say something first, or say why not. Never raises.

    Returns a row with `delivered`, a `reason` on every refusal, and the
    admission verbatim. **`delivered` IS ABOUT ADMISSION, NOT ABOUT SPEECH**: this
    function cannot know whether the robot spoke -- the run's terminal says that,
    and awaiting it is E3's, where the words are chosen. A `delivered: true` row
    whose run went SILENT is the robot deciding not to speak after all, which is a
    different fact and gets a different row.
    """
    at = time.time() if now is None else float(now)
    #: BRIEF 521: the in-flight read (and the voice box's probe) on a worker
    #: thread; `submit` is awaited on the loop outside the read-ahead.
    gate = await asyncio.to_thread(pre_checks, store, enabled=enabled, engine=engine,
                                   asleep=asleep, hold=hold, tts_ok=tts_ok,
                                   session_id=session_id, now=at, correction=correction)
    #: TASK 171: THE QUANTITY EVERY SOCIAL DECISION DEPENDS ON, AND IT WAS ON
    #: NO ROW. `rest_factor` appeared on 0 of 1,618,285 ledger rows (gx10-1):
    #: it was published only through `Moment.describe()` -> `/health`, which
    #: reads NOW and cannot be bound to an instant, so the four weeks in which
    #: `app.py` passed the wrong object left no row that could have shown it.
    #: A number, ours, on every attempt -- delivered or refused.
    factor = round(float(rest_factor), 4)
    waited: float | None = None
    if not gate["open"] and gate["refusal"] == "speaking" and wait_s > 0.0:
        from ..scheduler.hold import until_released

        started = time.monotonic()
        if callable(waiting):
            try:
                waiting()
            except Exception:  # noqa: BLE001 - a signal never costs the remark
                log.warning("submit: the wait could not be announced", exc_info=True)
        await until_released(hold, float(wait_s))
        waited = round(time.monotonic() - started, 3)
        at = time.time() if now is None else max(float(now), time.time())
        if callable(stands) and not stands():
            return _record(store, {"delivered": False, "reason": "withdrawn",
                                   "checks": gate["checks"], "run_id": None,
                                   "admission": None, "agenda_id": agenda_id, "why": why,
                                   "rest_factor": factor, "waited_s": waited})
        gate = await asyncio.to_thread(pre_checks, store, enabled=enabled, engine=engine,
                                       asleep=asleep, hold=hold, tts_ok=tts_ok,
                                       session_id=session_id, now=at,
                                       correction=correction)
    extra = {} if waited is None else {"waited_s": waited}
    if not gate["open"]:
        return _record(store, {"delivered": False, "reason": gate["refusal"],
                               "checks": gate["checks"], "run_id": None,
                               "admission": None, "agenda_id": agenda_id, "why": why,
                               "rest_factor": factor, **extra})

    #: TASK 138 E3: L4 supplies the DELIBERATION FRAME here. E2's `DIRECTIVE` is the
    #: fixed marker standing where a person's turn goes; this is the system-position
    #: frame that offers the model its two outs (`STAY_SILENT`, a lower rung). The
    #: submitter stays ignorant of them -- it carries the frame and reads nothing in
    #: the reply, so one module decides what the outs ARE.
    turn = remark_turn(session_id=session_id, agenda_id=agenda_id,
                       system_context=system_context, directive=directive,
                       recall_text=recall_text, recalled=recalled)
    try:
        run_id, admission = await engine.submit(turn)
    except Exception:  # noqa: BLE001 - a failed submit is a refusal, not a crash
        log.warning("submit: the engine refused a remark", exc_info=True)
        return _record(store, {"delivered": False, "reason": "no_engine",
                               "checks": gate["checks"], "run_id": None,
                               "admission": None, "agenda_id": agenda_id, "why": why,
                               "rest_factor": factor})

    name = str(getattr(admission, "value", admission) or "").lower()
    #: BUSY is the engine-busy rule (`IV:2404-2408`): "a wake that collides with an
    #: active run on its session is dropped ... the next tick is the retry". It is
    #: a refusal with a reason, not an error, and the held queue is what re-offers
    #: the candidate behind it.
    delivered = run_id is not None and name not in ("busy", "dropped")
    return _record(store, {
        "delivered": delivered,
        "reason": "" if delivered else (name or "busy"),
        "checks": gate["checks"], "run_id": run_id, "admission": name,
        "agenda_id": agenda_id, "why": why, "rest_factor": factor, **extra,
    })


def _record(store: Any, row: dict[str, Any]) -> dict[str, Any]:
    """One `social` ledger row per attempt. KINDS, COUNTS AND REASONS.

    The directive's LENGTH, never its text -- even though the directive is ours and
    the brief allows it verbatim, a row that carries one sentence of ours today is
    a row somebody widens to the reply tomorrow. `agenda_id` and `why` are slugs.
    """
    payload = {
        "event": rows.SUBMIT,
        "delivered": bool(row["delivered"]),
        "reason": row["reason"],
        "admission": row["admission"],
        "run_id": row["run_id"],
        "agenda_id": row["agenda_id"],
        "why": row["why"],
        "directive_chars": len(DIRECTIVE),
        #: TASK 171. `.get` with a default rather than `row[...]`, because a
        #: caller that builds the row itself (the tests, and `perform`'s own
        #: refusal paths) must not raise for want of a telemetry field; the
        #: default is None and NOT 1.0, so "nobody recorded it" is not spelled
        #: the same as "awake" -- which is the whole fault this field exists
        #: because of.
        "rest_factor": row.get("rest_factor"),
        "shut": [name for name, open_ in (row["checks"] or {}).items() if not open_],
    }
    if row.get("waited_s") is not None:
        #: BRIEF 693b: how long a follow-up waited for the robot's own audio.
        payload["waited_s"] = row["waited_s"]
    try:
        store.append("ledger", {"source": rows.SOURCE, "json": payload}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a row never costs the remark
        log.warning("submit: the ledger row failed", exc_info=True)
    return row | {"row": payload}


__all__ = [
    "AFTERTHOUGHT_DIRECTIVE",
    "UNDONE_ACT_DIRECTIVE",
    "DIRECTIVE",
    "REFUSALS",
    "RUNS_WINDOW_S",
    "SPEECH_ENV",
    "TRIGGER",
    "WRITER",
    "pre_checks",
    "remark_turn",
    "runs_in_flight",
    "submit",
]
