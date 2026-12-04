"""Soma: interoception. Nine vitals, one transition machine, one beat at a time.

`docs/rules/mind-affect.md` section 2 (rules 72-96). Rules 80-92 are the
machine and carry **verbatim**; every reader is a re-derive and lives in
`mind/vitals.py` with its own citation (discrepancy 5).

The machine's whole job is to make a fault felt once and a recovery felt once:

* hysteresis (rule 80) so a flicker is not a fault -- three ticks in, two out,
  "≈30 min in / ≈20 min out" at soma's ten-minute cadence;
* the anesthesia reset (rule 81) so a gap in the ticks cannot be reported as
  continuity -- "owed surviving a gap would fabricate the very persistence the
  gap guard forbids (A-F3)";
* the refractory with its owed re-arm (rule 82) so a flapping vital speaks
  once and a sustained one is still felt -- "one-shot owed keeps sustained
  faults felt exactly once";
* quiet-hours parking (rule 89) so nothing wakes the house, and rule 91's
  drain so a parked beat cannot later claim the quiet window as its outage --
  "a {dur} render would claim the QUIET-WINDOW length as darkness ... a spoken
  lie".

`soma_enabled` (section 2 preamble, `soma.py:72-76`) gates **admission only**:
an admitted beat is a MOMENT (`moments.admit(text, ..., source="soma")`,
`soma.py:481`; here `residents.admit_moment`), the ordinary substrate every
faculty reads -- the inner life, preoccupation's soma lane, and `mind_say`'s
"what happened today", whose one agenda offer the one decider raises.
BRIEF 653 (decision 257, "yes it can talk to it about its own body"): the
mind loop's tick admits (`admit_beats=True`). The function's own default stays
False so a bare call admits nothing. `hold` is the caller's mute-or-rest
verdict and parks a transition exactly as quiet hours do (rule 89), drained
once when the hold lifts (rule 91): a beat is felt once and never repeated.

State: one `state` row, `mind.soma`, whose payload is `soma.json`'s keys
(version 3, rule 96). Beats and transitions: `ledger`, `source = "soma"`.
The robot's on/off intent is `state.mind.robot_intent`, read here and never
written here -- **and NOTHING in this tree writes it** (task 218 step 4,
2026-10-17). This sentence used to cite "`docs/contracts/console-api.md`'s
writer"; that contract does not mention the key. The writer is the OLD
robot's console start/stop route (`docs/rules/mind-affect.md:480`,
`docs/results/14-mind-slice-1.md:81`, which records the owner as "the
console ... read by soma, never written by it") and it was never ported.
That is not a defect here: `effective_intent` below is built for the
absence -- rule 84, "no row or an unparseable one reads **on**: an absent
console is not a power-down" -- so the row being missing is a state this
module decides deliberately. A reader whose absence is designed for, with
the design written down, is the opposite of the blind readers 218 repaired.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    epoch,
    pressure,
    quiet_hours,
    read_room,
    read_state,
    write_state,
)
from .vitals import (
    VITALS,
    MindProbe,
    Reading,
    combine_disks,
    perception_heartbeat,
    read_disk,
    read_head_follow,
    read_heat,
    read_memory,
    read_motion,
    read_motor_fault,
    read_room_sense,
    read_sight,
    read_stages,
    room_unknown,
)

log = logging.getLogger("mind.soma")

WRITER = "mind.soma"
STATE = "mind.soma"
INTENT_STATE = "mind.robot_intent"
LEDGER_SOURCE = "soma"
#: BRIEF 745 (planning's addition 2): ONE ROW PER TICK, beside the beats, so a
#: beat that should have been felt and was not (12-02 21:32:31Z) can be read
#: back: `{event, ts, quiet, vitals: {name: {reading, reason, value, status,
#: bad, good, pending}}, beats}`. Declared also in `brain/row_keys.py`
#: (`SOMA_TICK_*`, held equal by test); `mind` imports no `brain`.
TICK_EVENT = "soma.tick"
TICK_VITALS = "vitals"
TICK_READING = "reading"
TICK_BAD = "bad"
TICK_GOOD = "good"
#: BRIEF 653: the `source` an admitted beat's moment carries (`soma.py:481`).
MOMENT_SOURCE = "soma"
#: Rule 96, `soma.py:87`.
STATE_VERSION = 3

#: Rule 74, `soma.py:55`: "stale-off bound (unanimous pass-1); override
#: persists ONCE".
INTENT_OFF_MAX_S = 86400.0
#: Rule 80, `soma.py:62-63`: three ticks in, two out.
BAD_TICKS = 3
GOOD_TICKS = 2
#: Rule 81, `soma.py:64`: a gap this long is anesthesia, not history.
TICK_GAP_MAX_S = 1500.0
#: Rule 82, `soma.py:65`: the refractory, measured from the recovery beat.
REBOUND_S = 14400.0
#: **BRIEF 486 (seconds): THE REFRACTORY IS PRESSURE** (decisions 83 and 187).
#: A degrade inside `REBOUND_S` of a recovery beat was refused and owed, and
#: the owed one paid at `last_beat.ts + REBOUND_S` whatever it was. Now the
#: recovery beat leaves `REBOUND_W` halving every `REBOUND_HL_S` (the old four
#: hours, a working value; `rebound_pressure`) against the degrade's want
#: (`degrade_want`): `DEGRADE_WANT` for a fresh one, growing by one every
#: `REBOUND_SUSTAIN_S` it has been held owed -- a flap is refused, a fault
#: that stays is felt sooner the longer it stays (about 2 h after a
#: recovery for one that began within the half hour, not 4). Still one beat
#: (rule 82's one-shot owed) and still measured from the recovery beat, never
#: from the suppression.
REBOUND_W = 2.0
REBOUND_HL_S = REBOUND_S
DEGRADE_WANT = 1.0
REBOUND_SUSTAIN_S = REBOUND_S
#: Rule 83, `soma.py:66`: the consumer's freshness gate. One constant, not the
#: source's two (the consumer hardcoded 1500 rather than importing it).
SOMA_STALE_S = 1500.0

#: Rule 85: sight is the one vital that degrades on the first bad reading.
#: BRIEF 656: and `motion` -- the body's own flag is already its stall
#: watch's verdict, not a flicker, and a fault standing when this landed
#: (or at any boot with no beat yet) is felt at the FIRST tick, never
#: grandfathered by thirty minutes of streak.
#: BRIEF 655: and the three body vitals it adds -- a latched motor flag is
#: the servo's own verdict and the frozen-head watch already holds its
#: second, so each is felt at the first tick (the right antenna's standing
#: fault included), once, and once when it clears.
#: BRIEF 745 (3): and `room-sense` -- its bound is already twelve of the
#: room writer's periods, so a bad reading is a room stage that has written
#: nothing for a minute, not a flicker; three 600 s ticks on top of it made
#: 12-03's degrade thirty minutes late.
IMMEDIATE_DEGRADE = frozenset({"sight", "room-sense", "motion", "heat", "motor-fault",
                               "head-follow"})


# ----------------------------------------------------------------- durations


def coarse(seconds: float) -> str:
    """Rule 93's `_coarse`: the duration a beat is allowed to claim.

    Under 90 s is "under a minute"; under an hour rounds to five minutes;
    under a day to the half hour; beyond that to the half day. A beat never
    speaks a precision it did not measure.
    """
    seconds = max(0.0, seconds)
    if seconds < 90:
        return "under a minute"
    if seconds < 3600:
        minutes = max(5, int(round(seconds / 300.0)) * 5)
        return f"{minutes} minutes"
    if seconds < 86400:
        halves = max(1, int(round(seconds / 1800.0)))
        hours, half = divmod(halves, 2)
        if hours == 0:
            return "half an hour"
        if half:
            return f"{hours} and a half hours"
        return "an hour" if hours == 1 else f"{hours} hours"
    halves = max(1, int(round(seconds / 43200.0)))
    days, half = divmod(halves, 2)
    if days == 0:
        return "half a day"
    if half:
        return f"{days} and a half days"
    return "a day" if days == 1 else f"{days} days"


#: Rule 93's templates. The extraction records the *shape* (per vital, per
#: kind, with `_coarse` durations and a durationless spanning form) and the
#: spec's constraint -- "every template must be TRUE under its exact trigger as
#: a claim about the SELF" -- but not the source's strings, so these are
#: written to that constraint and recorded as a difference in
#: `docs/results/14-mind-slice-1.md`. Each is a claim about the self that is
#: true exactly when its trigger fired, and no more.
BEAT_TEMPLATES: dict[str, dict[str, str]] = {
    "sight": {
        "degraded": "I can't see — the camera has been dark for {dur}.",
        "recovered": "I can see again, after {dur} in the dark.",
        "spanning": "I can see again.",
    },
    "room-sense": {
        #: BRIEF 745 (3): `{reason}` names the missing stage and how long
        #: (`vitals.room_unwritten_reason`); before it the line said "nothing
        #: has come in for under a minute" at 12-03 00:22, thirty minutes in.
        "degraded": "I've lost track of the room ({reason}), {dur} now.",
        "recovered": "I have the room back, after {dur} without it.",
        "spanning": "I have the room back.",
    },
    "mind": {
        "degraded": "Part of my thinking is offline ({reason}), {dur} now.",
        "recovered": "My thinking is all here again, after {dur}.",
        "spanning": "My thinking is all here again.",
    },
    "memory-pressure": {
        "degraded": "I'm running tight on memory — {dur} of it.",
        "recovered": "I have room to think again, after {dur}.",
        "spanning": "I have room to think again.",
    },
    "disk": {
        #: BRIEF 661b: `{reason}` names WHICH box is full (`vitals.read_disk`,
        #: `vitals.read_voice_disk`); a bare bad reading reads as before.
        "degraded": "{reason} — {dur} now.",
        "recovered": "I have somewhere to put things again, after {dur}.",
        "spanning": "I have somewhere to put things again.",
    },
    #: BRIEF 656: a fact about itself in its own words, never a request for
    #: service; `{reason}` is the body's (`vitals.motion_reason`).
    "motion": {
        "degraded": "Something is wrong in how I move ({reason}), {dur} now.",
        "recovered": "I'm moving properly again, after {dur}.",
        "spanning": "I'm moving properly again.",
    },
    #: BRIEF 655: the joint named in `{reason}` (`vitals.read_heat` & co.).
    "heat": {
        "degraded": "I'm running hot: {reason}, {dur} now.",
        "recovered": "My motors have cooled, after {dur}.",
        "spanning": "My motors have cooled.",
    },
    "motor-fault": {
        "degraded": "A motor of mine reports a fault ({reason}), {dur} now.",
        "recovered": "My motors report no fault again, after {dur}.",
        "spanning": "My motors report no fault again.",
    },
    "head-follow": {
        "degraded": "My head is not going where I send it ({reason}), {dur} now.",
        "recovered": "My head follows what I send it again, after {dur}.",
        "spanning": "My head follows what I send it again.",
    },
}


#: BRIEF 661b: what a reading with no reason of its own says, per vital.
DEFAULT_REASON: dict[str, str] = {"disk": "I'm nearly out of room to keep things",
                                  "room-sense": "nothing has come in"}


def beat_text(vital: str, kind: str, *, duration: float | None, reason: str = "") -> str:
    """Rule 93: the sentence for this vital and kind, durationless when spanning."""
    templates = BEAT_TEMPLATES.get(vital, BEAT_TEMPLATES["mind"])
    if kind == "recovered" and duration is None:
        return templates["spanning"]
    template = templates[kind]
    return template.format(dur=coarse(duration or 0.0),
                           reason=reason or DEFAULT_REASON.get(vital, "unreachable"))


# ------------------------------------------------------------------- intent


@dataclass(frozen=True)
class Intent:
    """Rule 84's verdict: is the camera effectively on, and did we override?"""

    effective_on: bool
    anchor_ts: float | None
    override: bool = False
    stale: bool = False


def effective_intent(
    row: Mapping[str, Any] | None, seen: Mapping[str, Any] | None, now: float
) -> Intent:
    """Rule 84, `soma.py:167-198`.

    No row or an unparseable one reads **on**: an absent console is not a
    power-down. An `off` older than `INTENT_OFF_MAX_S` reads on with an
    override, and the override is remembered as `intended: on` so a later stale
    tick cannot re-anchor -- "A-F9: a per-tick re-anchor pins EFF_DARK at ~0
    forever = the silent-blindness class this feature exists to kill".

    `anchor_ts` advances **only** on an observed entry into effective-on: a
    previous `intended` that was not `on`, or no anchor at all.
    """
    prev = dict(seen or {})
    prev_intended = str(prev.get("intended") or "")
    anchor = epoch(prev.get("anchor_ts"))

    intended = str((row or {}).get("intended") or "").strip().lower()
    stamped = epoch((row or {}).get("ts")) if isinstance(row, Mapping) else None
    override = False
    stale = False

    if intended not in {"on", "off"}:
        effective = "on"
    elif intended == "off":
        if stamped is None:
            stale = True
            effective = "off"
        elif now - stamped > INTENT_OFF_MAX_S:
            effective = "on"
            override = True
        else:
            effective = "off"
    else:
        effective = "on"

    if effective == "on":
        if prev_intended != "on" or anchor is None:
            anchor = now
        return Intent(True, anchor, override=override, stale=stale)
    return Intent(False, anchor, override=False, stale=stale)


# ------------------------------------------------------------------ machine


def fresh_vital(now: float) -> dict[str, Any]:
    return {
        "status": "unknown",
        "reason": "",
        "value": None,
        "since_ts": now,
        "streak_bad": 0,
        "streak_good": 0,
        "last_beat": None,
        "owed_degrade_ts": None,
        "pending": None,
        "line": None,
    }


def hysteresis(vital: str, prev_status: str, reading: Reading, row: dict[str, Any]) -> str:
    """Rule 80, `soma.py:314-341`. Returns the new status; mutates the streaks.

    "unknown never advances streak_good": an unknown reading zeroes both
    streaks and holds the vital at unknown, which is what lets a reader that
    cannot see be honest instead of alarming.
    """
    if reading.status == "off":
        row["streak_bad"] = 0
        row["streak_good"] = 0
        return "off"
    if prev_status == "off":
        prev_status = "unknown"  # an off status re-evaluates from unknown
    if reading.status == "unknown":
        row["streak_bad"] = 0
        row["streak_good"] = 0
        return "unknown"
    if reading.status == "bad":
        row["streak_good"] = 0
        row["streak_bad"] = as_int(row.get("streak_bad")) + 1
        if vital in IMMEDIATE_DEGRADE or row["streak_bad"] >= BAD_TICKS:
            return "degraded"
        return prev_status
    row["streak_bad"] = 0
    row["streak_good"] = as_int(row.get("streak_good")) + 1
    if row["streak_good"] >= GOOD_TICKS:
        return "ok"
    return prev_status


@dataclass(frozen=True)
class Transition:
    """Rule 86: what changed, and whether the recovery can claim a duration."""

    kind: str  # "degraded" | "recovered"
    since_ts: float
    duration: float | None


def transition_of(
    prev_status: str, status: str, row: Mapping[str, Any], now: float
) -> Transition | None:
    """Rule 86, `soma.py:344-354`."""
    if status == "degraded" and prev_status != "degraded":
        return Transition("degraded", now, None)
    if status == "ok" and prev_status == "degraded":
        since = as_float(row.get("since_ts"), now)
        return Transition("recovered", now, max(0.0, now - since))
    if status == "ok" and prev_status == "unknown":
        last = row.get("last_beat") or {}
        if str(last.get("kind")) == "degraded":
            return Transition("recovered", now, None)  # durationless: the gap is not an outage
    return None


def rebound_pressure(row: Mapping[str, Any], now: float) -> float:
    """BRIEF 486: what the last RECOVERY beat leaves on a degrade beat. PURE."""
    last = row.get("last_beat") or {}
    if str(last.get("kind") or "") != "recovered":
        return 0.0
    return pressure(as_float(last.get("ts"), 0.0), now=now, weight=REBOUND_W,
                    half_life=REBOUND_HL_S)


def degrade_want(row: Mapping[str, Any], now: float) -> float:
    """BRIEF 486: a degrade's want: `DEGRADE_WANT`, plus one per
    `REBOUND_SUSTAIN_S` it has been held owed. PURE."""
    owed = row.get("owed_degrade_ts")
    held = max(0.0, now - as_float(owed, now)) if owed is not None else 0.0
    return DEGRADE_WANT + held / REBOUND_SUSTAIN_S


def admit(
    row: dict[str, Any], transition: Transition, now: float, *, vital: str, reason: str
) -> dict[str, Any] | None:
    """Rule 92, `soma.py:444-471`: the pipeline every non-parked beat goes through.

    A degrade with a degraded `last_beat` is a duplicate and is dropped. A
    degrade inside `REBOUND_S` of a *recovery* beat sets `owed_degrade_ts`
    once and admits nothing. A recovery clears owed and admits only when the
    last beat was a degrade -- "the suppressed degrade was never felt -> no
    recovery beat" -- which is the arc symmetry the whole machine turns on.
    """
    last = row.get("last_beat") or {}
    last_kind = str(last.get("kind") or "")

    if transition.kind == "degraded":
        if last_kind == "degraded":
            return None
        if last_kind == "recovered" and rebound_pressure(row, now) > degrade_want(row, now):
            if row.get("owed_degrade_ts") is None:
                row["owed_degrade_ts"] = now
            return None
        row["last_beat"] = {"ts": now, "kind": "degraded"}
        row["owed_degrade_ts"] = None
        return {
            "kind": "degraded",
            "text": beat_text(vital, "degraded", duration=0.0, reason=reason),
        }

    row["owed_degrade_ts"] = None
    if last_kind != "degraded":
        return None
    row["last_beat"] = {"ts": now, "kind": "recovered"}
    return {
        "kind": "recovered",
        "text": beat_text(vital, "recovered", duration=transition.duration, reason=reason),
    }


def owed_expired(row: Mapping[str, Any], status: str, now: float) -> bool:
    """Rule 82: the owed re-arm fires from the recovery beat (BRIEF 486: when its
    pressure falls under the owed degrade's want; was `last_beat.ts + REBOUND_S`).

    "NOT from suppression time (which would silence a fault up to 2xREBOUND)",
    and only while the vital is still confirmed degraded after a *recovered*
    beat. One shot.
    """
    if row.get("owed_degrade_ts") is None or status != "degraded":
        return False
    last = row.get("last_beat") or {}
    if str(last.get("kind")) != "recovered":
        return False
    #: BRIEF 486: when the recovery's pressure falls under the owed want.
    return rebound_pressure(row, now) <= degrade_want(row, now)


def park(row: dict[str, Any], transition: Transition, now: float) -> None:
    """Rule 89, `soma.py:385-400`: quiet-hours parking, the NORMATIVE table.

    A degrade parks as `{degraded, since_ts}`. A recovery clears owed
    *unconditionally*, cancels a parked degrade that was never felt, and parks
    itself only if the last beat was a degrade. Owed expiry is not evaluated
    at all while quiet.
    """
    if transition.kind == "degraded":
        row["pending"] = {"kind": "degraded", "since_ts": transition.since_ts}
        return
    row["owed_degrade_ts"] = None
    pending = row.get("pending") or {}
    if str(pending.get("kind")) == "degraded":
        row["pending"] = None  # a never-felt degrade needs no recovery
        return
    last = row.get("last_beat") or {}
    if str(last.get("kind")) == "degraded":
        row["pending"] = {"kind": "recovered", "since_ts": as_float(row.get("since_ts"), now)}


def drain(
    row: dict[str, Any], status: str, now: float, *, vital: str, reason: str
) -> dict[str, Any] | None:
    """Rule 91, `soma.py:403-427`: what a parked beat is worth when quiet ends."""
    pending = row.get("pending")
    if not pending:
        return None
    if status == "unknown":
        return None  # hold: an unknown vital cannot confirm or deny the park
    kind = str(pending.get("kind") or "")
    if status == "off":
        row["pending"] = None
        return None
    row["pending"] = None
    if kind == "degraded" and status == "degraded":
        return admit(
            row,
            Transition("degraded", as_float(pending.get("since_ts"), now), None),
            now,
            vital=vital,
            reason=reason,
        )
    if kind == "recovered" and status == "ok":
        return admit(row, Transition("recovered", now, None), now, vital=vital, reason=reason)
    return None  # mismatch: cancel


# ------------------------------------------------------------------- inputs


@dataclass
class SomaInputs:
    """The nine readings, plus what quiet hours and admission need."""

    readings: dict[str, Reading]
    quiet: bool = False
    admit_beats: bool = False  # `soma_enabled`; the mind loop passes True (653)


def read_inputs(
    store: StoreLike,
    now: float,
    *,
    state: Mapping[str, Any] | None = None,
    probe: Callable[[], Reading] | None = None,
    tz: str = DEFAULT_TZ,
    admit_beats: bool = False,
    hold: bool = False,
    body: Mapping[str, Any] | None = None,
    voice_disk: Reading | None = None,
) -> tuple[SomaInputs, Intent, float | None]:
    """Run the nine readers once. Returns the inputs, the intent and the dark clock.

    BRIEF 661b: `voice_disk` is the speech box's root as the brain read it
    (`vitals.read_voice_disk`); given, the disk vital is both roots
    (`vitals.combine_disks`); None (no voice box wired) is the brain's alone.
    """
    state = state or {}
    room = read_room(store)
    intent = effective_intent(read_state(store, INTENT_STATE), state.get("intent_seen"), now)

    dark_since = epoch(state.get("sight_dark_since"))
    camera_ok = (room or {}).get("camera_ok") if isinstance(room, dict) else None
    if camera_ok is True:
        dark_since = None
    elif isinstance(room, dict) and dark_since is None:
        dark_since = now

    readings = {
        "sight": read_sight(
            room,
            now,
            effective_on=intent.effective_on,
            anchor_ts=intent.anchor_ts,
            dark_since=dark_since,
        ),
        "room-sense": read_room_sense(room, perception_heartbeat(store, now), now,
                                      stages=read_stages(store)),
        "mind": (probe or _default_probe)(),
        "memory-pressure": read_memory(),
        "disk": (read_disk() if voice_disk is None
                 else combine_disks(read_disk(), voice_disk)),
        #: BRIEF 656: the body's status frame as the brain holds it.
        "motion": read_motion(body, now),
        #: BRIEF 655: the same frame's motor flags and frozen-head watch.
        "heat": read_heat(body, now),
        "motor-fault": read_motor_fault(body, now),
        "head-follow": read_head_follow(body, now),
    }
    return (
        #: BRIEF 653: mute and rest hold a beat over as quiet hours do.
        SomaInputs(readings=readings, quiet=quiet_hours(now, tz=tz) or bool(hold),
                   admit_beats=admit_beats),
        intent,
        dark_since,
    )


_default_probe = MindProbe()


def room_sense_overdue(store: StoreLike, now: float) -> bool:
    """BRIEF 745 (3): the room row is past its bound and room-sense has not
    yet degraded -- the brain arms a soma tick now rather than waiting up to
    600 s for the cadence. Never raises."""
    try:
        if not room_unknown(read_room(store), now):
            return False  # fresh, or no row at all (`unknown`, not a stage gone quiet)
        state = read_state(store, STATE) or {}
        row = (state.get("vitals") or {}).get("room-sense") or {}
        return str(row.get("status") or "") != "degraded"
    except Exception:  # noqa: BLE001 - a reading never costs the caller
        log.warning("soma: room-sense overdue check failed", exc_info=True)
        return False


# --------------------------------------------------------------------- tick


def tick(
    store: StoreLike,
    now: float,
    *,
    inputs: SomaInputs | None = None,
    intent: Intent | None = None,
    dark_since: float | None = None,
    tz: str = DEFAULT_TZ,
    admit_beats: bool = False,
    hold: bool = False,
    body: Mapping[str, Any] | None = None,
    probe: Callable[[], Reading] | None = None,
    voice_disk: Reading | None = None,
) -> dict[str, Any]:
    """One soma tick. Cadence: every 10 min (`jobs.yaml:41`, doc preamble).

    Rule 95's outer guard is not repeated here: "never traceback-spam stderr
    (the 6.2GB lesson)" is the scheduler's crash isolation in the rewrite (port
    note), and `brain.scheduler` already owns it.
    """
    state = read_state(store, STATE) or {
        "version": STATE_VERSION,
        "updated": now,
        "last_tick_ts": None,
        "intent_seen": {},
        "vitals": {},
    }
    if inputs is None:
        inputs, intent, dark_since = read_inputs(
            store, now, state=state, tz=tz, admit_beats=admit_beats, hold=hold,
            body=body, probe=probe, voice_disk=voice_disk,
        )
    if intent is None:
        intent = effective_intent(read_state(store, INTENT_STATE), state.get("intent_seen"), now)

    vitals: dict[str, Any] = {
        name: dict(state.get("vitals", {}).get(name) or fresh_vital(now)) for name in VITALS
    }

    # Rule 81: the anesthesia reset. `last_beat` and `intent_seen` survive it.
    last_tick = epoch(state.get("last_tick_ts"))
    if last_tick is not None and now - last_tick > TICK_GAP_MAX_S:
        for row in vitals.values():
            row.update(
                status="unknown",
                reason="",
                value=None,
                since_ts=now,
                streak_bad=0,
                streak_good=0,
                owed_degrade_ts=None,
                pending=None,
                line=None,
            )

    beats: list[dict[str, Any]] = []
    for name in VITALS:
        row = vitals[name]
        reading = inputs.readings.get(name, Reading("unknown"))
        prev_status = str(row.get("status") or "unknown")
        status = hysteresis(name, prev_status, reading, row)
        row["reason"] = reading.reason
        row["value"] = reading.value

        # Rule 87: `since_ts` advances only when leaving ok or off for a
        # non-ok status. The ok re-anchor happens after a recovery renders.
        if status != prev_status and prev_status in {"ok", "off"} and status != "ok":
            row["since_ts"] = now

        if status == "off":  # rule 88
            row.update(
                owed_degrade_ts=None,
                pending=None,
                streak_bad=0,
                streak_good=0,
                last_beat=None,
                line=None,
                status=status,
            )
            continue

        transition = transition_of(prev_status, status, row, now)
        beat: dict[str, Any] | None = None
        if inputs.quiet:
            if transition is not None:
                park(row, transition, now)
        else:
            # Rule 90: drain, transition or owed expiry -- mutually exclusive,
            # at most one beat per vital per tick.
            beat = drain(row, status, now, vital=name, reason=row["reason"])
            if beat is None and transition is not None:
                beat = admit(row, transition, now, vital=name, reason=row["reason"])
            if beat is None and owed_expired(row, status, now):
                row["owed_degrade_ts"] = None
                row["last_beat"] = {"ts": now, "kind": "degraded"}
                beat = {
                    "kind": "degraded",
                    "text": beat_text(
                        name,
                        "degraded",
                        duration=now - as_float(row.get("since_ts"), now),
                        reason=row["reason"],
                    ),
                }

        row["status"] = status
        if beat is not None and beat["kind"] == "recovered":
            row["since_ts"] = now  # rule 87: after the beat renders, not before
        # Rule 94: the Body line exists iff the vital is degraded.
        row["line"] = (
            beat_text(
                name,
                "degraded",
                duration=now - as_float(row.get("since_ts"), now),
                reason=row["reason"],
            )
            if status == "degraded"
            else None
        )
        if beat is not None:
            beats.append({"vital": name, **beat})

    state["vitals"] = vitals
    state["intent_seen"] = {
        "intended": "on" if intent.effective_on else "off",
        "anchor_ts": intent.anchor_ts,
    }
    state["sight_dark_since"] = dark_since
    state["last_tick_ts"] = now
    state["updated"] = now
    state["version"] = STATE_VERSION
    state["line"] = next(
        (vitals[name]["line"] for name in VITALS if vitals[name].get("line")), None
    )
    write_state(store, STATE, state, writer=WRITER)

    for beat in beats:
        #: BRIEF 653: AN ADMITTED BEAT IS A MOMENT, written once with the beat
        #: (the machine yields one beat per transition), and the beat row
        #: names the moment it became.
        moment_id = None
        if inputs.admit_beats:
            from .residents import admit_moment

            moment_id = admit_moment(store, beat["text"], now=now, source=MOMENT_SOURCE,
                                     writer=WRITER)
            beat["moment_id"] = moment_id
        append_ledger(
            store,
            LEDGER_SOURCE,
            {
                "event": "beat",
                "vital": beat["vital"],
                "kind": beat["kind"],
                "text": beat["text"],
                "admitted": bool(inputs.admit_beats),
                "moment_id": moment_id,
                "ts": now,
            },
            writer=WRITER,
        )
    #: BRIEF 745: the tick's own row, whatever it beat (`TICK_EVENT`).
    append_ledger(
        store,
        LEDGER_SOURCE,
        {
            "event": TICK_EVENT,
            "ts": now,
            "quiet": bool(inputs.quiet),
            TICK_VITALS: {
                name: {
                    TICK_READING: inputs.readings.get(name, Reading("unknown")).status,
                    "reason": vitals[name].get("reason"),
                    "value": vitals[name].get("value"),
                    "status": vitals[name].get("status"),
                    TICK_BAD: as_int(vitals[name].get("streak_bad")),
                    TICK_GOOD: as_int(vitals[name].get("streak_good")),
                    "pending": (vitals[name].get("pending") or {}).get("kind"),
                }
                for name in VITALS
            },
            "beats": [b["vital"] for b in beats],
        },
        writer=WRITER,
    )
    state["beats"] = beats  # returned, not persisted
    return state


def body_lines(state: Mapping[str, Any] | None, now: float) -> list[str]:
    """Rule 83 + rule 94: what the Self block may print, in rule 72's order.

    Empty when the row is older than `SOMA_STALE_S` -- the consumer-side
    freshness gate, one constant rather than the source's two.
    """
    if not state:
        return []
    updated = as_float(state.get("updated"), 0.0)
    if now - updated > SOMA_STALE_S:
        return []
    vitals = state.get("vitals") or {}
    return [line for name in VITALS if (line := (vitals.get(name) or {}).get("line"))]


# Soma has no nightly half and never will: `docs/rules/mind-affect.md` section 2
# gives it one cadence, `soma.py tick` every 10 min (`jobs.yaml:40-44`), and no
# becoming integrator. The task 15 stub that stood here promised a nightly the
# rules do not describe, so task 20 Part B.1 removed it rather than inventing
# one. A uniform shape is not worth a function that must always raise.
