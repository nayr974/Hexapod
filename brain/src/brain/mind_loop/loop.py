"""The loop: the scheduler jobs, and the object that holds them together.

`REWRITE-PLAN.md` 6.4: "The inner-voice daemon becomes a scheduler job at 10 s
with a brief-key dedupe ... The 3,000-line orchestrator splits into brief,
appraise, route, effects, deliver." This module is the split's seam -- ten job
handlers over the five modules beside it -- and nothing else.

**The job table**, with the cadence each rule gives and who owns it:

| job | cadence | quiet | the rule |
|---|---|---|---|
| `mind_mood` | 900 s | no | mind-affect preamble, `jobs.yaml:35` |
| `mind_soma` | 600 s | no | mind-affect preamble, `jobs.yaml:41` |
| `mind_drives` | 600 s | no | rule 97 + `IV:1731-1792` (the need lane's input) |
| `mind_taste` | `*/15 6-22 * * *` | no | `jobs.yaml:53`; 300: knob |
| `mind_rhythm` | 60 s | yes | 1.2, "Rhythm comparator, <=1/min" |
| `mind_route` | 10 s | yes | 1.1, the alone branch "decays pressure" |
| `mind_appraise` | 10 s | yes | 1.1, `TICK_INTERVAL_S` 10 s |
| `mind_residents` | 10 s | yes | 1.2, "every spin" x4 |
| `mind_propose` | armed | yes | 5.3, armed by an `act` verdict |
| `mind_deliver` | armed | yes | 5.5, armed by the idle push |
| `mind_presence` | 10 s | yes | task 31 B.6, perception's wakes off the ledger |

`quiet` is `JobSpec.quiet` (task 12 Part D): the `jobs` row is kept, the
`ledger` history is not. The four 10-60 s jobs would otherwise write about
26,000 scheduler rows a day into a table the contract never prunes (rule 2),
carrying nothing the `jobs` row does not already say. What the *mind* records
per tick is a different thing and is written regardless: `source = "appraiser"`
per appraisal, `source = "route"` per decision.

**The two armed jobs.** `mind_propose` and `mind_deliver` have no schedule of
their own; `Scheduler.schedule_in` arms them for now, which is how task 12 Part
D made a variable interval expressible. They exist as jobs rather than as
inline work because both are a whole turn through the `RunEngine` -- up to
`WAKE_TIMEOUT_S` (180 s) -- and a 10 s job that awaited one would hold its own
slot for three minutes, one-instance, and stop appraising.

**One lock.** Every handler mutates the mind's `state` rows, the scheduler runs
each job as its own task, and `Store` writes are single statements with no
transaction across an await -- so a read-modify-write of `mind.route` in the
appraise job could interleave with the route job's decay. `self._lock` is held
across each handler's store phases and released across every model call and
every awaited turn, so the 10 s jobs are never blocked behind a 10 s model call.
BRIEF 580: `tick_taste` broke this (its whole verdict scan ran under the lock)
and the quarter's other jobs timed out queued on it; the lock is now a
`job_meter.MeteredLock`, so a job queued on it is not charged for the wait.

**The knob.** `BRAIN_MIND_LOOP` gates the whole of this -- the six engine ticks
as well as the five inner-voice jobs -- because a half-built tree that
registers a job with a missing handler records an error row every ten seconds.
Its code default is in `MindConfig.enabled`.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    append_ledger,
    as_float,
    iso,
    read_state,
    write_state,
)

#: BRIEF 859: the backstop for his asks (`tick_residents`).
from mind import asked as asked_engine

#: TASK 324: for `ENABLED_ENV` and `ENABLED_DEFAULT`. The knob's name and its
#: default have one owner and this is the import that keeps it that way.
from mind import goals as goals_engine
from mind import mood as mood_engine
from mind import motive_gains as motive_gains_engine
from mind import rhythm as rhythm_engine
from mind import route as route_engine
from mind import seen_activity as seen_activity_engine
from mind import soma as soma_engine
from mind import taste as taste_engine

from .. import job_meter
from ..scheduler.hold import SpeechHold
from ..scheduler.jobs import JobSpec
from ..store import holders as _holders
from ..turn import gates as gates_mod
from . import brief as brief_mod
from . import deliver, freshness, presence, residents, route_effects, taste_verdict
from .appraise import AppraiserConfig, appraise, load_prompt, unreachable

log = logging.getLogger("brain.mind_loop")

WRITER = "brain.mind_loop"

MOOD_JOB = "mind_mood"
SOMA_JOB = "mind_soma"
#: BRIEF 661b: the speech box's `/health` read's bound, the `mind` vital's own
#: (`mind.vitals.ENGINE_PROBE_TIMEOUT_S`, the console's per-engine probe).
VOICE_DISK_TIMEOUT_S = 1.5
DRIVES_JOB = "mind_drives"
TASTE_JOB = "mind_taste"
#: BRIEF 759 (b): the share of `mind_taste`'s cap the scan may spend asking.
#: gx10-1, three days to 12-03: 185 runs timed out at the 60 s cap inside a
#: verdict call, and a cancelled scan writes nothing (580), so 6,534 answered
#: calls kept 102 verdicts and the next fire asked the same lines again. The
#: scan stops asking here and writes what it judged; the rest is next fire's.
TASTE_SCAN_SHARE = 0.6
#: The scan's time when no scheduler names the cap (a test, a hand call).
TASTE_SCAN_S = 36.0
RHYTHM_JOB = "mind_rhythm"
ROUTE_JOB = "mind_route"
APPRAISE_JOB = "mind_appraise"
RESIDENTS_JOB = "mind_residents"
PROPOSE_JOB = "mind_propose"
DELIVER_JOB = "mind_deliver"
#: Task 31 Part B.6: perception's wakes, read off the `ledger` and submitted as
#: `trigger="presence"` turns. `brain/mind_loop/presence.py`.
PRESENCE_JOB = "mind_presence"
#: TASK 137 E1. The agenda's collect: ask the five faculties for their items,
#: sweep what expired, save. **Behind `BRAIN_SOCIAL_SPEECH`**, ruled 2026-10-03:
#: storage with no reader is exactly the fault this task FOUND in becoming's
#: `intentions` field -- written nightly for weeks with nothing consuming it -- so
#: the agenda does not ship as dead storage.
AGENDA_JOB = "mind_agenda"
#: TASK 138 E3. The scene interpretation, behind `BRAIN_SOCIAL_INTERPRET`. 300 s,
#: which is UNDER its own hourly cap of 6 on purpose: the cap is a backstop measured
#: by query over the rows, and a cadence at exactly the cap would make the schedule
#: the limit instead -- a job that fires twelve times and is refused six is a job
#: whose row census says how often the backstop decided, which is the measure the
#: arming wants. Nothing is wasted: a refused call is a `state` read and a row.
INTERPRET_JOB = "social_interpret"
INTERPRET_S = 300
#: TEN MINUTES. The shortest shelf life on the agenda is a carried proposal's
#: 1,800 s (`mind/agenda.py`'s `SHELF_LIFE_S`), so every item is seen at least
#: twice before it can expire, and nothing here is urgent: an item is a thing the
#: robot means to raise when a moment comes, not a thing to raise now. It costs
#: five `state` reads and one write, with no model call anywhere in it.
AGENDA_S = 600

#: **WHOSE TICK WRITES EACH `/health.mind` FIELD THAT COMES OUT OF A `state`
#: ROW. TASK 217.** A field whose only writers sit inside a job this process
#: SUPERSEDED cannot be written again, so its last value stands on the surface
#: for ever: `last_tick` read `{'at': '2026-10-12T22:39:50.492Z', 'state':
#: 'absent'}` on a four-minute-old child while the mind had demonstrably run
#: that morning, and a reader diagnosing a quiet robot concludes the mind is
#: dead. `personality.md` section 11: a surface that asserts something false
#: about right now is worse than one that is silent.
#:
#: THE FIELD GOES WITH ITS JOB (the planning session's ruling, 2026-10-17);
#: nothing is renamed to keep a frozen value on the surface. `jobs.superseded`
#: one block down names the job, so the absence has its reason beside it on the
#: same surface -- which is why no replacement key is added here.
#:
#: **DATA AND NOT THREE BRANCHES**, so the publisher and
#: `tests/rules/test_health_has_no_fossils.py` read one owner: the test walks
#: the rows `health()` reads, finds each row's writers by following the calls,
#: and asserts that any row whose writers lie entirely inside
#: `superseded_jobs()` appears HERE. A branch buried in a ninety-line dict
#: literal is a thing the test would have to go looking for.
#:
#: The census behind the three entries (results 217 section 2), each writer
#: found by following the calls and not by a grep in one file:
#:   `mind.loop`      <- `_write_loop_state`, 4 sites, ALL in `tick_appraise`
#:   `mind.appraisal` <- `route_effects.record_appraisal`, 2 sites, ALL in
#:                       `tick_appraise` (:700, :737)
#:   the spool        <- `deliver.spool`, 1 site, in `run_propose`; CLEARED by
#:                       live paths, so `pending` cannot be stale -- it is
#:                       permanently `{}`, which asserts "the proposer has
#:                       nothing pending" where the truth is "there is no
#:                       proposer". It goes with `mind_propose`.
FIELD_JOB: dict[str, str] = {
    "last_tick": APPRAISE_JOB,
    "last_appraisal": APPRAISE_JOB,
    "proposals.pending": PROPOSE_JOB,
}

#: `IV:83`: `TICK_INTERVAL_S`, 10 s, "the tick floor was a model-speed bound".
#: **SHARED BY `ROUTE_JOB`, `APPRAISE_JOB` AND `RESIDENTS_JOB`, AND BY NOTHING
#: ELSE FROM TASK 143 ITEM 2.** `PRESENCE_JOB` used to read it too and now has
#: `PRESENCE_S` below; this constant is deliberately NOT retuned, because the
#: three jobs that keep it are each a model call or a store sweep whose cadence
#: was chosen against a model-speed bound, and a greeting's delivery latency is
#: not a reason to move theirs.
TICK_S = 10

#: **318: THE ACTIVITY PICKER'S OWN TICK**, behind `BRAIN_MIND_ACTIVITIES`.
#: `TICK_S` -- the cadence `mind_route`, `mind_appraise` and `mind_presence`
#: already run at -- because 4.4's one timing requirement is that an activity
#: stops "within one tick of a conversation opening", and that tick is this
#: one. The cap is Roon's own: a tick that stops music and starts it elsewhere
#: makes at most six calls through the tool registry at `roon.NOW_TIMEOUT_S`
#: (30 s), and a cap below that would cancel the handler mid-play and lose the
#: row that says what it played.
#:
#: **THE READING PASS IS NOT IN THAT SUM, AND THAT IS WHY THE CAP CAN BE SMALL
#: ENOUGH TO MEAN ANYTHING.** `activities._read` starts the inner life's pass
#: as a task and does not await it: a 300 s model call inside a one-instance
#: 10 s job could not stop an activity "within one tick of a conversation
#: opening", which is 4.4's one timing requirement. See `_read`.
ACTIVITIES_JOB = "mind_activities"
ACTIVITIES_S = TICK_S
ACTIVITIES_WALL_CAP_S = 200

#: TASK 143 ITEM 2: THE WAKE CONSUMER'S OWN PERIOD, and the reason it is not
#: `TICK_S`.
#:
#: WHAT IT COST. The arrival greeting of 2026-10-05 06:16 was 16.5 s from the
#: `body.sfx` ack tone to the robot's voice, and SIX of those seconds were this
#: poll: `wake arrival:Ryan` landed at 06:16:25.268Z and `wake_delivered` +
#: `turn_admitted` at 06:16:31.249/06:16:31.252Z, +5.98 s, with the `jobs` row
#: reading `every 10s`. At a 10 s period the mean wait on a wake is 5 s and the
#: worst is 10 s, and NONE of it is work: the tick does a `state` read and one
#: `ledger` query past a cursor and finds nothing on every spin of a quiet room.
#:
#: WHY 1 s. The quantity this job owes is the delay between the robot SEEING
#: someone and speaking to them, and a second is the bound at which that delay
#: stops being the dominant term in the greeting (mean 0.5 s, worst 1.0 s). It
#: is not shorter because `every_s` is an integer (`scheduler/jobs.py:63`) and 1
#: is its floor, and because nothing downstream can use a finer grain: the wake
#: itself is written by perception's own tick.
#:
#: WHAT IT COSTS, STATED. Two store reads per tick instead of per ten --
#: `presence.cursor`, a `state` get, and `presence.read_undelivered`, a bounded
#: `ledger` query past the cursor id -- so about 172,800 reads a day against
#: 17,280, both off the event loop in `asyncio.to_thread` and both on a local
#: sqlite file. They are taken under the mind loop's shared `self._lock`, which
#: is why the period buys latency on the wake and not on anything else: the lock
#: is held across the two reads only, and the submit that may follow is outside
#: it. No model call, no network, no row on a tick that finds nothing (the job is
#: `quiet=True`).
PRESENCE_S = 1
#: mind-affect preamble: `mood.py tick` every 15 min, `soma.py tick` every
#: 10 min, `taste_verdicts.py run` every 15 min 06:00-23:00.
MOOD_S = 900
SOMA_S = 600
#: BRIEF 745 (3): the least time between two early soma ticks the residents
#: spin arms for one stale room row (one soma tick degrades it at once).
ROOM_SENSE_REARM_S = SOMA_S
DRIVES_S = 600
TASTE_CRON = "*/15 6-22 * * *"
#: `IV:2501-2507`: the rhythm comparator, at most once a minute.
RHYTHM_S = 60

PENDING_STATE = "mind.pending_wake"
LOOP_STATE = "mind.loop"


def _bounded_number(get: Any, name: str, default: float, floor: float,
                    cast: Any) -> float:
    """A numeric knob that refuses a value it cannot use. TASK 258.

    Unset is the default. Unreadable is the default WITH A WARNING, because
    `int("ten")` raising at boot would take the brain down over a knob whose
    whole purpose is optional, and `int(... or 0)` -- the idiom one screen
    down -- would silently make the research budget ZERO TOOL CALLS, which
    looks exactly like a model that chose not to search.

    Below `floor` is also the default with a warning: the research budget
    exists to be LARGER than the voice-adjacent one, and a value under it is
    a typo or a misunderstanding rather than a configuration.
    """
    raw = get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = cast(str(raw).strip())
    except (TypeError, ValueError):
        log.warning("mind: %s=%r is not a number; using %s", name, raw, default)
        return default
    if value < floor:
        log.warning("mind: %s=%s is below the voice-adjacent figure %s; "
                    "using %s", name, value, floor, default)
        return default
    return value


def _research_calls(get: Any) -> int:
    """`BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS`, kept on the config and no longer
    stated. BRIEF 617: nothing stops a run at it -- the engine stops at its own
    `max_tool_iterations` -- so the research frame states that bound
    (`inner_life.research_calls`) and a set knob says so once, here.
    BRIEF 621: the bound is now the engine's PASS bound
    (`engine.MAX_PASS_TOOL_ITERATIONS`, 16), a constant with no variable."""
    from .inner_life import MAX_TOOL_CALLS, MAX_TOOL_CALLS_RESEARCH

    raw = get("BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS")
    if raw is not None and str(raw).strip() != "":
        log.warning("mind: BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS=%s is not a bound the "
                    "engine keeps; the research frame states the engine's own "
                    "pass bound (MAX_PASS_TOOL_ITERATIONS)", raw)
    return int(_bounded_number(get, "BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS",
                               MAX_TOOL_CALLS_RESEARCH, MAX_TOOL_CALLS, int))


def _research_timeout_s(get: Any) -> float:
    from .inner_life import PASS_TIMEOUT_RESEARCH_S, PASS_TIMEOUT_S

    return float(_bounded_number(get, "BRAIN_MIND_INNER_LIFE_RESEARCH_TIMEOUT_S",
                                 PASS_TIMEOUT_RESEARCH_S, PASS_TIMEOUT_S, float))


@dataclass
class MindConfig:
    """`BRAIN_MIND_*`. Every field has a working default."""

    #: `BRAIN_MIND_LOOP`. Off, nothing below is registered and the brain is
    #: byte-for-byte the pre-slice one. It was built at `False` and flipped to
    #: `True` as the last edit of task 14 Part C, once the ten jobs, the live
    #: appraiser contract check and 143 rules tests were green -- the brief's
    #: own procedure, because a partially built tree that registers a job with
    #: a missing handler writes an error row every ten seconds.
    enabled: bool = True
    session_id: str = "reachy"
    proposer_session: str = deliver.PROPOSER_SESSION
    tz: str = DEFAULT_TZ
    prompts_root: str = "prompts"
    appraiser: AppraiserConfig = field(default_factory=AppraiserConfig)
    #: `IV:69`, `INNER_VOICE_CURIOSITY_CREATE`: code default off.
    curiosity_create: bool = False
    #: The intent extractor's tier. `mind-faculties.md` section 2 maps the
    #: "LAN Qwen path" (predict, canon, the IV faculties) onto Tier B.
    intent_tier: str = "b"
    intent_enabled: bool = True
    #: `taste.tick`'s classifier is a model call the rules put on Tier B at
    #: priority 1. It is not one of Part C's five components, and a dry run
    #: "never advances the cursor", so it is off until the slice that wires
    #: Tier B's consumers.
    taste_verdicts: bool = False
    #: BRIEF 949 (design 3.3 (3)): `BRAIN_MIND_TASTE_AT_CLOSE`, the miner also
    #: runs when an exchange closes (his reply voiced), a call his voice
    #: cancels; the quarter-hour scan stays as the sweep. Needs the miner
    #: (`taste_verdicts`). Default on: it lands whatever the 949 bars say.
    taste_at_close: bool = True
    #: TASK 136 D2: `BRAIN_SOCIAL_MOMENT`, read here as well as in the brain's own
    #: `Config` because THIS object is what `attach` consults and a knob read in
    #: one place and acted on in another is how `BRAIN_PREFIX_BLOCK` came to be
    #: pinned for an engine that had changed (task 55 D). Same name, same
    #: allowlist form, so the two cannot disagree about what the operator set.
    #:
    #: Off by default, which is every box today: with it off `attach` registers
    #: exactly the jobs it registered before task 136.
    social_moment: bool = False
    #: TASK 137 E2's knob, read here as well as in the brain's own `Config` and in
    #: the same ALLOWLIST form, so the two cannot disagree about what the operator
    #: set. Off by default, which is every box today: with it off `attach`
    #: registers exactly the jobs it registered before task 137.
    social_speech: bool = False
    #: TASK 138 E3's own knob. SEPARATE from `social_speech` because the
    #: interpretation job costs Tier B calls WITHOUT speaking and is armed on its own
    #: measure: arming the robot's voice must not start a second model consumer, and
    #: arming a reader of the room must not let it talk.
    social_interpret: bool = False
    #: `BRAIN_MIND_YIELD`, task 14 Part D. `REWRITE-PLAN.md` 6.1's yield rule:
    #: the ambient jobs are held while the robot speaks. **On by default**,
    #: because 6.1 states the rule unconditionally and task 06 measured the
    #: contention it exists for. Off is Part D's `appraiser-on` arm -- the loop
    #: running with no yield -- and nothing else.
    yield_enabled: bool = True
    #: `BRAIN_MIND_PRESENCE_WAKES`, task 31 Part B.6. **Off in code, and it is
    #: meant to be.** With it off, `mind_presence` still runs every tick and
    #: still reads the ledger -- it reports how many undelivered perception
    #: wakes it can see and how old the oldest is -- but it submits no turn, and
    #: it does NOT advance its cursor, so nothing is consumed while it is off.
    #: That is the shape task 31 B.6 asks for: perception is proved to mint a
    #: row (the tick run with delivery disabled), and only then is delivery
    #: armed, deliberately, by someone who means it. Arming is one env line and
    #: the restart the orchestrator already announces -- or, in a test or a
    #: harness that holds the object, `loop.config.presence_wakes = True`.
    #: Rows minted while it was off age past `presence.MAX_AGE_S` and are
    #: consumed without being spoken, so arming never fires a backlog.
    presence_wakes: bool = False
    #: `BRAIN_PRESENCE_CONFIRM`, TASK 133 PART B. **Off here, and the default is
    #: the way back**: with it off this consumer actions a dwell wake exactly as
    #: it did before task 133, which is the robot Ryan heard on 2026-10-04 and
    #: also the only thing a rollback needs to be (one env line, not a revert).
    #:
    #: With it ON, a wake whose kind is `unknown:<pid>:dwell` -- the only wake
    #: that can ask anybody their name -- is submitted only when
    #: `presence.name_ask_allowed` says so, and that rule fails closed on every
    #: unknown. `arrival:<name>` is untouched in both positions: greeting
    #: somebody the robot has already identified needs no confirmation that
    #: somebody is there, and the arrival path was never the fault.
    #:
    #: READ IN `from_env`'S OWN `flag` (the ALLOWLIST: 1/true/yes/on), never
    #: through `app._flag`, which is a denylist -- a new knob read through a
    #: denylist is on for every value an operator could typo.
    presence_confirm: bool = False
    #: `BRAIN_MIND_INNER_LIFE`, TASK 181 (Ryan's decision 71). OFF here and ON
    #: by one env line, in the ALLOWLIST form `flag` below implements (1, true,
    #: yes, on) -- never through `app._flag`, which is a DENYLIST where a typo
    #: turns a knob on. With it off `inner_life.register_jobs` registers
    #: nothing at all and the faculty does not exist in this process, which is
    #: what makes the way back one line.
    #:
    #: A DECLARED FIELD, so `knob_jobs`' reasoning applies: a
    #: `getattr(config, "inner_life", False)` would read False for ever if the
    #: field were renamed, which is the reader-with-no-writer fault wearing a
    #: knob's clothes.
    inner_life: bool = False
    #: BRIEF 457: `BRAIN_MIND_SUBCONSCIOUS`, the noticing faculty. OFF in code;
    #: the publish sets it in gx10-1's brain.env. Off, `subconscious.
    #: register_jobs` registers nothing and no Tier B call is made.
    subconscious: bool = False
    #: **THE RESEARCH BUDGET'S TWO KNOBS** (task 258 step 1, Ryan's ask that
    #: the inner life take its time when nothing is waiting). Both default to
    #: `inner_life`'s own constants, so an unset env is the module's figure
    #: and not a second default disagreeing with it.
    #:
    #: NUMBERS, NOT FLAGS. The brief asked for "the allowlist form", which is
    #: a rule about a BOOLEAN's polarity (`_on` against `_flag`: a typo must
    #: not turn a knob on) and has no meaning for an integer -- corrected in
    #: results 258 §1. The equivalent property for a number is that a value
    #: which cannot be read, or which is lower than the voice-adjacent figure
    #: it is supposed to exceed, falls back to the default and SAYS SO rather
    #: than silently becoming zero and disabling every tool call in the pass.
    inner_life_research_calls: int = 0
    inner_life_research_timeout_s: float = 0.0
    #: `BRAIN_REST_CIRCADIAN`, TASK 212 (Ryan's decision 86, 2026-10-17 00:52Z,
    #: verbatim "I think we should slow them at night"). The ONE night curve --
    #: `mind.common.REST_CIRCADIAN_CURVE`, which the rest scalar's circadian
    #: energy reads through `gates.py` -- divides the stimulation and
    #: connection needs' ramps at each instant when this is on.
    #:
    #: **READ HERE AS WELL AS IN `GateConfig` (`gates.py:442-443`), SAME NAME
    #: AND SAME ALLOWLIST FORM**, which is the precedent `social_moment` above
    #: states and the reason it is safe: the two cannot disagree about what the
    #: operator set, and the alternative -- the mind loop reaching into the
    #: gates' config for a knob - would couple two subsystems to read one env
    #: line. `flag` below IS the allowlist (1/true/yes/on), never `app._flag`,
    #: which is a DENYLIST where a typo turns a knob on.
    #:
    #: **OFF HERE AND THAT IS THE WAY BACK.** Off, `circadian` reaches
    #: `drives.levels` as False and both needs are 201's arithmetic exactly.
    #: It is `=1` in the live brain child on gx10-1 (read 2026-10-17 01:55Z),
    #: so the lever is live there; the restart's step line prints the value it
    #: is actually running with rather than this default.
    rest_circadian: bool = False
    #: **318's TWO KNOBS, BOTH ON BY HIS RULING** (RYAN-DECISIONS 26 answer 4,
    #: "All four activities. Music under RRRobot's rule"). Read in `from_env`'s
    #: own `flag`, which IS the allowlist form (1/true/yes/on) -- never through
    #: `app._flag`, a denylist where a typo turns a knob on.
    #:
    #: **DEFAULT TRUE, which is the opposite of every knob above, and it is his
    #: decision and not a convenience.** The way back is one env line
    #: (`BRAIN_MIND_ACTIVITIES=0`), and with it off `knob_jobs` registers no
    #: activity job at all, nothing writes `state.mind.activity`, and the box is
    #: the pre-318 box.
    #:
    #: `activities_music` is SEPARATE because music reaches into his house: the
    #: robot may watch, read and doze with the transport knob off, and arming
    #: the picker must not be the same act as arming the speakers.
    activities: bool = True
    activities_music: bool = True

    #: **TASK 311: `BRAIN_MIND_EXPECTATION`, AND IT IS ON BY DEFAULT.**
    #: `personality.md` 2.4's pair -- rhythm's ripened deviations and
    #: prediction's fresh surprise -- reaching the inner life (the
    #: `expectation` trigger and its frame line) and the agenda (the sixth
    #: writer, `mind/expectation.py`). ONE knob for both halves, because 2.4
    #: names one behaviour with two consumers and two knobs would let the box
    #: sit in a state the design does not describe.
    #:
    #: ON because the two producers have been ticking with no consumer since
    #: they were written (section 14's row read "both tick; neither reaches a
    #: consumer"), so the knob's whole purpose is the way BACK: off, rhythm
    #: and predict keep writing their rows exactly as they do today and
    #: nothing reads them, which is the pre-311 robot.
    #:
    #: `flag` below IS the allowlist form (1/true/yes/on), never `app._flag`,
    #: which is a DENYLIST where a typo turns a knob on -- `rest_circadian`
    #: above states the rule and the reason.
    expectation: bool = True

    #: **BRIEF 317: `BRAIN_MIND_STORY_RECALL`, ON BY DEFAULT.** The knob that
    #: arms `recall_memory`'s `day` and `week` kinds -- the autobiography
    #: answering on request. It is ACTED ON in `brain/tools/config.py`
    #: (`ToolsConfig.story_recall`, same name, same ALLOWLIST form) and read
    #: HERE so `/health.mind` can say which way it is set in the running
    #: child: CLAUDE.md's evidence rule is that "a knob's state is read from
    #: the running child (`/health`, environ), never a brief or a default",
    #: and a knob taking its code default is ABSENT from the child's environ.
    #: `social_moment` and `rest_circadian` above are the same arrangement and
    #: carry the reason it is safe -- one name, one form, so the two readers
    #: cannot disagree about what the operator set.
    story_recall: bool = True
    #: **TASK 324: `BRAIN_MIND_GOALS`, DEFAULT ON, AND THE NAME HAS ONE OWNER.**
    #: `personality.md` 6.1 reaching its consumers: the nightly faculty at ORDER
    #: 46, the self block's goal line, `mood.focus_goal` (appraisals 43 and 44),
    #: and a SEVENTH agenda writer at origin `goal`, value 6.0.
    #:
    #: The default is `mind.goals.ENABLED_DEFAULT` and the env name is
    #: `mind.goals.ENABLED_ENV`, IMPORTED rather than respelled. The faculty
    #: reads the same knob in its own `register_faculties` -- it has to, because
    #: the registry is assembled in `mind` where this config does not reach --
    #: and `rest_circadian` above states the precedent and the reason: two
    #: readers of ONE name cannot disagree about what the operator set, while
    #: two spellings of one name can.
    #:
    #: ON because every one of those four consumers has been reading an absence
    #: since it was written (section 14's 6.1 row read "NOT BUILT"), so the
    #: knob's purpose is the way BACK: off, nothing registers at 46, nothing
    #: writes `state.mind.goals`, and `becoming.agenda_items` resumes offering
    #: the digest's `intentions` -- the pre-324 robot exactly.
    #:
    #: `flag` below IS the allowlist form (1/true/yes/on), never `app._flag`,
    #: which is a DENYLIST where a typo turns a knob on.
    goals: bool = goals_engine.ENABLED_DEFAULT
    #: **BRIEF 325: `BRAIN_MIND_MOTIVE_GAINS`, DEFAULT ON, AND IT GATES THE
    #: READER.** `personality.md` 3.8's motive gains: a nightly Beta fold per
    #: agenda origin over the `social.outcome` rows, spent on the candidate's
    #: value in `agenda.to_candidate`.
    #:
    #: **OFF MEANS EVERY GAIN READS 1.0 AND THE FACULTY STILL WRITES**, which is
    #: the brief's own choice and its reason is worth keeping here: a READER that
    #: can be turned off is cheaper to trust than a WRITER that can. Off, the
    #: night still folds, the state row still updates and the census still reads
    #: what the robot would act on -- where a withheld writer would leave the
    #: counts un-discounted and the cursor behind, so turning it back on would
    #: fold a month of rows at full weight into a week-long window.
    #:
    #: The default is `mind.motive_gains.ENABLED_DEFAULT` and the env name is
    #: `mind.motive_gains.ENABLED_ENV`, IMPORTED rather than respelled, for
    #: `goals` above's reason: two readers of ONE name cannot disagree about what
    #: the operator set, while two spellings of one name can. `motive_gains.read`
    #: is the other reader; this one exists so `/health.mind` can say which way
    #: it is set in the RUNNING CHILD.
    #:
    #: `flag` below IS the allowlist form (1/true/yes/on), never `app._flag`,
    #: which is a DENYLIST where a typo turns a knob on.
    motive_gains: bool = motive_gains_engine.ENABLED_DEFAULT
    #: **BRIEF 342: `BRAIN_MIND_EYES`, DEFAULT ON** (`personality.md` 4.5,
    #: decision 131; decision 83: triggers and pressure, no doors). The inner
    #: life's pass may carry one Tier B description of the current frame,
    #: through the camera tool's own describe. Off, `_glance` calls nothing at
    #: all and every pass row says `skipped: off`. BRIEF 484 (7): there is no
    #: gap and no cap; `BRAIN_MIND_EYES_MIN_GAP_S` is the half-life of the
    #: looks' pressure (`inner_life.EYES_HL_S`); the day's cap env is gone
    #: (485). A value that will not parse, or is negative, is the default with
    #: a warning.
    eyes: bool = True
    eyes_min_gap_s: float = 1800.0

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> MindConfig:
        import os

        get = (env if env is not None else dict(os.environ)).get

        def flag(name: str, default: bool) -> bool:
            raw = get(name)
            if raw is None or raw == "":
                return default
            return raw.strip().lower() in ("1", "true", "yes", "on")

        return cls(
            enabled=flag("BRAIN_MIND_LOOP", cls.enabled),
            #: `flag` above IS the allowlist form (1/true/yes/on), which is what
            #: `app._on` does -- so this knob reads the same either side.
            social_moment=flag("BRAIN_SOCIAL_MOMENT", False),
            social_speech=flag("BRAIN_SOCIAL_SPEECH", False),
            social_interpret=flag("BRAIN_SOCIAL_INTERPRET", False),
            session_id=get("BRAIN_SESSION_ID", "reachy") or "reachy",
            proposer_session=get("BRAIN_MIND_PROPOSER_SESSION", deliver.PROPOSER_SESSION)
            or deliver.PROPOSER_SESSION,
            prompts_root=get("BRAIN_PROMPTS_ROOT", "prompts") or "prompts",
            appraiser=AppraiserConfig(
                tier=get("BRAIN_MIND_APPRAISER_TIER", "a") or "a",
                priority=int(get("BRAIN_MIND_APPRAISER_PRIORITY", "1") or 1),
                timeout_s=float(get("BRAIN_MIND_APPRAISER_TIMEOUT_S", "10") or 10.0),
                prompts_root=get("BRAIN_PROMPTS_ROOT", "prompts") or "prompts",
            ),
            curiosity_create=flag("BRAIN_MIND_CURIOSITY_CREATE", cls.curiosity_create),
            intent_tier=get("BRAIN_MIND_INTENT_TIER", "b") or "b",
            intent_enabled=flag("BRAIN_MIND_INTENT", cls.intent_enabled),
            taste_verdicts=flag("BRAIN_MIND_TASTE_VERDICTS", cls.taste_verdicts),
            taste_at_close=flag("BRAIN_MIND_TASTE_AT_CLOSE", cls.taste_at_close),
            yield_enabled=flag("BRAIN_MIND_YIELD", cls.yield_enabled),
            presence_wakes=flag("BRAIN_MIND_PRESENCE_WAKES", cls.presence_wakes),
            presence_confirm=flag("BRAIN_PRESENCE_CONFIRM", cls.presence_confirm),
            inner_life=flag("BRAIN_MIND_INNER_LIFE", cls.inner_life),
            subconscious=flag("BRAIN_MIND_SUBCONSCIOUS", cls.subconscious),
            inner_life_research_calls=_research_calls(get),
            inner_life_research_timeout_s=_research_timeout_s(get),
            rest_circadian=flag("BRAIN_REST_CIRCADIAN", cls.rest_circadian),
            activities=flag("BRAIN_MIND_ACTIVITIES", cls.activities),
            activities_music=flag("BRAIN_MIND_ACTIVITIES_MUSIC",
                                  cls.activities_music),
            expectation=flag("BRAIN_MIND_EXPECTATION", cls.expectation),
            story_recall=flag("BRAIN_MIND_STORY_RECALL", cls.story_recall),
            goals=flag(goals_engine.ENABLED_ENV, cls.goals),
            motive_gains=flag(motive_gains_engine.ENABLED_ENV, cls.motive_gains),
            eyes=flag("BRAIN_MIND_EYES", cls.eyes),
            eyes_min_gap_s=float(_bounded_number(
                get, "BRAIN_MIND_EYES_MIN_GAP_S", cls.eyes_min_gap_s, 0.0, float)),
        )


@dataclass
class Counters:
    """What `/health.mind` reports. Process-lifetime, not persisted."""

    ticks: int = 0
    absent: int = 0
    held: int = 0
    deduped: int = 0
    appraised: int = 0
    contract_failures: int = 0
    unreachable: int = 0
    #: Task 14 Part F.6: appraiser calls that were in flight when a person
    #: spoke and were aborted so the turn did not queue behind them. Not
    #: failures: the tick did not happen and the job re-arms at its cadence.
    aborted_for_voice: int = 0
    acts: int = 0
    proposals_made: int = 0
    proposals_delivered: int = 0
    proposals_consumed: int = 0
    proposals_declined: int = 0
    #: TASK 171's FOLLOW-UP (results 171 section 9): proposer and deliver ticks
    #: that did not build a turn because the robot was asleep. `asleep_skips`
    #: and `asleep_reads_failed` are SEPARATE, because "the robot is asleep" and
    #: "nobody could tell" are different facts and a single zero cannot say
    #: which (the fail-open rule: a fail-open path increments something a
    #: census can read, never only a line below ERROR).
    asleep_skips: int = 0
    asleep_reads_failed: int = 0
    #: Task 31 Part B.6, the wake consumer. `presence_seen` counts the
    #: perception rows this process consumed, `presence_woke` the ones that
    #: became a `trigger="presence"` turn, `presence_stale` the ones that were
    #: consumed unspoken because they had aged past `presence.MAX_AGE_S`.
    #:
    #: TASK 35 PART F.5: `presence_scanned` counts the rows the job READ, which
    #: is the number `presence_seen` was silently mistaken for. The consumer sat
    #: wedged at ledger id 34130 from 2026-09-12T19:20:22Z until this part landed
    #: -- 25 hours, 4,756 perception rows behind (`SELECT COUNT(*) FROM ledger
    #: WHERE source='perception' AND id > 34130` -> 4756 at 2026-09-13T21:0xZ;
    #: the brief's "about 12,000" is `... WHERE id > 34130` over every source,
    #: and this consumer reads only `source='perception'`) -- rescanning the
    #: same 50 rows every ten seconds, consuming none, and reporting success on
    #: every spin. Scanned-without-consumed is what that failure looks like from
    #: outside, so the two numbers are counted apart, logged together
    #: (`tick_presence`) and both published on `/health`.
    presence_seen: int = 0
    presence_scanned: int = 0
    presence_woke: int = 0
    presence_stale: int = 0
    #: TASK 210 RULING 1: ticks on which an ARRIVAL row ended sleep, named or
    #: not. `presence_woke`'s sibling and deliberately not the same counter:
    #: that one counts rows that became a SPEAKING turn, and an unnamed arrival
    #: wakes the robot and says nothing, so folding them would make a counter
    #: whose meaning changed under its own name. The pair is also the reading
    #: that answers "did the fix take": `presence_rest_woke` climbing while
    #: `presence_woke` does not is a robot opening its eyes for strangers,
    #: which is exactly what 210 is for.
    presence_rest_woke: int = 0
    #: BRIEF 459: unnamed arrivals that did NOT wake the robot because a named
    #: person was present (`say.known_present`).
    presence_rest_wake_held_named: int = 0
    #: BRIEF 357: arrival wakes consumed UNSPOKEN because a conversation was
    #: already open or opening, or a voice turn was admitted inside the
    #: grace. `/health.mind.presence_wakes.greet_skipped_in_conversation`.
    presence_greet_skipped_in_conversation: int = 0
    #: BRIEF 392: room events stamped on `mind.people` as a sighting.
    presence_sightings: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


class MindLoop:
    """The inner voice as ten scheduler jobs over one store and one engine."""

    def __init__(
        self,
        *,
        store: Any,
        gateway: Any,
        engine: Any = None,
        config: MindConfig | None = None,
        clock: Any = None,
        #: TASK 171's FOLLOW-UP: `() -> bool`, the rest gate's own predicate
        #: (`app.py` passes `lambda: self.gates.rest.asleep`, the same callable
        #: `mood_push` takes). `None` -- every test that does not care, and a
        #: brain built without a gate stack -- reads AWAKE, which is the
        #: pre-171 behaviour and the direction that keeps a loop running rather
        #: than silently stopping it.
        #:
        #: WHY THE PRODUCER NEEDS A DOOR WHEN THE GATE ALREADY REFUSES: the
        #: refusal in `turn/gates.py` is the backstop and it works -- the turn
        #: is refused above the `gates:not-voice` return, so no run exists and
        #: nothing is spoken. But the loop has by then read the spool, built the
        #: grounding block, consumed the pending observation (`run_propose`
        #: CLEARS `PENDING_STATE` before it submits) and, for deliver, PICKED a
        #: proposal. A door here means a sleeping robot does not spend those,
        #: and the proposal is still there when it wakes.
        asleep: Any = None,
        #: BRIEF 618: `() -> dict | None`, `state.rest` as its sole writer (the
        #: rest scalar, `RestScalar.rest_row`) last wrote it, so `mind_say`
        #: reads whether the robot rests without a store read on the loop.
        #: `None` -- a loop built without a gate stack -- and `mind_say` reads
        #: the row off the loop instead.
        rest_row: Any = None,
        #: TASK 210 RULING 1: `(reason: str) -> None`, called when an ARRIVAL
        #: wake row is read, named or not, to end sleep on the EVENT.
        #:
        #: `app.py` passes a closure over `GateStack.wake_now` that pushes the
        #: returned frame through the hub. `None` -- every test that does not
        #: care, and a brain built without a gate stack -- means no event wake,
        #: which is the pre-210 behaviour.
        #:
        #: WHY IT IS A CALLABLE AND NOT THE GATE STACK. The mind loop does not
        #: hold the stack and should not learn to: `asleep` above is the same
        #: shape for the same reason, and a loop that could reach the gates
        #: could reach the rest scalar's policy as well as its mechanism.
        arrival_wake: Any = None,
        #: 228 STEP 1b: OPENER 2, and a SECOND callable beside `arrival_wake`
        #: rather than a second job for it. They fire at different moments on
        #: purpose: `arrival_wake` fires on the WAKE EXISTING, because the
        #: rest scalar should stir the moment perception sees somebody;
        #: this one fires on the GREETING BEING SUBMITTED, because opener 2
        #: is "somebody arrived AND THE ROBOT GREETS THEM" and a wake the
        #: name-ask refuses is consumed without a word being said. One
        #: callable doing both would open a conversation the robot never
        #: started -- a state that could then only be closed by a dismissal
        #: phrase or a restart, which is the hole step 1b exists to fill.
        #:
        #: A callable and not the gate stack, for `arrival_wake`'s stated
        #: reason: the mind loop does not hold the stack and should not
        #: learn to.
        addressing_arrival: Any = None,
        #: **BRIEF 357: `() -> str | None`, IS A CONVERSATION ALREADY GOING.**
        #: Asked for an arrival wake before its greeting is submitted
        #: (`GateStack.arrival_in_conversation`); a truthy answer consumes the
        #: wake unspoken. A callable for `addressing_arrival`'s reason. None
        #: is the pre-357 robot: every arrival into any room is greeted.
        addressing_in_conversation: Any = None,
        #: **BRIEF 489: `(wake, gone_s=) -> dict | None`, HE LEFT, RELEASE THE
        #: MUTE.** BRIEF 644 (decision 244): called from the ordinary tick
        #: (`tick_residents`, `_leave_release`) once `presence.due_leave` finds
        #: his last `person.leave` `MUTE_LEAVE_COOLDOWN_S` old with no enter of
        #: his since -- no longer as the presence cursor passes the row.
        #: `app.py` passes `Brain._leave_unmute`, over the console's own
        #: `MuteSwitch`. None: the pre-489 robot, a leave releases nothing.
        leave_unmute: Any = None,
        #: **318's FOUR SEAMS, declared for `knob_jobs`' own reason**: a
        #: `getattr(self, "gaze_set", None)` would read None for ever if one
        #: were renamed, which is the reader-with-no-writer fault wearing a
        #: seam's clothes. Each is None on a brain built without the thing
        #: behind it, which leaves that half of an activity inert rather than
        #: raising inside a call made every ten seconds.
        #:
        #: `gaze_set` is `GazeRelay.set_policy` -- the ONE brain-side writer of
        #: the gaze slot, which writes the existing `social.gaze_policy` row
        #: through its own `on_change`; `gaze_read` is what is in force, so the
        #: policy an activity displaced can be put back when it ends; `doze` is
        #: 3.1's rest path; `music_tool` is one call into the brain's own tool
        #: registry, so the music goes through `roon_volume`,
        #: `roon_play_music` and `roon_transport` exactly as the robot's own
        #: turn would.
        gaze_set: Any = None,
        gaze_read: Any = None,
        doze: Any = None,
        music_tool: Any = None,
        #: BRIEF 378: `() -> bool | None`, the addressing gate's conversation
        #: flag (`GateStack.conversation_open`), and `() -> str | None`, the
        #: person the relay's hold is on. The activities read the first so the
        #: pauses between his turns refuse a start, and the second so a stop
        #: inside his conversation reverts to him. None: the pre-378 robot.
        conversation_open: Any = None,
        gaze_conversant: Any = None,
        #: `() -> float`, the rest scalar's DEPTH (the doze activity's own
        #: pressure term). A callable and not the scalar, for `asleep`'s
        #: reason: the mind loop does not hold the gate stack.
        rest_depth: Any = None,
        #: His OFFICE ZONE BY NAME, resolved by `app.py` from the brain's
        #: integrations env (`MUSIC_ZONE`, default `Office`). **THE NAME AND
        #: NOT THE ENV MAPPING**: that file also holds `HA_TOKEN` and the Roon
        #: token path, and the only thing this loop needs from it is one zone
        #: name, so the secrets never enter the mind at all.
        music_zone: Any = None,
        camera_config: Any = None,
        camera_transport: Any = None,
        #: **BRIEF 474: `() -> Answerer | None`**, the social layer's answerer,
        #: late-bound (`app.py` passes `lambda: self.social_answerer`). Every
        #: line this loop submits on the robot's own session with no turn of
        #: the listener's before it -- the presence wakes and a delivered
        #: proposal -- first turns the head to the listener through it, by
        #: 473's one entry (`perform.address_listener`). None, or a None
        #: answerer: the line is said as before, `look: none`.
        answerer: Any = None,
        #: **BRIEF 476 (4): `() -> dict | None`**, the periodic warm's last
        #: reading (`PeriodicWarm.last`), late-bound (`app.py` passes a lambda
        #: over `self.periodic_warm`). The subconscious's warm guard compares
        #: the warm before a Tier A look with the first one after it. None:
        #: no guard reading, and the look is not refused for it.
        warm_last: Any = None,
        #: **BRIEF 865: `() -> str`**, the soul's `## SOUL.md` section as the
        #: mull's prompt head carries it (`bootstrap.soul_section` over the
        #: assembler's loaded files), late-bound (`app.py`). A position call
        #: opens with it (`position_pass.soul_of`). None: no soul.
        soul: Any = None,
        #: **BRIEF 538: `(roster key) -> bool`**, "be quiet": the dismissal's
        #: withdrawal from that person (`Moment.withdrawn_from`), late-bound
        #: (`app.py` passes a lambda over `self.social_moment`). The room raise
        #: of a task the robot set itself keeps to it; one he asked for does
        #: not. None reads not withdrawn.
        withdrawn: Any = None,
        #: BRIEF 656: soma's two body sources. `body_status` is a door
        #: returning `BodyTelemetry.motion_health()` (the `motion` vital);
        #: `soma_probe` is the `mind` vital's probe (`mind.vitals.EngineProbe`
        #: over the running config's engines). None reads `unknown` for each.
        body_status: Any = None,
        soma_probe: Any = None,
        #: BRIEF 661b: `() -> Awaitable[dict] | None`, the speech box's TTS
        #: `/health` through the brain's own TTS client (`app.py` passes
        #: `Qwen3TtsEngine.health`); None when no voice box is wired, and then
        #: the disk vital is this box's alone.
        voice_health: Any = None,
    ) -> None:
        self.store = store
        #: BRIEF 878: the mind as a holder of the store. Its jobs' threads are
        #: counted under it (`Scheduler.hold_threads`); `aclose` awaits them
        #: and refuses new ones, the `stop.mind` step, before `stop.store`.
        self.threads = _holders.Holder("mind")
        self.gateway = gateway
        self.engine = engine
        #: BRIEF 535: set by `timers.register_jobs` at attach.
        self.timer_firer: Any = None
        #: BRIEF 538: set by `room_tasks.register_jobs` at attach.
        self.room_task_raiser: Any = None
        self.withdrawn = withdrawn
        self.body_status = body_status
        self.soma_probe = soma_probe
        self.voice_health = voice_health
        self.config = config or MindConfig()
        #: Built once, by `_verdict_classifier`, and only behind the knob.
        self._taste_classifier: Any = None
        #: BRIEF 930: the origin judgement, built beside the classifier.
        self._taste_origin: Any = None
        #: BRIEF 949 (design 3.3 (3)): the miner at the exchange's close. One
        #: scan at a time, the cron's and the close's (`_taste_one`); the
        #: close's task, and whether it is asking (only then may his voice
        #: cancel it: the reads and writes are each one guarded thread step).
        self._taste_one: asyncio.Lock | None = None
        self._taste_close_task: asyncio.Task[Any] | None = None
        self._taste_asking = False
        self.taste_close_counts: dict[str, int] = {"started": 0, "cancelled_onset": 0,
                                                   "joined": 0}
        self.clock = clock or time.time
        #: BRIEF 513: the own-hand task runs in flight, by task id, so a spin
        #: never starts a second reading of one task while the first runs.
        self._task_runs: dict[str, asyncio.Task[Any]] = {}
        self.asleep = asleep
        self.rest_row = rest_row
        self.arrival_wake = arrival_wake
        self.addressing_arrival = addressing_arrival
        self.addressing_in_conversation = addressing_in_conversation
        self.leave_unmute = leave_unmute
        self.gaze_set = gaze_set
        self.gaze_read = gaze_read
        self.conversation_open = conversation_open
        self.gaze_conversant = gaze_conversant
        self.doze = doze
        self.music_tool = music_tool
        self.rest_depth = rest_depth
        self.music_zone = music_zone
        #: BRIEF 342: the brain's own `ToolsConfig`, so the inner life's look
        #: is the camera tool's describe (`inner_life.camera_describe`). None
        #: means this loop has no eyes and every pass row says `unwired`.
        #: `camera_transport` is `camera.build`'s test seam; None in production.
        self.camera_config = camera_config
        self.camera_transport = camera_transport
        self.answerer = answerer
        self.warm_last = warm_last
        self.soul = soul
        #: 318: built lazily by `activities_task`, so a loop whose knob is off
        #: never constructs it and `/health` says `enabled: false` from the
        #: config rather than from an object that exists and does nothing.
        self._activities: Any = None
        #: 364: `mind_say`, built lazily by `say_task` (no knob: decision 83).
        self._say: Any = None
        #: Set by `attach` (brief 173 step 2): what this process actually
        #: registered and what it withheld, so "the inner voice retired" is a
        #: `/health` key and not a `jobs.updated_at` comparison against the
        #: brain's start. Empty until `attach` runs, which is the honest state:
        #: nothing is registered before it.
        self.registered_jobs: list[str] = []
        self.superseded_names: list[str] = []
        self.counters = Counters()
        #: BRIEF 580: metered, so a job queued on it is waiting on its holder
        #: and not charged for it (`job_meter.MeteredLock`).
        self._lock = job_meter.MeteredLock("the mind lock")
        self._prompt: str | None = None
        self._scheduler: Any = None
        #: BRIEF 745 (3): when the residents spin last armed an early soma tick.
        self._room_sense_armed_at: float | None = None
        #: Part D's hold, now real. `REWRITE-PLAN.md` 6.1 says *the scheduler*
        #: holds the ambient consumers from the first streamed token of a
        #: spoken reply to the last audio chunk, so the valve lives on
        #: `Scheduler.speech_hold` and `attach` adopts it. This detached one is
        #: what a loop with no scheduler uses -- every unit test, and the
        #: seconds between `_build_mind` and `MindLoop.attach` -- so the two
        #: hold checks below never have to ask whether they are attached.
        self._hold = SpeechHold(clock=self.now, enabled=self.config.yield_enabled)
        self.last_error: str | None = None

    # ------------------------------------------------------------- helpers

    def now(self) -> float:
        return float(self.clock())

    @property
    def prompt(self) -> str:
        if self._prompt is None:
            self._prompt = load_prompt(self.config.appraiser.prompts_root)
        return self._prompt

    def _asleep(self) -> bool:
        """The rest gate's predicate, or AWAKE when there is nobody to ask.

        Never raises into a tick: an unreadable scalar costs the counter one
        `asleep_reads_failed` and the tick proceeds, because a mind loop that
        stops because a read failed is worse than one that proposes while the
        robot dozes -- and the gate's refusal is still behind it either way.
        """
        if self.asleep is None:
            return False
        try:
            return bool(self.asleep())
        except Exception:  # noqa: BLE001 - a bad read is not a dead loop
            self.counters.asleep_reads_failed += 1
            log.warning("mind: the asleep read raised; the tick proceeds", exc_info=True)
            return False

    @property
    def hold_state(self) -> dict[str, Any]:
        """What `/health.mind.hold` reports. The scheduler's valve, or ours."""
        return self._hold.health()

    def hold(self, held: bool, reason: str = "", *, run_id: str | None = None) -> None:
        """Part D's valve, from the voice gateway's two signals.

        `held=True` on the first streamed token of a spoken reply,
        `held=False` when the last audio chunk has been sent. Both are
        idempotent, so a reply whose audio arrives in bursts is one hold.

        `run_id` is whose speech it is (2026-10-13), passed through so this
        valve -- the fallback one, before the lifespan has built the
        scheduler's -- can answer the same owner question as the scheduler's.
        """
        if held:
            self._hold.hold(reason or "speaking", run_id=run_id)
        else:
            self._hold.release(reason)

    def held(self) -> bool:
        """Is the valve shut? Asked at a job's fire and before each Tier call."""
        return self._hold.held()

    def holder(self) -> str:
        """BRIEF 482 (1): what shuts the valve, in words ("" when open)."""
        try:
            return str(self._hold.holder())
        except Exception:  # noqa: BLE001 - a valve with no words names nothing
            return ""

    def _arm(self, job: str, delay_s: float = 0.0) -> None:
        if self._scheduler is not None:
            try:
                self._scheduler.schedule_in(job, delay_s)
            except Exception:  # noqa: BLE001 - an unarmed job is not a lost tick
                log.warning("mind: could not arm %s", job, exc_info=True)

    # -------------------------------------------------------- engine ticks

    async def _address(self, who: str | None, present: Any = ()) -> dict[str, Any]:
        """BRIEF 474: turn to the listener before a line no turn of theirs
        opened, through 473's one entry. Never raises; `look: none` when this
        loop has no answerer."""
        from ..social import perform

        answerer = None
        if self.answerer is not None:
            try:
                answerer = self.answerer()
            except Exception:  # noqa: BLE001 - a look never costs the line
                log.warning("mind: the answerer seam raised", exc_info=True)
        return await perform.address_listener(answerer, who=who,
                                              present=tuple(present or ()))

    def _addressed(self, look: dict[str, Any], run_id: Any) -> None:
        """BRIEF 474: the run the claimed line became (473's settle)."""
        from ..social import perform

        if not look.get("claimed") or self.answerer is None:
            return
        try:
            perform.address_settled(self.answerer(), look, run_id)
        except Exception:  # noqa: BLE001 - a release never costs the line
            log.warning("mind: the addressing claim was not settled", exc_info=True)

    async def tick_mood(self) -> dict[str, Any]:
        async with self._lock:
            return await asyncio.to_thread(
                mood_engine.tick, self.store, self.now(), tz=self.config.tz
            )

    async def tick_soma(self) -> dict[str, Any]:
        """BRIEF 653 (decision 257): THE BODY'S BEATS ARE ADMITTED.

        Each beat becomes a moment (`soma.tick`, `admit_beats=True`), which
        reaches `mind_say`'s "what happened today" and so the ordinary agenda
        route and the one decider; nothing here speaks. Mute and rest HOLD a
        beat over (`soma_hold`), parked as quiet hours park it and drained once
        when the hold lifts, so a beat is felt once and never repeated.
        """
        now = self.now()
        #: The doors on the loop (the rest scalar's memory), the store reads
        #: on a worker thread (BRIEF 618's split).
        asleep = self._soma_door(self.asleep)
        rest = self._soma_door(self.rest_row)
        #: BRIEF 656: the body as the brain hears it, read on the loop.
        body = self._soma_door(self.body_status)
        #: BRIEF 661b: the speech box's disk, read on the loop the client lives on.
        voice_disk = await self._voice_disk()
        hold = await asyncio.to_thread(self.soma_hold, now, asleep=asleep, rest=rest)
        async with self._lock:
            return await asyncio.to_thread(
                soma_engine.tick, self.store, now, tz=self.config.tz,
                admit_beats=True, hold=bool(hold),
                body=body if isinstance(body, dict) else None,
                probe=self.soma_probe, voice_disk=voice_disk,
            )

    async def _voice_disk(self) -> Any:
        """BRIEF 661b: the speech box's root, or None when none is wired.

        One `GET /health` through the brain's TTS client, bounded at
        `VOICE_DISK_TIMEOUT_S`; a timeout or any failure is no answer, which
        `read_voice_disk` reads `unknown` (never `ok`), and every figure passes
        that boundary before soma sees it."""
        if self.voice_health is None:
            return None
        from mind.vitals import read_voice_disk

        try:
            pending = self.voice_health()
        except Exception:  # noqa: BLE001 - an unreadable door is no voice box
            log.warning("soma: the voice-health door raised", exc_info=True)
            return None
        if pending is None:
            return None
        try:
            body = await asyncio.wait_for(pending, timeout=VOICE_DISK_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - a timeout or a refusal is no answer
            body = None
        return read_voice_disk(body)

    @staticmethod
    def _soma_door(door: Any) -> Any:
        if door is None:
            return None
        try:
            return door()
        except Exception:  # noqa: BLE001 - an unreadable door holds nothing
            log.warning("soma: a hold door raised", exc_info=True)
            return None

    def soma_hold(self, now: float, *, asleep: Any = None, rest: Any = None) -> str:
        """`"muted"`, `"resting"` or `""`: what holds a body beat over.

        The mute is `body.mute.muted_from_row` over `state.mute` (an unreadable
        row is not a mute, every mute reader's fail-open). Rest is the rest
        gate's `asleep` door's answer, else `state.rest` (the `rest_row` door's
        or the store's) read as `mind_say` reads it (`SayTask._resting_row`).
        """
        from ..body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, muted_from_row
        from .say import SayTask

        try:
            if muted_from_row(self.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)) is True:
                return "muted"
        except Exception:  # noqa: BLE001 - an unreadable mute is not a mute
            log.warning("soma: the mute state could not be read", exc_info=True)
        if asleep:
            return "resting"
        try:
            row = rest if rest is not None else (
                (self.store.get("state", "rest") or {}).get("json"))
            if SayTask._resting_row(row, now):
                return "resting"
        except Exception:  # noqa: BLE001 - an unreadable rest is not rest
            log.warning("soma: the rest state could not be read", exc_info=True)
        return ""

    async def tick_drives(self) -> dict[str, Any]:
        """Task 212: the night curve's knob is threaded in beside `tz`.

        `mind` declares `dependencies = []` and never reads the brain's
        environment, so this is the only way the needs can follow
        `BRAIN_REST_CIRCADIAN` -- the same shape `tz` already has.
        """
        async with self._lock:
            return await asyncio.to_thread(
                residents.drives_tick, self.store, self.now(), tz=self.config.tz,
                circadian=self.config.rest_circadian,
            )

    def _verdict_classifier(self, loop: Any) -> Any:
        """TASK 300: THE CONSTRUCTOR `BRAIN_MIND_TASTE_VERDICTS` GATES.

        TASK 314: `loop` is the caller's RUNNING loop and is required, because
        the classifier's ask is a coroutine on it and the miner runs in a
        worker thread with no loop under it (`taste_verdict.gateway_ask`).
        `tick_taste` builds this before `to_thread` for exactly that reason;
        taking the loop as an argument rather than reading it here is what
        keeps the dependency visible at the one call site that can supply it.

        CLAUDE.md: "a knob\'s liveness is the constructor it gates ... named in
        the child\'s log". Before 300 this knob was parsed into `MindConfig`
        and consulted nowhere, which is the reader-with-no-writer fault wearing
        a knob\'s clothes -- `BRAIN_MIND_TASTE_VERDICTS=1` on a live brain did
        exactly nothing and nothing said so.

        Three outcomes and each one is distinguishable in the log and in the
        tick\'s row:

          * knob off       -- None, no job registered at all (`knob_jobs`).
          * knob on, no client -- None, WARNING, and the tick\'s row carries
            `client: false`. "Armed" and "answering" are different readings
            (158\'s own words) and a silent dry run would merge them.
          * knob on, client -- the classifier, built ONCE and logged once.
        """
        if not self.config.taste_verdicts:
            return None
        if self._taste_classifier is not None:
            return self._taste_classifier
        if self.gateway is None:
            log.warning(
                "mind: BRAIN_MIND_TASTE_VERDICTS is ON and there is no model "
                "gateway; the verdict miner runs as the dry run and mints "
                "nothing")
            return None
        from ..decision import questions as _q
        from .taste_verdict import VerdictClassifier, gateway_ask, gateway_ask_async

        self._taste_classifier = VerdictClassifier(
            gateway_ask(self.gateway, loop),
            aask=gateway_ask_async(self.gateway, hold_bound=self._taste_hold_bound))
        #: BRIEF 930 (a): built with the classifier, so no minted verdict is
        #: written without its origin judged (`tick_taste`).
        from .taste_verdict import OriginJudge, gateway_ask_request

        self._taste_origin = OriginJudge(
            self.store, gateway_ask_request(self.gateway, hold_bound=self._taste_hold_bound),
            session_id=self.config.session_id)
        log.info(
            "mind: taste verdicts ON (BRAIN_MIND_TASTE_VERDICTS) -- "
            "VerdictClassifier built on the model gateway (TASK 314), "
            "question=%s, options=%s, tier=%s, deadline=%.1fs, acting set=%s "
            "(no floor: a generated answer carries no distribution)",
            _q.VERDICT.kind, ",".join(_q.VERDICT.options),
            taste_verdict.TIER, taste_verdict.DEADLINE_S,
            ",".join(sorted(_q.VERDICT_MINTING)))
        return self._taste_classifier

    async def tick_taste(self) -> dict[str, Any]:
        """The verdict miner. `classify=None` is the dry run (see `MindConfig`).

        TASK 314: the classifier is BUILT HERE, on the loop, because its ask
        is a coroutine on this loop.

        BRIEF 580: THE MIND LOCK IS HELD FOR THE STORE AND NEVER ACROSS THE
        MODEL. This held `self._lock` across `taste.tick` in a worker thread,
        and so across every Tier A verdict call of the scan (up to
        `VERDICT_BATCH`, each up to `DEADLINE_S`), against this module's own
        "one lock" rule. On the quarter hours while Ryan was talking (Tier A
        busy with his turns) the scan ran long and every other mind job queued
        on the lock to its own cap: 11-22 01:15Z, `mind_presence` x3,
        `mind_rhythm`, `mind_residents`, and `mind_taste` itself at 60 s. Now
        the reads (`taste.begin`) and the writes (`taste.finish`) are each
        under the lock, and the asks between them are on the loop without it
        (`VerdictClassifier.ajudge`), where the job's cap and its cancel reach
        them. A cancelled scan writes nothing: the cursor stays and the lines
        are the next fire's.
        """
        if self._taste_one is None:
            self._taste_one = asyncio.Lock()
        #: BRIEF 949: one scan at a time (the cron's sweep and the close's),
        #: so two never read the same cursor and mint a line twice.
        async with self._taste_one:
            return await self._tick_taste_once()

    async def _tick_taste_once(self) -> dict[str, Any]:
        classifier = self._verdict_classifier(asyncio.get_running_loop())
        now = self.now()
        async with self._lock:
            plan, objects = await asyncio.to_thread(self._taste_begin, classifier)
        if classifier is not None and plan["rows"] is not None:
            until = time.monotonic() + self._taste_scan_s()
            self._taste_asking = True
            try:
                for row, text in taste_engine.lines(plan):
                    if time.monotonic() >= until:
                        break
                    try:
                        verdict = await classifier.ajudge(text, plan["candidates"])
                        #: BRIEF 930 (a): a verdict that would be written is
                        #: judged for its origin first; caught is not written.
                        origin = None
                        judge = self._taste_origin
                        if judge is not None and taste_engine.accept_verdict(verdict,
                                                                             primed=()):
                            origin = await judge.ajudge(row, text, verdict)
                    except Exception:  # noqa: BLE001 - rule 125: stop, do not advance
                        taste_engine.failed(plan)
                        break
                    taste_engine.judged(plan, row, text, verdict, now=now, origin=origin)
            finally:
                self._taste_asking = False
        async with self._lock:
            return await asyncio.to_thread(self._taste_finish, now, plan, objects,
                                           classifier)

    def taste_at_close(self) -> bool:
        """BRIEF 949 (design 3.3 (3)): AN EXCHANGE CLOSED (his reply voiced):
        the miner runs now, not on the quarter hour, so a first tease is a
        held taste within the minute. Its asks are Tier A ambient calls that
        wait out a reply (`taste_verdict.gateway_ask_async`), and his voice
        cancels the scan while it asks (`taste_on_onset`): a cancelled scan
        writes nothing and its lines are the next close's or the sweep's.
        One at a time: a close while one runs is joined to it (the running
        scan or the next one takes the line). Synchronous, never raises; True
        when a scan was started. Off with `BRAIN_MIND_TASTE_AT_CLOSE` or the
        miner's own switch."""
        try:
            if not (self.config.taste_at_close and self.config.taste_verdicts):
                return False
            task = self._taste_close_task
            if task is not None and not task.done():
                self.taste_close_counts["joined"] += 1
                return False
            self._taste_close_task = asyncio.get_running_loop().create_task(
                self._taste_close())
            self.taste_close_counts["started"] += 1
            return True
        except Exception:  # noqa: BLE001 - a close never costs the turn
            log.warning("mind: the miner at the exchange's close was not started",
                        exc_info=True)
            return False

    async def _taste_close(self) -> dict[str, Any] | None:
        try:
            return await self.tick_taste()
        except asyncio.CancelledError:
            return None
        except Exception:  # noqa: BLE001 - the sweep takes the lines up
            log.warning("mind: the miner at the exchange's close failed", exc_info=True)
            return None

    def taste_on_onset(self) -> bool:
        """BRIEF 949: his speech onset cancels the close's scan WHILE IT ASKS
        (never inside its guarded reads or writes). True when cancelled."""
        task = self._taste_close_task
        if task is None or task.done() or not self._taste_asking:
            return False
        task.cancel()
        self.taste_close_counts["cancelled_onset"] += 1
        return True

    def _taste_scan_s(self) -> float:
        """BRIEF 759 (b): how long the scan asks: `TASTE_SCAN_SHARE` of the
        job's own cap, read from the scheduler; `TASTE_SCAN_S` without one."""
        try:
            cap = float(self._scheduler.spec(TASTE_JOB).wall_cap_s)
        except Exception:  # noqa: BLE001 - no scheduler, no such job
            return TASTE_SCAN_S
        return TASTE_SCAN_SHARE * cap if cap > 0 else TASTE_SCAN_S

    def _taste_hold_bound(self) -> float:
        """BRIEF 580: how long a held verdict ask may sleep on the hold: until
        this job's next fire, which takes the same lines up."""
        sched = self._scheduler
        nxt = sched.next_fire(TASTE_JOB) if sched is not None else None
        if nxt is None:
            return taste_verdict.HOLD_WAIT_S
        return max(0.0, nxt.timestamp() - time.time())

    def _taste_begin(self, classifier: Any) -> tuple[dict[str, Any], list[str]]:
        """The miner's reads, on the worker thread, under the mind lock.

        `objects` is rule 123's room half, read through `turn/gates.read_room`
        -- the one reader CLAUDE.md names -- and never through a second
        spelling of `state.room_now`.
        """
        objects = taste_verdict.objects_in_room(gates_mod.read_room(self.store))
        #: TASK 306: `session_id` is the miner's scan predicate, not a label.
        #: `taste.tick` requires it and `mind/` spells no session id, so this
        #: line is the whole wiring: `MindConfig.session_id`, which
        #: `MindConfig.from_env` reads from `BRAIN_SESSION_ID` (default
        #: `"reachy"`), the same value every other turn-writing path on this
        #: loop already passes. The miner therefore scans the session the
        #: brain is actually writing and bench sessions are excluded by the
        #: filter rather than by name.
        plan = taste_engine.begin(
            self.store, session_id=self.config.session_id, objects=objects,
            query=classifier is not None)
        return plan, objects

    def _taste_finish(self, now: float, plan: dict[str, Any], objects: list[str],
                      classifier: Any = None) -> dict[str, Any]:
        """The miner's writes, on the worker thread, under the mind lock."""
        if classifier is not None and plan["rows"] is not None:
            summary = taste_engine.finish(self.store, plan, now)
        else:
            summary = plan["summary"]
        summary["objects"] = len(objects)
        if not self.config.taste_verdicts:
            return summary
        #: **ONE COUNTABLE ROW PER TICK, WHATEVER HAPPENED** (brief 300 step 1:
        #: a failed or unavailable service "writes one countable row, never
        #: raises into the loop"). Written for the knob-on tick with no client
        #: too, which is the case that otherwise looks exactly like a tick
        #: that found nothing to say.
        payload: dict[str, Any] = {
            "event": "verdict_classifier",
            "client": classifier is not None,
            "objects": len(objects),
            "scanned": summary.get("scanned"),
            "minted": summary.get("minted"),
            #: TASK 314: of the minted, how many went to the concept store.
            "concepts": summary.get("concepts"),
            "dropped": summary.get("dropped"),
            "opinions": summary.get("opinions"),
            "cursor": summary.get("cursor"),
            "ts": now,
        }
        if classifier is not None:
            payload.update(classifier.counters())
            summary["classifier"] = classifier.counters()
        append_ledger(self.store, taste_engine.LEDGER_SOURCE, payload, writer=WRITER)
        return summary

    async def tick_rhythm(self) -> dict[str, Any]:
        async with self._lock:
            row = await asyncio.to_thread(
                rhythm_engine.tick, self.store, self.now(), tz=self.config.tz
            )
            #: BRIEF 381: WHAT IS USUAL, on rhythm's minute. One observation of
            #: `room_now.doing` per tick -- the old organ's 60 s cadence over
            #: the gist -- confirmed by two, judged against the seen-activity
            #: ledger. Its own guard: a fault here never costs rhythm's row.
            try:
                await asyncio.to_thread(
                    seen_activity_engine.tick, self.store, self.now(), tz=self.config.tz
                )
            except Exception:  # noqa: BLE001 - one engine never costs the other
                log.warning("mind: the seen-activity tick failed", exc_info=True)
            return row

    async def tick_route(self) -> dict[str, Any]:
        """The decay half. `route.tick` with no bid: "what a tick with nothing
        to say should do", and what keeps the pressure ledger honest across the
        ticks that never reached the appraiser (`IV:2583-2590`)."""
        async with self._lock:
            return await asyncio.to_thread(route_engine.tick, self.store, self.now())

    # ---------------------------------------------------------- residents

    async def tick_residents(self) -> dict[str, Any]:
        now = self.now()
        #: BRIEF 644: the ordinary tick's row-derived mute release, first and
        #: under its own guard, so nothing later in the spin can starve it.
        async with self._lock:
            await asyncio.to_thread(self._leave_release, now)
        async with self._lock:
            mined = await asyncio.to_thread(residents.mine_utterances, self.store, now)
            #: BRIEF 859 (1): THE BACKSTOP, where the intent extraction reads his
            #: turn after the reply: a long-tail ask of his ("think it over")
            #: whose run kept no item gets one now. Deterministic, no model call.
            #: BRIEF 859c (a): not while Tier A's down spell holds (the inner
            #: life's one gate, `inner_life.engine_spell`): his turns then are
            #: the offline notice's, and the cursor judges them after
            #: `engine.up`.
            from .inner_life import engine_spell

            if engine_spell(self) is None:
                #: BRIEF 859d (a): his waiting asks' lines and every held
                #: ask's, embedded in one call (only when one of his waiting
                #: turns is an ask), so a repeat joins the ask held.
                from . import line_repeat

                session = str(self.config.session_id or "")
                lines = await asyncio.to_thread(asked_engine.backstop_lines, self.store,
                                                session=session)
                vectors = (await line_repeat.text_vectors(self.gateway, lines)
                           if lines else None)
                await asyncio.to_thread(asked_engine.backstop, self.store, now=now,
                                        session=session, vectors=vectors)
            await asyncio.to_thread(route_effects.capture_told_silent, self.store, now)
            #: BRIEF 705: the connection need's presence sample, on a change
            #: or once a minute; `mind_drives` walks them (rule 100).
            await asyncio.to_thread(residents.sample_presence, self.store, now)
            lane = await asyncio.to_thread(residents.need_lane, self.store, now)
            #: BRIEF 745 (3): THE VITAL IS PROMPT. When the room row crosses
            #: its bound (`vitals.ROOM_UNKNOWN_AFTER_S`) and room-sense has not
            #: degraded, soma ticks now instead of up to 600 s later; once per
            #: crossing (`ROOM_SENSE_REARM_S`), so a held beat is not re-asked
            #: every spin.
            overdue = await asyncio.to_thread(soma_engine.room_sense_overdue,
                                              self.store, now)
        if overdue and (self._room_sense_armed_at is None
                        or now - self._room_sense_armed_at >= ROOM_SENSE_REARM_S):
            self._room_sense_armed_at = now
            self._arm(SOMA_JOB, 0.0)
        intents: dict[str, Any] = {"called": 0}
        if self.config.intent_enabled and self.gateway is not None:
            if self.held():
                # Task 14 Part D. `mind_residents` is NOT an ambient job: four
                # of its five phases are store reads and the idle push, and
                # holding the whole job would stop the mining cursor and the
                # need lane for the length of a reply for no reason. What is
                # ambient inside it is this one thing -- the intent extractor's
                # Tier B call at priority 1, up to three completions a spin
                # (`residents.INTENT_PER_SPIN`) -- so that, and only that, is
                # what yields.
                #
                # CORRECTED 2026-09-25 (task 104 item 4). This comment said
                # "It is off by default (`BRAIN_MIND_INTENT`)". IT IS ON.
                # `MindConfig.intent_enabled` defaults **True** (`:128`), the
                # knob only overrides that default (`:180`,
                # `flag("BRAIN_MIND_INTENT", cls.intent_enabled)`), and the
                # name is absent from the LIVE brain's environ -- read by name
                # off the child pid that holds the store open, 2026-09-25, one
                # variable selected and printed, per CLAUDE.md's environ rule.
                # So the extractor has been running, and every `intent_call`
                # row in the store is its (23 at 2026-09-25T05:4xZ, all from
                # the MODEL branch; the number moves, the query is in results
                # 104 §8). A comment naming a state the code
                # does not have is the docstring-names-a-caller fault, and it
                # is why nobody asked whether the gated branch below had ever
                # fired: `tests/rules/test_mind_intent_gate.py` now drives it
                # through this function.
                #
                # Task 18, the 2026-09-07 ruling: this check is now the polite
                # half. The audit measured `mind.intent` straddling a third of
                # the replies' audio at p50 ~2.2 s even with this check in
                # place -- the hold goes up on the first streamed token, which
                # is after the spin has decided -- so `HELD_TIERS` brought tier
                # b's priority-1 calls under `_check_ambient_hold` too. The
                # gateway refuses a call the hold catches mid-spin, and
                # `residents.extract_intents` hands the utterance back to the
                # next spin rather than marking it seen.
                self._hold.note_held(RESIDENTS_JOB + ":intents")
                intents = {"called": 0, "skipped": "held"}
            else:
                intents = await residents.extract_intents(
                    self.store, self.gateway, now, tier=self.config.intent_tier,
                    tz=self.config.tz,
                )
        #: BRIEF 859b (2): an ask of his with no subject gets one (one ambient
        #: Tier B call each, deferrable), when the extraction is not held.
        if self.gateway is not None and not self.held():
            try:
                await residents.derive_asked_subjects(self.store, self.gateway, now,
                                                      tier=self.config.intent_tier)
            except Exception:  # noqa: BLE001 - a missed subject is derived next spin
                log.warning("mind_residents: his asks' subjects were not derived",
                            exc_info=True)
        #: BRIEF 445 (3): the openings logged since the last spin, matched to
        #: the robot's own open intentions; an armed one goes on the agenda now.
        async with self._lock:
            opened = await asyncio.to_thread(
                _match_openings, self.store, now, bool(self.config.social_speech),
                self.config.tz)
        #: BRIEF 513: a task whose time has come is DUE (never spoken by the
        #: clock); a due task's item is re-offered at its growing want; a due
        #: task of its own hand goes to the reading pass, in the background.
        async with self._lock:
            tasks = await asyncio.to_thread(
                _refresh_tasks, self.store, now, bool(self.config.social_speech),
                self.config.tz)
        self._run_own_hand(tasks.get("own_hand") or ())
        #: BRIEF 449 (1): a question the robot holds is pursued -- its trigger
        #: classes matched on this poll's edges and the scene, its route run.
        #: BRIEF 449 x 459: held while quiet (this loop's door, `rest.quiet`).
        quiet = self._asleep()
        async with self._lock:
            pursued = await asyncio.to_thread(
                _pursue, self.store, now, bool(self.config.social_speech), self.config.tz,
                quiet)
        async with self._lock:
            spooled = await asyncio.to_thread(deliver.read_spool, self.store, now)
            due, why = await asyncio.to_thread(
                _push_due, self.store, now, spooled, self.config.session_id
            )
            if due:
                await asyncio.to_thread(residents.record_push, self.store, now, spooled)
        if due:
            self._arm(DELIVER_JOB)
        return {
            "mined": mined.get("mined", 0),
            "lane": lane.get("lane"),
            "intents": intents,
            "intentions": opened,
            "tasks": tasks,
            "pursuit": pursued,
            "push": why,
        }

    def _run_own_hand(self, idents: Any) -> None:
        """BRIEF 513 (3): each due own-hand task to the reflective jobs'
        `run_task` (the inner life's reading pass), one run per task at a time,
        not awaited by the spin (a reading outlasts its wall cap)."""
        jobs = getattr(self, "reflective", None)
        run = getattr(jobs, "run_task", None)
        if run is None:
            return
        for raw in idents:
            ident = str(raw)
            live = self._task_runs.get(ident)
            if live is not None and not live.done():
                continue

            async def one(name: str = ident) -> Any:
                try:
                    return await run(name)
                except Exception:  # noqa: BLE001 - one task never stops the spin
                    log.warning("mind: the task %s could not be run", name, exc_info=True)
                    return None

            self._task_runs[ident] = asyncio.ensure_future(one())

    # ----------------------------------------------------------- appraise

    async def tick_appraise(self) -> dict[str, Any]:
        """One spin of `IV`'s main loop, present-branch only.

        Presence, then the brief, then the brief-key dedupe, then one model
        call, then route and effects, then -- on an `act` -- arming the
        proposer.
        """
        now = self.now()
        self.counters.ticks += 1
        if self.held():
            # Part D: "ambient consumers yield while the robot is speaking".
            # In service the scheduler has already refused this fire (the job
            # is ambient), so this branch is the unattached loop's -- and the
            # belt to the scheduler's braces.
            self.counters.held += 1
            self._hold.note_held(APPRAISE_JOB)
            return {"skipped": "held"}

        async with self._lock:
            presence = await asyncio.to_thread(residents.present_now, self.store, now)
            if not presence.present:
                # `IV:2583-2590`: the alone branch decays and never calls the
                # model. The route job does the decay; this only records why.
                self.counters.absent += 1
                await asyncio.to_thread(
                    _write_loop_state, self.store, now, "absent", presence.why
                )
                return {"skipped": "absent", "why": presence.why}
            text, meta = await asyncio.to_thread(
                brief_mod.build, self.store, now, tz=self.config.tz
            )
            key = brief_mod.brief_key(text)
            previous = read_state(self.store, LOOP_STATE) or {}
            kinds = tuple(_kinds_of(self.store))
            if key == previous.get("brief_key"):
                # `IV:2709-2713`: no model call. "This hash mostly gates
                # EMPTY-ish/static ticks -- that is its real job."
                self.counters.deduped += 1
                await asyncio.to_thread(_write_loop_state, self.store, now, "deduped", "", key)
                return {"skipped": "brief-key unchanged"}

        if self.held():
            # The mid-job check (task 14 Part D). Building the brief reads a
            # dozen store rows and the reply may have started while it did, so
            # the hold is asked again on the last line before the Tier A call
            # leaves. This is the check the brief calls "mid-job before each
            # Tier call"; the appraiser makes exactly one.
            self.counters.held += 1
            self._hold.note_held(APPRAISE_JOB + ":pre-call")
            return {"skipped": "held", "why": "held before the appraiser call"}

        appraisal, telemetry = await appraise(
            self.gateway, text, prompt=self.prompt, config=self.config.appraiser, kinds=kinds
        )

        if telemetry.get("aborted"):
            # Task 14 Part F.6, the yield rule's second half: this call was
            # in flight when a person spoke and the turn path aborted it. It
            # is not an unreachable appraiser -- nothing failed and nothing
            # timed out -- so no `hold` row is written and no counter of
            # failures moves. The job fires again at its cadence once the
            # reply is over, which is the retry.
            self.counters.aborted_for_voice += 1
            with contextlib.suppress(Exception):
                self._hold.note_aborted(APPRAISE_JOB + ":in-flight")
            return {"skipped": "aborted", "why": "aborted for a voice turn"}

        async with self._lock:
            if appraisal is None:
                # `IV:2714-2736`: a job that cannot appraise still writes a row.
                if telemetry.get("error") == "contract":
                    self.counters.contract_failures += 1
                else:
                    self.counters.unreachable += 1
                synthetic = unreachable()
                await asyncio.to_thread(
                    route_effects.record_appraisal,
                    self.store,
                    now=now,
                    brief_key=key,
                    appraisal=synthetic,
                    telemetry=telemetry,
                    present=True,
                    tier="hold",
                    why="appraiser unreachable",
                )
                await asyncio.to_thread(
                    _write_loop_state, self.store, now, "unreachable", "", key
                )
                return {"tier": "hold", "why": "appraiser unreachable"}

            self.counters.appraised += 1
            ctx = await asyncio.to_thread(
                route_effects.context_for,
                self.store,
                appraisal,
                meta,
                now,
                kinds=kinds,
                session_id=self.config.session_id,
                tz=self.config.tz,
            )
            decision = await asyncio.to_thread(route_effects.resolve, self.store, appraisal, ctx)
            effects = await asyncio.to_thread(
                route_effects.apply,
                self.store,
                appraisal,
                decision,
                ctx,
                curiosity_create=self.config.curiosity_create,
            )
            tier = str(decision.get("tier"))
            await asyncio.to_thread(
                route_effects.record_appraisal,
                self.store,
                now=now,
                brief_key=key,
                appraisal=appraisal,
                telemetry=telemetry,
                present=True,
                tier=tier,
                why=str(decision.get("why") or ""),
            )
            await asyncio.to_thread(
                _write_loop_state, self.store, now, tier, str(decision.get("why") or ""), key
            )
            if tier == "act":
                self.counters.acts += 1
                heard = residents.heard_window(self.store, now, limit=1)
                observation, hint = deliver.observation_for(
                    appraisal.drive,
                    appraisal.impulse,
                    heard=heard[0] if heard else None,
                    curiosity=ctx.curiosity if appraisal.drive == "curiosity" else None,
                )
                write_state(
                    self.store,
                    PENDING_STATE,
                    {
                        "ts": now,
                        "observation": observation,
                        "hint": hint,
                        "drive": appraisal.drive,
                        "salience": appraisal.salience,
                        "is_ritual": False,
                    },
                    writer=WRITER,
                )
        if tier == "act":
            self._arm(PROPOSE_JOB)
        return {"tier": tier, "why": decision.get("why"), "effects": effects,
                "latency_ms": telemetry.get("latency_ms")}

    # ------------------------------------------------------ propose, deliver

    async def run_propose(self) -> dict[str, Any]:
        """5.3: the proposer turn, and what its output spools.

        The turn is submitted at priority 40 on `reachy-iv`, so it can never
        meet a voice turn (5.2, D4). A `BUSY` admission is the engine-busy rule
        (`IV:2404-2408`): "a wake that collides with an active run on its
        session is dropped ... the next tick is the retry".
        """
        if self.engine is None:
            return {"skipped": "no engine"}
        if self._hold.admission and self._hold.admission():
            self._hold.note_held("proactive")
            self._arm(PROPOSE_JOB, 1.0)
            return {"skipped": "held"}
        #: TASK 171's FOLLOW-UP, and it sits ABOVE the lock deliberately: the
        #: block below CLEARS the pending observation before it submits, so a
        #: door taken after it would consume the one thing the robot wanted to
        #: say and then not say it. Not re-armed either -- the job keeps its own
        #: cadence and the next tick asks again, which is what `rest` wants: a
        #: sleeping robot that wakes finds its observation where it left it.
        if self._asleep():
            self.counters.asleep_skips += 1
            return {"skipped": "asleep"}
        now = self.now()
        async with self._lock:
            pending = read_state(self.store, PENDING_STATE) or {}
            if not pending.get("observation"):
                return {"skipped": "nothing pending"}
            if self._hold.admission and self._hold.admission():
                self._hold.note_held("proactive")
                self._arm(PROPOSE_JOB, 1.0)
                return {"skipped": "held"}
            write_state(self.store, PENDING_STATE, {}, writer=WRITER)
            turn = deliver.proposer_turn(
                self.store,
                now=now,
                observation=str(pending["observation"]),
                session_id=self.config.proposer_session,
                grounding_session=self.config.session_id,
            )
        run_id, admission = await self.engine.submit(turn)
        if run_id is None:
            log.info("proposer: %s", getattr(admission, "value", admission))
            return {"admission": getattr(admission, "value", str(admission))}
        outcome = await deliver.await_terminal(
            self.store, run_id, timeout_s=deliver.WAKE_TIMEOUT_S
        )
        reasoning, effects, proposal, tag = deliver.parse_output(outcome.text)
        async with self._lock:
            applied = await asyncio.to_thread(
                apply_self_effects, self.store, effects, now, str(pending.get("hint") or "")
            )
            record = None
            if proposal:
                shape, retagged = deliver.resolve_shape(
                    tag, str(pending.get("hint") or ""), is_ritual=bool(pending.get("is_ritual"))
                )
                record = await asyncio.to_thread(
                    deliver.spool,
                    self.store,
                    now=self.now(),
                    shape=shape,
                    proposal_text=proposal,
                    observation=str(pending["observation"]),
                    run_id=run_id,
                    retagged=retagged,
                )
                self.counters.proposals_made += 1
        return {
            "run_id": run_id,
            "state": outcome.state,
            "ms": outcome.ms,
            "reasoning_chars": len(reasoning),
            "self_effects": applied,
            "proposal": (record or {}).get("id"),
            "shape": (record or {}).get("shape"),
        }

    async def run_deliver(self) -> dict[str, Any]:
        """5.4/5.5: pick a proposal, deliver it, and consume it on a committed
        terminal only (`ivp:466-468`: "an abort/preempt between this prep and
        the actual render re-offers it next turn")."""
        if self.engine is None:
            return {"skipped": "no engine"}
        if self._hold.admission and self._hold.admission():
            self._hold.note_held("proactive")
            self._arm(DELIVER_JOB, 1.0)
            return {"skipped": "held"}
        #: TASK 171's FOLLOW-UP: above `pick`, so a sleeping robot does not
        #: take a proposal out of the spool to have it refused at the gate.
        if self._asleep():
            self.counters.asleep_skips += 1
            return {"skipped": "asleep"}
        now = self.now()
        async with self._lock:
            #: BRIEF 490 (1): `reflective_open` was an ARGUMENT here, so it was
            #: evaluated on the loop before the thread started (its
            #: `last_turn_at` is a `turns` query); now it is read in the thread.
            picked = await asyncio.to_thread(
                lambda: deliver.pick(
                    self.store,
                    now,
                    session_id=self.config.session_id,
                    reflective_open=residents.reflective_open(
                        self.store, self.config.session_id, now
                    ),
                ))
            if picked is None:
                return {"skipped": "nothing to deliver"}
            turn = deliver.deliver_turn(picked, session_id=self.config.session_id)
        if self._hold.admission and self._hold.admission():
            self._hold.note_held("proactive")
            self._arm(DELIVER_JOB, 1.0)
            return {"skipped": "held"}
        #: BRIEF 474: a proposal is said on his session with no turn of his
        #: before it, so the head turns first -- to the one person present,
        #: the rule `_words` applies to a decision naming nobody.
        try:
            present = await asyncio.to_thread(self.say_task.known_present, now)
        except Exception:  # noqa: BLE001 - a read never costs the line
            log.warning("deliver: the present read raised", exc_info=True)
            present = []
        look = await self._address(None, present)
        run_id, admission = await self.engine.submit(turn)
        self._addressed(look, run_id)
        if run_id is None:
            # `engine.py:737-748`: BUSY-dropped, and the proposal is untouched.
            return {"admission": getattr(admission, "value", str(admission)),
                    "proposal": picked["id"], "look": look["look"]}
        self.counters.proposals_delivered += 1
        outcome = await deliver.await_terminal(
            self.store, run_id, timeout_s=deliver.DELIVER_TIMEOUT_S
        )
        async with self._lock:
            if outcome.state not in deliver.COMMITTED:
                # ABORTED (preempt, stall) or ERROR: not a committed terminal.
                return {"proposal": picked["id"], "state": outcome.state, "kept": True}
            spoke = outcome.state == "FINAL"
            what = await asyncio.to_thread(
                deliver.respool_or_consume, self.store, picked["row"], spoke=spoke
            )
            if what == "consumed":
                self.counters.proposals_consumed += 1
            elif what.startswith("respooled") or what == "declined-out":
                self.counters.proposals_declined += 1
        return {
            "proposal": picked["id"],
            "row": picked["row"],
            "shape": picked["shape"],
            "state": outcome.state,
            "outcome": what,
            "ms": outcome.ms,
            "look": look["look"],
            "look_bearing_deg": look["bearing_deg"],
        }

    # ------------------------------------------------------ presence wakes

    def _leave_release(self, now: float) -> Any:
        """BRIEF 644 (decision 244, amends 489): the mute comes off only once he
        has been gone `MUTE_LEAVE_COOLDOWN_S` without a break.

        Derived from rows on every ordinary tick (`presence.due_leave`: the
        mute on, set before his last `person.leave`, no `person.enter` of his
        since, that leave old enough), nothing held in memory, so a restart
        inside the wait neither releases early nor loses the release. Once it
        has come off the mute reads off and the next tick reads nothing more,
        so the release is one row. Never raises.
        """
        if self.leave_unmute is None:
            return None
        from ..body.mute import MUTE_LEAVE_COOLDOWN_S

        due = presence.due_leave(self.store, now=now, after_s=MUTE_LEAVE_COOLDOWN_S)
        if due is None:
            return None
        wake, gone_s = due
        try:
            return self.leave_unmute(wake, gone_s=gone_s)
        except Exception:  # noqa: BLE001 - a release never costs the tick
            log.warning("presence: the mute release on leave row %s raised",
                        wake.row_id, exc_info=True)
            return None

    async def tick_presence(self) -> dict[str, Any]:
        """Task 31 Part B.6: perception's wakes, off the ledger, as turns.

        The job reads the perception rows past its cursor, decides each one by
        `presence.WAKES`, and marks every row it consumed with a delivery row
        and a cursor advance. It never calls `chat.send` and never writes
        another module's `state` row: a wake is `engine.submit(Turn(...,
        trigger="presence"))` at the priority `turn/states.py` has declared for
        it since task 11, which is 30 -- below every human utterance, above the
        proactive and ritual pushes.

        **Disabled is a real state, not a no-op.** With `presence_wakes` off the
        job reads and reports and consumes nothing, so the orchestrator can run
        perception's tick, see the row minted and still undelivered, and arm
        delivery afterwards knowing exactly what the first armed tick will find.

        **One speaking wake per tick.** The rest wait for the next spin
        `PRESENCE_S` later (task 143 item 2: one second, not ten); two greetings
        submitted into the same instant would be a
        `BUSY` drop for the second anyway, and the cursor stopping short is what
        keeps it a wake rather than a lost row.

        **TASK 35 PART F.1: THE CURSOR MOVES ON WHAT WAS SCANNED, NOT ONLY ON
        WHAT WAS CONSUMED.** The read returns every `source = "perception"` row
        past the cursor, and this consumer owns a minority of them. Until this
        part, a batch in which `parse` recognised nothing returned an empty list
        and this method returned without saving a cursor -- so `BATCH`
        consecutive unowned rows wedged the consumer permanently, which is what
        happened at id 34130 (one `wake_delivered`, 48 `tick_summary` rows over
        a quiet stretch, one `object.enter`). A batch that **read rows and
        parsed none** now saves the cursor to the high-water mark of what it
        scanned: those rows have been read and decided, and the decision is that
        they are not ours. A batch that read **no** rows leaves the cursor
        exactly where it is -- there is nothing behind it to skip, and
        `Batch.high_id` is 0 there, which would rewind the consumer to the
        start of the ledger.

        **TASK 35 PART F.5: THE JOB SAYS WHAT IT DID.** `mind_presence` is a
        quiet job (no `ledger` history row) and the scheduler discards a
        handler's return value (`scheduler.py:_run_capped` returns
        `SUCCESS, ""`), so "success" was the whole of the report for 25 hours of
        doing nothing. Every tick that scanned a row now logs how many it
        scanned and how many it consumed, and a tick that scanned rows and
        consumed none says so at WARNING.
        """
        now = self.now()
        enabled = self.config.presence_wakes
        async with self._lock:
            row = await asyncio.to_thread(presence.cursor, self.store)
            if not row:
                # First run in this store: adopt the present rather than walk
                # every perception row ever written (`presence.newest_id`).
                newest = await asyncio.to_thread(presence.newest_id, self.store)
                await asyncio.to_thread(
                    presence.save_cursor, self.store, now=now, last=newest, enabled=enabled
                )
                return {"initialised_at_id": newest, "enabled": enabled}
            after = int(row.get("last_id") or 0)
            batch = await asyncio.to_thread(
                presence.read_undelivered, self.store, after_id=after
            )
        wakes = batch.wakes
        self.counters.presence_scanned += batch.scanned
        # TASK 210 RULING 1: THE ROBOT WAKES ON THE ARRIVAL, NOT ON THE
        # GREETING -- and this sits ABOVE every early return below it on
        # purpose.
        #
        # Until 2026-10-16 the only way out of sleep on somebody walking in was
        # `gates.py`'s early rest wake, reached only by a `trigger="presence"`
        # TURN, which exists only if the wake row SPEAKS, which requires
        # `vocabulary` to render a name. Three consequences measured by gx10-1
        # (results 210 section 1): a stranger never woke the robot at all; Ryan
        # on the `anon:` rung never woke it either (0 of 98 `person.enter` rows
        # in a day carried an identity); and with `BRAIN_MIND_PRESENCE_WAKES`
        # off NOTHING woke it, because the knob gates the submit.
        #
        # So the wake is taken here, before the `enabled` check, before the
        # hold check and before `speaks` is consulted: `presence_wakes` keeps
        # its meaning for SPEECH and does not decide whether the robot may open
        # its eyes. It is `rest.wake`, not a stir, and it takes the turn gate's
        # own frame path (`GateStack.wake_now`) so the awake frame reaches the
        # body rather than waiting up to `WATCH_PERIOD_S` (20 s) for the rest
        # watcher's next tick to notice.
        #
        # ONE CALL PER TICK whatever the batch holds: the scalar's `wake` is
        # idempotent within a tick and the frame's change gate would drop the
        # second frame anyway, so a burst of arrivals is one wake and one
        # frame, not one each.
        arrivals = [w for w in wakes if presence.arrival_subject(w.kind) is not None]
        #: BRIEF 364: a NAMED arrival is `mind_say`'s first trigger. Noted on
        #: the wake row, before every early return below, for the rest wake's
        #: reason: whether the robot greets is a speech question, and whether
        #: it has something of its own to bring up later is not. An unnamed
        #: arrival (a roster key, not a `NAME_RE` name) names nobody.
        for wake in arrivals:
            subject = presence.arrival_subject(wake.kind)
            if subject and presence.NAME_RE.fullmatch(subject):
                try:
                    self.say_task.note_arrival(subject, wake.at)
                except Exception:  # noqa: BLE001 - a note never costs the consumer
                    log.warning("presence: the arrival was not noted for mind_say",
                                exc_info=True)
        #: BRIEF 459 (4): AN ANONYMOUS NEW PID BESIDE A NAMED PERSON DOES NOT
        #: WAKE IT. His own face under changed light has minted most of them
        #: (memory of 2026-09-26), so an unnamed arrival while somebody NAMED
        #: is present is held; a named arrival (his return after his own
        #: absence) and an unnamed one into an empty room wake as before.
        if arrivals and self.arrival_wake is not None and not any(
                presence.NAME_RE.fullmatch(presence.arrival_subject(w.kind) or "")
                for w in arrivals):
            try:
                named_here = await asyncio.to_thread(
                    self.say_task.known_present, self.say_task.now())
            except Exception:  # noqa: BLE001 - a read never costs the consumer
                log.warning("presence: the named-present read raised", exc_info=True)
                named_here = []
            if named_here:
                self.counters.presence_rest_wake_held_named += 1
                arrivals = []
        if arrivals and self.arrival_wake is not None:
            try:
                self.arrival_wake("presence")
            except Exception:  # noqa: BLE001 - a wake never costs the consumer
                log.warning("presence: the arrival rest wake raised", exc_info=True)
            else:
                self.counters.presence_rest_woke += 1
        pending = [w for w in wakes if w.speaks]
        if not enabled:
            if pending:
                log.info(
                    "presence: %d undelivered wake(s) and delivery is disabled "
                    "(BRAIN_MIND_PRESENCE_WAKES); nothing consumed, oldest %s",
                    len(pending), pending[0].kind,
                )
            # The cursor does not move while delivery is disabled, wedge or no
            # wedge: "read, report, consume nothing" is what the orchestrator
            # arms against, and the rows are meant to still be there when it does.
            return {"skipped": "disabled", "scanned": batch.scanned, "consumed": 0,
                    "undelivered": len(wakes), "would_wake": len(pending),
                    "after_id": after}
        if not wakes:
            if not batch.scanned:
                return {"scanned": 0, "undelivered": 0, "consumed": 0, "enabled": True}
            # Part F.1: rows were read and none of them are ours. They have been
            # decided; the cursor goes past them or it never moves again.
            async with self._lock:
                await asyncio.to_thread(
                    presence.save_cursor, self.store, now=now, last=batch.high_id,
                    enabled=True, scanned=batch.scanned,
                )
            log.info(
                "presence: scanned %d perception row(s) past id %d, none of them this "
                "consumer's; cursor advanced to %d (task 35 Part F.1)",
                batch.scanned, after, batch.high_id,
            )
            return {"scanned": batch.scanned, "undelivered": 0, "consumed": 0,
                    "after_id": after, "advanced_to": batch.high_id}
        if pending and self.held():
            # The ambient rule (task 14 Part D): a wake waits while the robot is
            # speaking. Nothing is consumed, so the next spin sees it again.
            self._hold.note_held(PRESENCE_JOB)
            return {"skipped": "held", "scanned": batch.scanned, "consumed": 0,
                    "undelivered": len(wakes)}

        consumed = 0
        spoke: dict[str, Any] | None = None
        last = after
        stopped_early = False
        for wake in wakes:
            if not wake.speaks:
                why = f"{wake.event} does not wake" if not wake.kind else "unknown wake kind"
                await asyncio.to_thread(
                    presence.record, self.store, wake, now=now, spoke=False, why=why
                )
                #: BRIEF 392 (2): an enter or a leave of a named person is a
                #: sighting, stamped on `mind.people` as it is consumed.
                if await asyncio.to_thread(presence.note_sighting, self.store, wake):
                    self.counters.presence_sightings += 1
                #: BRIEF 489's release on his leave is no longer here: 644
                #: moved it to the ordinary tick, ten minutes after the leave.
                last, consumed = wake.row_id, consumed + 1
                continue
            age = now - wake.at
            if age > presence.MAX_AGE_S:
                self.counters.presence_stale += 1
                await asyncio.to_thread(
                    presence.record, self.store, wake, now=now, spoke=False,
                    why=f"stale by {age - presence.MAX_AGE_S:.0f}s",
                )
                last, consumed = wake.row_id, consumed + 1
                continue
            # TASK 133 PART B: THE ONE PLACE A NAME-ASK IS ACTIONED, and the
            # last line before the turn is built. It is here and not in
            # `vocabulary` because `vocabulary` writes the sentence -- it is
            # `submit` that makes the robot say it, and the rule is about
            # speaking. `arrival:*` never reaches this branch:
            # `dwell_kind_pid` returns None for every kind but
            # `unknown:<pid>:dwell`.
            #
            # THE ROW IS WRITTEN AND THE WAKE IS CONSUMED on a refusal. Not
            # held: a wake the room cannot confirm now will not be confirmable
            # later (the frame only gets older), so leaving it on the cursor
            # would re-ask the same question every tick until `MAX_AGE_S`. The
            # refusal's reason goes on the `wake_delivered` row, which is where
            # "the rule refused and why" is read from -- counts and kinds, never
            # words, and NO new counter: `/health` already shows `woke` against
            # `seen`, and a rule refusing everything shows there as the gap.
            if self.config.presence_confirm:
                pid = presence.dwell_kind_pid(wake.kind)
                if pid is not None:
                    # TASK 219 STEP 4(b): THE ONE READER. This called
                    # `presence.read_room`, a second spelling of this function
                    # that is now gone. STALE ROW HERE: `name_ask_allowed`
                    # refuses the ask (`room row <n>s old`), the wake is
                    # consumed and the refusal's reason lands on the
                    # `wake_delivered` row -- it never reads a frozen census as
                    # a stranger standing there.
                    room = await asyncio.to_thread(gates_mod.read_room, self.store)
                    verdict = presence.name_ask_allowed(room, pid=pid, now_wall=now)
                    if not verdict.allow:
                        log.info("presence: name-ask refused (%s); wake %s consumed, "
                                 "not spoken", verdict.why, wake.kind)
                        await asyncio.to_thread(
                            presence.record, self.store, wake, now=now, spoke=False,
                            why=f"unconfirmed: {verdict.why}",
                        )
                        last, consumed = wake.row_id, consumed + 1
                        continue
            #: BRIEF 357: AN ARRIVAL INTO A CONVERSATION IS NOT GREETED. Live
            #: at 01:15Z on 2026-11-01 he said "here robot" a second after the
            #: wake was minted, the robot answered, and the greeting was then
            #: admitted into the conversation he had opened. The question is
            #: the gate stack's (`arrival_in_conversation`), read from what it
            #: holds -- no store query. The wake is CONSUMED, with its row
            #: saying why, and `step_arrival` is not stepped: the greeting is
            #: not owed. Everything else the wake feeds is untouched -- the
            #: rest wake above has already fired, and 352's inner-life arm
            #: reads the wake row itself, not this delivery.
            if presence.arrival_subject(wake.kind) and self.addressing_in_conversation:
                try:
                    busy = self.addressing_in_conversation()
                except Exception:  # noqa: BLE001 - fail toward today's greeting
                    log.warning("presence: the conversation check raised; "
                                "greeting as before", exc_info=True)
                    busy = None
                if busy:
                    log.info("presence: arrival %s consumed, not spoken: %s (%s)",
                             wake.kind, presence.ALREADY_IN_CONVERSATION, busy)
                    self.counters.presence_greet_skipped_in_conversation += 1
                    await asyncio.to_thread(
                        presence.record, self.store, wake, now=now, spoke=False,
                        why=presence.ALREADY_IN_CONVERSATION,
                        reason=presence.ALREADY_IN_CONVERSATION,
                    )
                    last, consumed = wake.row_id, consumed + 1
                    continue
            if self.engine is None:
                stopped_early = True
                break
            turn = presence.turn_for(wake, session_id=self.config.session_id)
            #: **BRIEF 474: THE GREETING TURNS TO THE LISTENER FIRST.** After
            #: every refusal above and BEFORE the submit, so the look is
            #: commanded before the first word: the arrival's `id:<Name>`, or
            #: the stranger's `anon:<pid>` for the name-ask (`listener_of`).
            #: Held by the relay's claim until this run's speech end; a wake
            #: the engine did not admit releases it at once.
            look = await self._address(presence.listener_of(wake.kind))
            run_id, admission = await self.engine.submit(turn)
            self._addressed(look, run_id)
            verdict = getattr(admission, "value", str(admission))
            #: 228 STEP 1b, OPENER 2. **ONLY ON A RUN**, and only for an
            #: arrival: `run_id is None` means the engine did not admit the
            #: greeting, so nothing was said and there is no conversation to
            #: open. The subject comes from the WAKE's kind through
            #: `arrival_subject`, the one declaration of what an arrival is,
            #: and never from `turn` -- the greeting reaches the engine with
            #: `via=None` and a NULL `turns.source` (brief 163), so a state
            #: machine taking its person from the turn would open with
            #: nobody.
            subject = presence.arrival_subject(wake.kind)
            if run_id is not None and subject and self.addressing_arrival is not None:
                try:
                    self.addressing_arrival(subject)
                except Exception:  # noqa: BLE001 - a greeting outlives its bookkeeping
                    log.warning("presence: the arrival did not open addressing",
                                exc_info=True)
            await asyncio.to_thread(
                presence.record, self.store, wake, now=now, spoke=run_id is not None,
                why="submitted" if run_id is not None else "not admitted",
                run_id=run_id, admission=verdict, look=look,
            )
            last, consumed = wake.row_id, consumed + 1
            self.counters.presence_woke += 1
            spoke = {"wake": wake.kind, "event": wake.event, "run_id": run_id,
                     "admission": verdict}
            stopped_early = True
            break  # one speaking wake per tick; the rest are the next spin's

        if not stopped_early and consumed == len(wakes):
            # Every row this batch scanned has been decided, including the
            # unowned ones trailing the last wake. Part F.1 again: leaving the
            # cursor on the last OWNED row makes the next tick re-read the tail,
            # and a tail of `BATCH` unowned rows is the wedge in miniature.
            last = max(last, batch.high_id)
        self.counters.presence_seen += consumed
        if consumed:
            async with self._lock:
                await asyncio.to_thread(
                    presence.save_cursor, self.store, now=now, last=last, enabled=True,
                    consumed=consumed, scanned=batch.scanned,
                )
        # Part F.5. INFO when it did something, WARNING when it read rows it owns
        # and consumed none of them -- the shape the wedge would have printed.
        report = (
            "presence: scanned %d row(s) past id %d, consumed %d, spoke %s; cursor at %d"
        )
        args = (batch.scanned, after, consumed,
                (spoke or {}).get("wake") or "nothing", last if consumed else after)
        if consumed:
            log.info(report, *args)
        else:
            log.warning(report + " -- nothing consumed", *args)
        return {"scanned": batch.scanned, "consumed": consumed, "woke": spoke,
                "pending": len(wakes) - consumed}

    # -------------------------------------------------------------- health

    def _rituals_health(self) -> dict[str, Any]:
        """BRIEF 392 (4): `rituals.raise_health`, or the reason it is absent."""
        try:
            from mind import rituals as mind_rituals

            return mind_rituals.raise_health(self.store)
        except Exception as exc:  # noqa: BLE001 - a surface never costs /health
            return {"error": f"{type(exc).__name__}: {exc}"}

    def health(self) -> dict[str, Any]:
        now = self.now()
        appraisal = read_state(self.store, "mind.appraisal") or {}
        loop_row = read_state(self.store, LOOP_STATE) or {}
        spool = deliver.read_spool(self.store, now)
        need = read_state(self.store, residents.NEED_STATE) or {}
        return self._without_fossils({
            "enabled": self.config.enabled,
            "appraiser": {
                "tier": self.config.appraiser.tier,
                "priority": self.config.appraiser.priority,
                "timeout_s": self.config.appraiser.timeout_s,
                "max_tokens": self.config.appraiser.max_tokens,
            },
            "last_appraisal": {
                "at": appraisal.get("at"),
                "age_s": (
                    round(now - as_float(appraisal.get("ts")), 1) if appraisal.get("ts") else None
                ),
                # D-D2: `tier` is the model tier the call ran on, `route` is
                # the verdict (`hold`, `note`, `feel`, `act`). Before task 14
                # Part D.10 this key carried the verdict under the tier's name.
                "tier": appraisal.get("tier"),
                "route": appraisal.get("route"),
                "why": appraisal.get("why"),
                "salience": (appraisal.get("appraisal") or {}).get("salience"),
                "drive": (appraisal.get("appraisal") or {}).get("drive"),
                "latency_ms": (appraisal.get("telemetry") or {}).get("latency_ms"),
                #: BRIEF 705: STALE past the appraiser's own period.
                **{k: v for k, v in freshness.staleness(
                    appraisal.get("ts"), now=now,
                    period_s=freshness.APPRAISAL_PERIOD_S).items() if k != "age_s"},
            },
            "last_tick": {"at": loop_row.get("at"), "state": loop_row.get("state")},
            "proposals": {
                "pending": {row: rec.get("id") for row, rec in spool.items()},
                "made": self.counters.proposals_made,
                "delivered": self.counters.proposals_delivered,
                "consumed": self.counters.proposals_consumed,
                "declined": self.counters.proposals_declined,
                #: TASK 171's FOLLOW-UP. Two numbers, never one: `asleep` is
                #: ticks this process refused for sleep, `asleep_unreadable`
                #: ticks where the predicate could not be read and the loop
                #: went ahead. A 0 in the first with a non-zero second is an
                #: instrument that is not working, which a single counter
                #: reads as a robot that is never asleep.
                "asleep": self.counters.asleep_skips,
                "asleep_unreadable": self.counters.asleep_reads_failed,
            },
            #: BRIEF 705: and its age against the residents' period, STALE past it.
            "need_lane": {"lane": need.get("lane"), "bands": need.get("bands"),
                          **freshness.staleness(need.get("ts"), now=now,
                                                period_s=freshness.NEED_LANE_PERIOD_S),
                          #: and what the connection level was walked from
                          #: (the drives row's `social_sources`; None absent).
                          "social_sources": self._social_sources()},
            #: BRIEF 706: the rhythm's age (since the end of its newest folded
            #: day), STALE past two nights and the window; how many days it has
            #: folded and how many samples the newest was folded from.
            "rhythm": freshness.rhythm_marks(
                read_state(self.store, rhythm_engine.BASELINE_STATE), now=now),
            # Task 31 Part B.6. `enabled` is the arming flag; `last_id` is the
            # ledger cursor, so "is perception's wake being read" and "is it
            # being delivered" are two visible facts and not one.
            "presence_wakes": {
                "enabled": self.config.presence_wakes,
                # TASK 133 PART B: whether the name-ask rule is armed, beside
                # whether delivery is. Two knobs, two visible facts -- the
                # `enabled`/`last_id` rule one line down, applied again.
                "confirm": self.config.presence_confirm,
                "last_id": (read_state(self.store, presence.CURSOR_STATE) or {}).get("last_id"),
                "at": (read_state(self.store, presence.CURSOR_STATE) or {}).get("at"),
                # Part F.5: `scanned` beside `seen`. A `scanned` that climbs
                # while `seen` stands still is the wedge, on `/health`.
                "scanned": self.counters.presence_scanned,
                "seen": self.counters.presence_seen,
                "woke": self.counters.presence_woke,
                "stale": self.counters.presence_stale,
                #: BRIEF 357: arrivals consumed unspoken into a conversation.
                "greet_skipped_in_conversation":
                    self.counters.presence_greet_skipped_in_conversation,
                #: BRIEF 392: enters and leaves stamped as `last_seen`.
                "sightings": self.counters.presence_sightings,
            },
            # Task 14 Part D: the yield valve, set by the voice gateway's two
            # signals and read by the scheduler at every ambient job's fire.
            # `held_by` says which consumer yielded and how often.
            "hold": self._hold.health(),
            #: BRIEF 173 STEP 2: what this process registered and what it
            #: withheld, BY NAME. Lists and not counts, because the name is the
            #: whole of what a reader needs, and two lists rather than one
            #: because "registered" alone cannot say whether a missing job was
            #: withheld deliberately or failed to register (`attach` logs the
            #: second case at WARNING and it lands in neither list).
            "jobs": {
                "registered": list(self.registered_jobs),
                "superseded": list(self.superseded_names),
            },
            # TASK 100 E.2.3: the five reflective faculties' own block --
            # their knobs, their phases, their stamps and, the point of the
            # part, the per-outcome counters that say whether a faculty is
            # firing or declining and why.
            #: 318: the picker's knobs, the row in force and the body
            #: signature under it. The knobs come off `MindConfig`, which
            #: `from_env` read from THIS child's environment, so the surface
            #: says what the running process is doing.
            "activities": (self.activities_task.health()
                           if self.activities_task is not None else
                           {"enabled": False,
                            "music_enabled": self.config.activities_music}),
            #: TASK 311: **THE KNOB, ON THE SURFACE THAT IS READ FROM THE
            #: RUNNING CHILD.** CLAUDE.md's evidence rule: "a knob's state is
            #: read from the running child (`/health`, environ), never a
            #: brief or a default". `BRAIN_MIND_EXPECTATION` is absent from
            #: the brain child's environ when it takes the code default, so
            #: without this line the only way to establish what the robot is
            #: running is to re-run `from_env` by hand -- which is exactly the
            #: position task 100 D was written against for the reflective set.
            #: One field, because it is one knob with two consumers.
            "expectation": {"enabled": self.config.expectation},
            #: BRIEF 317: the autobiography's recall-on-request knob, on the
            #: surface read from the running child, for `expectation`'s own
            #: reason one line up.
            "story_recall": {"enabled": self.config.story_recall},
            #: TASK 324: **THE KNOB, ON THE SURFACE READ FROM THE RUNNING
            #: CHILD.** CLAUDE.md's evidence rule: a knob's state is read from
            #: the running child, never a brief or a default -- and
            #: `BRAIN_MIND_GOALS` is ABSENT from the brain child's environ when
            #: it takes the code default, so without this line establishing
            #: what the robot is running would mean re-running `from_env` by
            #: hand. One field, because it is one knob with four consumers (the
            #: ORDER-46 faculty, the self block's line 11, `mood.focus_goal`
            #: and this agenda writer).
            #: BRIEF 454: and the reach-out budget with the Self hint it gates,
            #: so the hint is read from the running child. NESTED: no
            #: `HEALTH_WRITES` entry (`row_keys.HEALTH_MIND_GOALS_KEYS`).
            "goals": {"enabled": self.config.goals, "reach_out": self._reach_out_health()},
            #: BRIEF 325: **THE KNOB AND THE LEARNED NUMBERS, ON THE SURFACE
            #: READ FROM THE RUNNING CHILD.** `enabled` for CLAUDE.md's evidence
            #: rule (a knob's state is read from the child, never a brief or a
            #: default, and `BRAIN_MIND_MOTIVE_GAINS` is ABSENT from the environ
            #: when it takes the code default); `origins` because a gain that
            #: moved and a gain that is still held read the same in every other
            #: instrument, and `held` beside `rows` is the only thing that tells
            #: them apart. ABSENT until the first nightly pass writes the row.
            "motive_gains": self._motive_gains_health(),
            #: BRIEF 338: **WHAT THE GROWTH NEED WAS READ FROM, ON THE SURFACE
            #: READ FROM THE RUNNING CHILD.** `competence` has been 0.0 on
            #: every row the robot has ever written, and rule 103 makes
            #: "nothing to read" and "progressed just now" the same number, so
            #: the levels alone cannot say which one the box is in. The trio
            #: answers it: all zero with a null stamp is an EMPTY read, any
            #: non-zero count is a measurement. Off the drives row and not
            #: recomputed, so it is the same reading the level was computed
            #: from.
            "drives": self._drives_health(),
            "reflective": self._reflective_health(),
            #: BRIEF 510: the scrobbler, and its link to Roon as `link`:
            #: linked, unlinked or unauthorised. A NESTED key, so no
            #: `HEALTH_WRITES` entry. None before `attach` registered it.
            "music": self._music_health(),
            #: BRIEF 364: what the robot was asked it wants to say, and what
            #: it answered -- the four states apart, and the last ask's age.
            #: A NESTED key, so no `HEALTH_WRITES` entry.
            "say": self.say_task.health(),
            #: BRIEF 369 (5): the topics' counts and the top five by work.
            #: A NESTED key, so no `HEALTH_WRITES` entry.
            "topics": self._topics_health(),
            #: BRIEF 450 (6): the interest row's counts, its top three and
            #: the last pass's date (`interests.health`). NESTED: no
            #: `HEALTH_WRITES` entry (`row_keys.HEALTH_MIND_INTERESTS_KEYS`).
            "interests": self._interests_health(),
            #: BRIEF 422 (4): `day` -- the robot's day the last episodic pass
            #: selected its rows by, with the bounds it used. A NESTED key, so
            #: no `HEALTH_WRITES` entry.
            "episodic": self._episodic_health(),
            #: BRIEF 368: the item count and every subject family held down
            #: now, with its state, step and next-eligible time. NESTED: no
            #: `HEALTH_WRITES` entry.
            "agenda": self._agenda_health(),
            #: BRIEF 392 (4): ritual raises, and the ones refused because the
            #: ritual's condition no longer held. NESTED: no `HEALTH_WRITES`.
            "rituals": self._rituals_health(),
            #: BRIEF 370 (4): the open enrichment goal (kind, steps done of
            #: planned, age) and the counts of created, advanced, completed,
            #: set aside and refused plans. A NESTED key: no `HEALTH_WRITES`.
            "relief": self._relief_health(),
            #: BRIEF 342: the eyes' knob, state and counters, off the running
            #: child.
            #: BRIEF 352: passes by trigger, `arrival` among them.
            #: BRIEF 381: the seen-activity ledger -- what HE is seen doing,
            #: not the robot's own `activities` above -- its size, the days
            #: not yet folded, and today's judgments against the caps. NESTED:
            #: no `HEALTH_WRITES` entry.
            "activity": self._activity_health(),
            #: BRIEF 408: the doings refused as a description of a person, all
            #: time and today. NESTED: no `HEALTH_WRITES` entry.
            "seen_activity": self._seen_activity_health(),
            "inner_life": {"eyes": self._eyes_health(),
                           "triggers": self._trigger_health(),
                           #: BRIEF 380: the scene trigger's floor, gap, cap
                           #: and counters.
                           "scene": self._scene_health(),
                           #: BRIEF 413: arrivals suppressed and unborne,
                           #: topics held back, the last arrival verdict.
                           #: NESTED: no `HEALTH_WRITES` entry.
                           **self._arrival_health(),
                           #: BRIEF 429 (5): rows written with
                           #: `source='inner_life'` since boot. NESTED:
                           #: declared as `HEALTH_MIND_INNER_LIFE_ADDS`.
                           **self._rows_sourced_health(),
                           #: BRIEF 465 (4): the robot-day's passes that
                           #: spoke instead of thinking. NESTED: declared
                           #: as `HEALTH_MIND_INNER_LIFE_ADDS`.
                           **self._spoke_instead_health()},
            "counters": self.counters.as_dict(),
            "last_error": self.last_error,
        })

    def _relief_health(self) -> dict[str, Any]:
        """BRIEF 370 (4): `/health.mind.relief`, off `state.mind.goals`."""
        from mind import goals

        try:
            return goals.enrichment_health(self.store, self.now())
        except Exception:  # noqa: BLE001 - /health never raises for a block
            log.warning("mind: the relief health could not be read", exc_info=True)
            return {"open": None, **{k: None for k in goals.COUNT_KEYS}}

    def _agenda_health(self) -> dict[str, Any]:
        """BRIEF 368: `/health.mind.agenda`, off `state.mind.agenda` alone."""
        from mind import agenda

        try:
            return agenda.health(self.store, now=self.now(),
                                 tz=str(getattr(self.config, "tz", "") or "")
                                 or agenda.DEFAULT_TZ)
        except Exception:  # noqa: BLE001 - /health never raises for a block
            log.warning("mind: the agenda health could not be read", exc_info=True)
            return {name: None for name in agenda.HEALTH_KEYS}

    def _episodic_health(self) -> dict[str, Any]:
        """BRIEF 422 (4): `/health.mind.episodic` -- `day.robot_day` and the
        `start`/`end` bounds (`daynotes.note_day_bounds`) the last pass used.

        READ FROM `state.mind.episodic`, which the nightly pass writes; an
        absent row reads `day` as None.
        """
        from mind import episodic

        try:
            return episodic.health(self.store)
        except Exception:  # noqa: BLE001 - /health never raises for a block
            log.warning("mind: the episodic health could not be read", exc_info=True)
            return {name: None for name in episodic.HEALTH_KEYS}

    def _topics_health(self) -> dict[str, Any]:
        """BRIEF 369 (5): `/health.mind.topics` -- live, worked, raisable,
        raised, rederived, joined and merged counts and the top five by work.

        READ FROM `state.mind.topics`, which `topics.agenda_items` renders on
        every collect, never by scanning the curiosity rows per request (the
        `_drives_health` rule). An absent row reads every key as None.
        """
        from mind import topics

        try:
            return topics.health(self.store)
        except Exception:  # noqa: BLE001 - /health never raises for a block
            log.warning("mind: the topics health could not be read", exc_info=True)
            return {name: None for name in topics.HEALTH_KEYS}

    def _eyes_health(self) -> dict[str, Any]:
        from .inner_life import eyes_health

        return eyes_health(self)

    def _activity_health(self) -> dict[str, Any]:
        """BRIEF 381: `/health.mind.activity`, off the two seen-activity rows."""
        try:
            return seen_activity_engine.health(self.store, self.now(), tz=self.config.tz)
        except Exception:  # noqa: BLE001 - /health never raises for a block
            log.warning("mind: the seen-activity health could not be read", exc_info=True)
            return {k: None for k in seen_activity_engine.HEALTH_FIELDS}

    def _seen_activity_health(self) -> dict[str, Any]:
        """BRIEF 408: `/health.mind.seen_activity`, off the day row."""
        try:
            return seen_activity_engine.seen_activity_health(self.store, self.now(),
                                                             tz=self.config.tz)
        except Exception:  # noqa: BLE001 - /health never raises for a block
            log.warning("mind: the seen-activity refusals could not be read", exc_info=True)
            return dict.fromkeys(seen_activity_engine.SEEN_ACTIVITY_HEALTH_FIELDS)

    def _scene_health(self) -> dict[str, Any]:
        from .inner_life import scene_health

        return scene_health(self)

    def _arrival_health(self) -> dict[str, Any]:
        from .inner_life import arrival_health

        return arrival_health(self)

    def _interests_health(self) -> dict[str, Any]:
        """BRIEF 450 (6): `interests.health`, which never raises."""
        from mind import interests

        return interests.health(self.store)

    def _reach_out_health(self) -> dict[str, Any] | None:
        """BRIEF 454 -> 477: `{budget, pressure, hint, conditions}`, None when unreadable."""
        from mind import reach_out

        from ..room_sight import ROOM_FRESH_S

        try:
            return reach_out.health(self.store, now=self.now(), room_fresh_s=ROOM_FRESH_S,
                                    tz=self.config.tz)
        except Exception:  # noqa: BLE001 - a health read never costs /health
            log.warning("mind: the reach-out row could not be read", exc_info=True)
            return None

    def _spoke_instead_health(self) -> dict[str, int]:
        from .inner_life import spoke_instead_health

        return spoke_instead_health(self)

    def _rows_sourced_health(self) -> dict[str, int]:
        from .inner_life import rows_sourced_health

        return rows_sourced_health(self)

    def _trigger_health(self) -> dict[str, int]:
        from .inner_life import trigger_health

        return trigger_health(self)

    def _social_sources(self) -> dict[str, Any]:
        """BRIEF 705: `state.mind.drives.social_sources`, or both keys None.

        `{"samples": 0, "newest_at": None}` is a MEASURED empty read (no
        presence evidence; the connection level is 0 by absence); None is a
        row from before 705 or no row. Off the row, not recomputed."""
        social = (read_state(self.store, residents.DRIVES_STATE) or {}).get("social_sources")
        if not isinstance(social, dict):
            return {"samples": None, "newest_at": None}
        return {"samples": social.get("samples"), "newest_at": social.get("newest_at")}

    def _drives_health(self) -> dict[str, Any]:
        """`/health.mind.drives`: the growth need's two counts and its stamp.

        READ FROM `state.mind.drives`, which `residents.drives_tick` writes,
        and NOT by calling `drives.read_growth` here: `/health` is served on
        every `curl` and a store read per request would be a second reading of
        the quantity at a different instant from the level it is published
        beside -- the fault the row field exists to prevent.

        A row with no `growth_sources` (a box that has not ticked yet, or one
        running code older than 338) reads all three as `None`, which is ABSENT
        and not a zero: `{"goals": 0, "curiosities": 0}` is a MEASURED empty
        ledger and the two must not print the same. A NESTED key, so no
        `HEALTH_WRITES` entry -- that surface is asserted equal to
        `Brain.health()`'s TOP-LEVEL keys.
        """
        sources = (read_state(self.store, residents.DRIVES_STATE) or {}).get(
            "growth_sources")
        if not isinstance(sources, dict):
            return {"goals": None, "curiosities": None, "newest_at": None}
        return {"goals": sources.get("goals"),
                "curiosities": sources.get("curiosities"),
                "newest_at": sources.get("newest_at")}

    def _motive_gains_health(self) -> dict[str, Any]:
        """`/health.mind.motive_gains`: the knob, and each origin's gain and rows.

        NOT gated on the knob -- the faculty writes either way (brief 325), so
        this has to be able to say what the night folded beside whether the
        reader is spending it. A NESTED key, so no `HEALTH_WRITES` entry: that
        surface is asserted equal to `Brain.health()`'s TOP-LEVEL keys.
        """
        origins: dict[str, Any] = {}
        for origin, cell in (motive_gains_engine.published(self.store) or {}).items():
            if not isinstance(cell, dict):
                continue
            origins[str(origin)] = {"gain": cell.get("gain"),
                                    "rows": cell.get("rows"),
                                    "held": cell.get("held")}
        return {"enabled": self.config.motive_gains, "origins": origins}

    def _without_fossils(self, block: dict[str, Any]) -> dict[str, Any]:
        """`block` minus every `FIELD_JOB` field this process cannot write. 217.

        **BUILD-THEN-PRUNE, NOT THREE CONDITIONALS IN THE LITERAL.** The dict
        above is ninety lines and the rule is one sentence; pruning here keeps
        the rule in one place a reader and a test can both find, and the cost
        is a `state` read whose value is then dropped.

        TWO REASONS A FIELD IS DROPPED, and they are different facts:
        the job is SUPERSEDED (nothing can write the row again, which is 217's
        whole subject), or `attach` ran and did not register the job at all
        (`attach` logs that at WARNING and the job appears in neither list, so
        without this clause a registration failure would leave the same frozen
        field with no `jobs.superseded` entry to explain it).

        **THE SUPERSEDED SET IS READ FROM `superseded_names`, THE SAME LIST
        `jobs.superseded` PUBLISHES, AND NOT FROM `superseded_jobs()`.** The two
        answer different questions -- what `attach` WITHHELD against what the
        config DECLARES -- and the first cut pruned on the declaration while the
        surface showed the measurement, so an unattached loop dropped the field
        and published an empty `superseded` list: the absence and its reason
        disagreeing on one surface, which is the two-spellings fault inside the
        fix for a surface that lies. One spelling, so a reader who misses a
        field finds the job in the list beside it.

        `registered_jobs` EMPTY MEANS NOT ATTACHED YET, not "nothing is
        registered": before `attach` the fields publish, because a loop built
        and never attached has not had a chance to write anything and its
        `/health` is a unit-test shape rather than the robot's surface. The
        zero-that-means-absent family, declared rather than left to a reader.
        """
        superseded = set(self.superseded_names)
        #: `field` is `dataclasses.field` at module scope (:57), so the loop
        #: variable is named for the thing it is: a dotted path on the block.
        for dotted, job in FIELD_JOB.items():
            if job not in superseded and (
                    not self.registered_jobs or job in self.registered_jobs):
                continue
            path = dotted.split(".")
            target = block
            for part in path[:-1]:
                nxt = target.get(part)
                if not isinstance(nxt, dict):
                    target = {}
                    break
                target = nxt
            target.pop(path[-1], None)
        return block

    def _music_health(self) -> dict[str, Any] | None:
        """BRIEF 510: `MusicJobs.health()`, so an eight-day silence is seen."""
        jobs = getattr(self, "music", None)
        if jobs is None:
            return None
        try:
            return jobs.health()
        except Exception:  # noqa: BLE001 - a health reader never kills /health
            log.warning("mind: the music health could not be read", exc_info=True)
            return {"error": "unreadable"}

    def _reflective_health(self) -> dict[str, Any] | None:
        """`/health.mind.reflective`, or `None` before the jobs are attached.

        **That key did not exist until TASK 100 E.2.3, although
        `ReflectiveJobs.health`'s own docstring has named it since task 18.**
        `register_jobs` leaves the object on this loop as `.reflective` and
        nothing in the tree ever called its `health()`: it was reachable only
        from a test. So the counters E.2.3 adds -- the operator-facing half of
        a part written because a tier outage read as `success` -- would have
        been invisible to the operator without this reader. CLAUDE.md's rule,
        pointed at a docstring rather than at a field: a docstring that names
        a caller is checked for a caller that exists.

        `None` rather than an omitted key when the loop has no reflective jobs
        (`BRAIN_MIND_LOOP=1` between `_build_mind` and `attach`, and every unit
        test of the loop alone), because "not attached yet" and "attached and
        idle" are different answers.
        """
        jobs = getattr(self, "reflective", None)
        if jobs is None:
            return None
        try:
            return jobs.health()
        except Exception:  # noqa: BLE001 - a health reader never kills /health
            log.warning("mind: the reflective health could not be read", exc_info=True)
            return {"error": "unreadable"}

    # -------------------------------------------------------------- wiring

    #: **THE ARMING GRAPH: for each `schedule=None` job, EVERY job that can arm
    #: it.** Declared rather than derived at runtime, and
    #: `test_mind_loop.py::test_the_arming_graph_matches_the_SOURCE` reads the
    #: `_arm(` call sites out of this module and asserts this map against them,
    #: so a new arming site or a new armed job reds the suite instead of
    #: silently changing what a knob orphans (the declared-not-derived rule,
    #: task 171's wake tuple in another file).
    #:
    #: WHY IT EXISTS (gx10-1's live read, 2026-10-14; brief 173): `mind_propose`
    #: is armed ONLY by an `act` verdict inside `tick_appraise`, and
    #: `superseded_jobs()` removes `mind_appraise` under
    #: `BRAIN_SOCIAL_MOMENT=1`. So from 2026-10-12T22:39:50Z the proposer stayed
    #: registered, armed, `last_status='success'` -- and could never fire again.
    #: Its last run is 2026-10-06T15:01:16.712Z, ten milliseconds after the last
    #: `act` verdict of all time. `quiet=True` means no ledger row and no error
    #: row, and job registration was published on no `/health` key, so the only
    #: detector was `jobs.updated_at` for `mind_appraise` being older than the
    #: current brain start. A registered job nothing can arm is a fault wearing
    #: a healthy `last_status`.
    #:
    #: **AND `mind_deliver` IS NOT ORPHANED, WHICH CORRECTS BRIEF 173's STEP 1**
    #: (it asks for `DELIVER_JOB` alongside `PROPOSE_JOB`): `_arm(DELIVER_JOB)`
    #: has two call sites and one of them is `tick_residents` (`:546`, on its
    #: own `due` path), which `superseded_jobs` leaves registered BY DESIGN --
    #: "the residents' bookkeeping is nobody's duplicate". Superseding it would
    #: take a hand that still exists. What is true of `mind_deliver` under the
    #: knob is that its spool goes empty once nothing proposes, which is a
    #: consequence and not an orphan.
    #: SELF-ARMS ARE NOT HANDS and are excluded: `run_propose` re-arms
    #: `mind_propose` on its own held path and `run_deliver` re-arms
    #: `mind_deliver`, but a job that only ever re-arms itself can never START,
    #: so a self-arm cannot keep a job alive once its real hands are gone. The
    #: source test subtracts them before comparing, and says so, because the
    #: first draft of this map had `PROPOSE_JOB` arming `mind_deliver` -- which
    #: the source refutes: `_arm(DELIVER_JOB)` is `tick_residents` and
    #: `run_deliver` and nothing else.
    ARMED_BY: dict[str, frozenset[str]] = {
        PROPOSE_JOB: frozenset({APPRAISE_JOB}),
        DELIVER_JOB: frozenset({RESIDENTS_JOB}),
        #: BRIEF 745 (3): an EARLY tick when the room row crosses its bound;
        #: soma keeps its own 600 s cadence, and `mind_residents` is never
        #: superseded, so this hand orphans nothing.
        SOMA_JOB: frozenset({RESIDENTS_JOB}),
    }

    def superseded_jobs(self) -> frozenset[str]:
        """The jobs the moment's gate replaces, or an empty set. TASK 136 D2.

        `BRAIN_SOCIAL_MOMENT=1` moves the routing decision to
        `brain/social/moment.py`: the gate there computes the drive from the same
        arithmetic (`mind/gate.py`, one spelling) and draws at most once per
        episode, so leaving `mind_route` and `mind_appraise` registered beside it
        would give the robot two deciders -- and the older one has no notion of an
        opening, a rung or a per-person refractory.
        
        EMPTY WHEN THE KNOB IS OFF, so `attach` registers exactly what it
        registered before this task. **"which is every box today" was true when
        this was written and is not: `BRAIN_SOCIAL_MOMENT=1` on gx10-1 since
        2026-10-1x**, which is how the orphaned arming hand above went
        unnoticed for eight days (gx10-1's read, 2026-10-14).
        """
        #: READ OFF `MindConfig`, which is a DECLARED field rather than a
        #: `getattr` default: a `getattr(config, "social_moment", False)` would
        #: read False for ever if the field were ever renamed, which is the
        #: reader-with-no-writer fault wearing a knob's clothes.
        if not self.config.social_moment:
            return frozenset()
        return self._with_orphans(frozenset({ROUTE_JOB, APPRAISE_JOB}))

    @classmethod
    def orphaned_jobs(cls, registered: Any) -> list[str]:
        """BRIEF 390: registered armed jobs with none of their hands registered."""
        have = set(registered)
        return sorted(job for job, hands in cls.ARMED_BY.items()
                      if job in have and hands and not (hands & have))

    @classmethod
    def _with_orphans(cls, removed: frozenset[str]) -> frozenset[str]:
        """`removed`, plus every armed job left with no hand to arm it.

        A fixed point rather than one pass, because an armed job can be another
        armed job's hand (`mind_propose` arms `mind_deliver`): one pass would
        leave a second-order orphan registered, which is the same fault one
        link along. The loop runs over `ARMED_BY`, which is at most a handful
        of entries, and terminates because each round either grows the set or
        stops.
        """
        out = set(removed)
        while True:
            orphans = {
                job for job, hands in cls.ARMED_BY.items()
                if job not in out and hands and hands <= out
            }
            if not orphans:
                return frozenset(out)
            out |= orphans

    async def tick_interpret(self) -> dict[str, Any]:
        """TASK 138 E3: one scene interpretation on Tier B, or the reason there was none.

        The scene and the opening come from the rows 131 writes -- this job reads
        them and never computes a scene of its own, because two spellings of one
        scene is how the two halves drift. An empty read is a REFUSAL with a reason
        (`nothing_to_read`), not an empty result.
        """
        from ..social import l4
        from ..social import rows as social_rows

        scene = await asyncio.to_thread(self._social_row, social_rows.SCENE_STATE)
        return await l4.interpret(self.gateway, self.store,
                                  enabled=self.config.social_interpret,
                                  scene=scene, opening=None, now=self.now())

    def _social_row(self, key: str) -> dict[str, Any] | None:
        """One `state` row's payload, or None. Read off the store, never cached: a
        cached scene is a scene that can be stale without saying so."""
        try:
            row = self.store.get("state", key)
        except Exception:  # noqa: BLE001 - a reading never costs the tick
            log.warning("mind: %s could not be read", key, exc_info=True)
            return None
        payload = (row or {}).get("json")
        return payload if isinstance(payload, dict) else None

    async def tick_agenda(self) -> dict[str, Any]:
        """TASK 137 E1: the agenda's collect, as a job.

        Asks the five faculties for their items, sweeps what expired, saves, and
        writes one `social` ledger row with the counts. No model call and no engine
        in the collect itself; BRIEF 730 (2): before it, the feed's preparation
        embeds each new title once and reads a kept story's article, as
        deferrable work inside part of the tick's wall cap.

        **The five are passed IN, not imported by `mind/agenda.py`** -- that module
        importing five faculties to call one function on each would make the
        agenda the thing that knows about every faculty, when the point is the
        reverse. They are imported INSIDE this call for the reason the reflective
        block below gives: a tree without one of them still attaches.

        One faculty raising does not stop the collect (`agenda.collect` counts the
        failures into its row), so a half-written faculty costs one origin's items
        and not the agenda.
        """
        from mind import (
            agenda,
            asked,
            becoming,
            correspond,
            expectation,
            feed,
            followups,
            found,
            goals,
            intentions,
            interests,
            position,
            pursuit,
            rituals,
            topics,
        )

        now = self.now()
        #: BRIEF 730 (2): THE FEED'S PREPARATION, before the collect and inside
        #: part of this tick's wall cap: new titles judged (each embedded
        #: once), the kept stories' articles read, off the voice path.
        from . import feed as feed_prep

        try:
            with job_meter.stage("feed_prep"):
                await asyncio.wait_for(
                    feed_prep.prep(self.store, self.gateway, now=now,
                                   config=self.camera_config),
                    timeout=feed_prep.PREP_BUDGET_S)
        except TimeoutError:
            log.info("agenda: the feed's preparation goes on at the next tick")
        #: **TASK 311: THE SIXTH WRITER, AND THE KNOB IS SPENT BY LEAVING IT
        #: OUT.** `personality.md` 2.4: rhythm's deviations and prediction's
        #: surprise "feed the agenda (6) and the inner life (4)". Off, the
        #: tuple is the five it was and `mind/expectation.py` is never called,
        #: which is the pre-311 agenda exactly -- rather than a writer that
        #: runs and returns nothing, which would read as a faculty with no
        #: items instead of a faculty that is off.
        #: The SIX are named in one literal and the knob SUBTRACTS, rather
        #: than the tuple being assembled from a condition: the set of
        #: faculties the agenda collects from is a fact about this tree that a
        #: reader (and `tests/rules/test_expectation_reaches_the_mind.py`,
        #: by AST) should be able to read off one line.
        #: **TASK 324: THE SEVENTH WRITER, AND ITS KNOB SUBTRACTS THE SAME
        #: WAY.** `personality.md` 6.1: "raising a goal with Ryan is an agenda
        #: item that needs a good moment and a bright mood". Off, the tuple is
        #: the six it was, `mind/goals.py` is never called, and
        #: `becoming.agenda_items` resumes offering the digest's `intentions`
        #: -- which is the pre-324 agenda exactly, and the reason that offer
        #: keys on the FACULTY'S REGISTRATION and not on this tuple.
        #: **BRIEF 369: `topics` REPLACES `loom` AND `reverie`.** Ryan's
        #: decision 142: a topic is worked on before it is brought up. Loom's
        #: and reverie's arms (and the inner life's IDEAs) are topics with no
        #: work on them yet, and `topics.agenda_items` is the one writer that
        #: turns a WORKED topic into an item -- so the two faculties no longer
        #: offer every live arm raw in the pass that armed it.
        #: BRIEF 449 (5): `pursuit`, the asked-route curiosity's one item.
        #: BRIEF 456: `correspond` IS THE EIGHTH. The nightly pass mints the
        #: night's note; this writer re-offers it so its shelf ends six hours
        #: after his first visit following the night (the ruling, not a
        #: clock's noon), and offers nothing once that passed.
        #: BRIEF 730 (1): `found` IS THE NINTH: what it looked up itself (a
        #: question resolved by search; a lookup right after a talk).
        #: BRIEF 730 (3): `followups`, his plans, ended events and the night's
        #: things to come back to, the tenth; (2) `feed`, the summariser's
        #: stories, the eleventh. BRIEF 752: `interests`, the twelfth: a top
        #: interest or strong taste with evidence this week.
        #: BRIEF 859: `asked`, the thirteenth: his ask that came to something,
        #: kept until told. BRIEF 867: `position`, the fourteenth: a view it
        #: worked out, told once when held and once after each change.
        writers: tuple[Any, ...] = (rituals, intentions, becoming, topics,
                                    expectation, goals, pursuit, correspond, found,
                                    followups, feed, interests, asked, position)
        if not self.config.expectation:
            writers = tuple(w for w in writers if w is not expectation)
        if not self.config.goals:
            writers = tuple(w for w in writers if w is not goals)
        return await asyncio.to_thread(
            agenda.collect, self.store, now=now,
            writers=writers,
            #: TASK 310 step 3 -> BRIEF 571: whose turn answers a raise is
            #: `mind.cooling.reply`'s one rule, no longer a pair handed down.
            #: BRIEF 807: each faculty's and pass's seconds and rows read go
            #: on the job's end row (`stages`).
            stage=job_meter.stage,
        )

    @property
    def activities_task(self) -> Any:
        """318's picker, built once on this loop. `None` when the knob is off."""
        if not self.config.activities:
            return None
        if self._activities is None:
            from .activities import Activities

            self._activities = Activities(
                self, gaze_set=self.gaze_set, gaze_read=self.gaze_read,
                doze=self.doze, tool=self.music_tool)
        return self._activities

    @property
    def say_task(self) -> Any:
        """364's `mind_say`, built once on this loop. Always: no knob closes it."""
        if self._say is None:
            from .say import SayTask

            self._say = SayTask(self)
        return self._say

    async def tick_activities(self) -> dict[str, Any]:
        """318: alone, the robot has its own business. `personality.md` 4.4.

        One tick: read the room, choose by pressure, push the body signature,
        do the thing, write `state.mind.activity` and one `activity.start` or
        `activity.stop` row. The module owns all of it; this is the seam that
        puts it on the scheduler's clock.
        """
        task = self.activities_task
        if task is None:
            return {"status": "off"}
        return await task.tick()

    def handlers(self) -> dict[str, Any]:
        return {
            MOOD_JOB: self.tick_mood,
            SOMA_JOB: self.tick_soma,
            DRIVES_JOB: self.tick_drives,
            TASTE_JOB: self.tick_taste,
            RHYTHM_JOB: self.tick_rhythm,
            ROUTE_JOB: self.tick_route,
            APPRAISE_JOB: self.tick_appraise,
            RESIDENTS_JOB: self.tick_residents,
            PROPOSE_JOB: self.run_propose,
            DELIVER_JOB: self.run_deliver,
            PRESENCE_JOB: self.tick_presence,
            AGENDA_JOB: self.tick_agenda,
            INTERPRET_JOB: self.tick_interpret,
            ACTIVITIES_JOB: self.tick_activities,
        }

    def knob_jobs(self) -> tuple[Any, ...]:
        """The jobs that exist ONLY behind a knob, or an empty tuple. TASK 137 E1.

        The mirror of `superseded_jobs` above: that one REMOVES jobs when a knob is
        on, this one ADDS one. Both are read off a DECLARED `MindConfig` field
        rather than through `getattr`, because a `getattr(config, "social_speech",
        False)` would read False for ever if the field were renamed -- the
        reader-with-no-writer fault wearing a knob's clothes.

        EMPTY WHEN THE KNOB IS OFF, which is every box today, so `attach` registers
        exactly what it registered before task 137 -- and that arm is TESTED rather
        than assumed (task 84 B's precedent: twenty test files exercised a pipeline
        the robot was not running because a default picked the branch).

        **WHY THE AGENDA'S COLLECT IS BEHIND THE SPEECH KNOB AND NOT ITS OWN.** An
        agenda item's only consumer is a rung-4 raise, which is speech; collecting
        items on a box that cannot speak would fill a list nobody reads, which is
        the fault this task found in becoming's `intentions` field. One knob, and
        when it is off the agenda is empty rather than stale.
        """
        out: list[Any] = []
        if self.config.social_speech:
            out.append(JobSpec(name=AGENDA_JOB, every_s=AGENDA_S, handler=AGENDA_JOB,
                               misfire="skip", wall_cap_s=60))
        #: **TASK 300: THE VERDICT MINER IS KNOB-GATED FROM HERE ON, AND IT
        #: USED TO BE UNCONDITIONAL.** It was in `JOB_SPECS` with
        #: `classify=None`, so it fired 68 times a day on every box and
        #: returned a dry-run summary without reading a single turn -- a
        #: registered job that could not do its job, which is brief 173's
        #: shape. Now the job and the classifier arrive together: with
        #: `BRAIN_MIND_TASTE_VERDICTS` off there is NO `mind_taste` row and
        #: `/health.mind.jobs.registered` says so, rather than a job whose
        #: `last_status` is a healthy success over nothing.
        #:
        #: `wall_cap_s` 60 and not the old 120 (brief 300 step 3). The cap now
        #: bounds real work: at most `taste.VERDICT_BATCH` (50) lines, one
        #: decision call each at `DECISION_BUDGET_S` (250 ms) -- 12.5 s worst
        #: case -- plus the store reads and two state writes.
        if self.config.taste_verdicts:
            out.append(JobSpec(name=TASTE_JOB, cron=TASTE_CRON, handler=TASTE_JOB,
                               misfire="skip", wall_cap_s=60))
        #: **318: THE ACTIVITY PICKER.** Its knob defaults ON (his ruling), so
        #: this is the one `knob_jobs` entry that registers on a box with no
        #: env line at all -- and the OFF arm is still the tested one, because
        #: `BRAIN_MIND_ACTIVITIES=0` has to be a way back and not a hope.
        if self.config.activities:
            out.append(JobSpec(name=ACTIVITIES_JOB, every_s=ACTIVITIES_S,
                               handler=ACTIVITIES_JOB, misfire="skip",
                               wall_cap_s=ACTIVITIES_WALL_CAP_S, quiet=True))
        if self.config.social_interpret:
            #: TASK 138: quiet, like every job that ticks often (contract rule 2):
            #: the `jobs` row says what it is and when it last ran, and its own
            #: `social.l4` rows carry the history, so a second one in `ledger` would
            #: be two records of one fire.
            out.append(JobSpec(name=INTERPRET_JOB, every_s=INTERPRET_S,
                               handler=INTERPRET_JOB, misfire="skip",
                               wall_cap_s=INTERPRET_S, quiet=True))
        return tuple(out)

    def _hold_threads(self, scheduler: Any, name: str) -> None:
        """BRIEF 878: job `name` runs as the mind's work (`self.threads`)."""
        hold = getattr(scheduler, "hold_threads", None)
        if callable(hold):
            hold(name, self.threads)

    async def aclose(self) -> int:
        """BRIEF 878, `stop.mind`: no new thread of the mind's starts, and the
        ones in flight (a cancelled job's `to_thread` runs on) return before
        the store closes. Bounded by the shutdown's budget. Returns how many
        were awaited."""
        return await self.threads.stop()

    def attach(self, scheduler: Any) -> list[str]:
        """Register the ten jobs. The integration probes' own shape (Part D).

        Registered at runtime rather than declared in `jobs.yaml` for the same
        reason the probes are: which of them exist depends on what this process
        was built with, and a job in the file whose handler is missing records
        an error row on every fire.
        """
        self._scheduler = scheduler
        # Task 14 Part D. 6.1: "the scheduler holds the appraiser, gist and
        # enrichment". The valve is the scheduler's, so the loop adopts it here
        # -- one object, one truth, and `/health.mind.hold` and
        # `/health.scheduler.hold` are the same numbers. `mind_appraise` is the
        # ambient job this slice has; the scene gist joins it at its own attach
        # when perception exists.
        hold = getattr(scheduler, "speech_hold", None)
        if hold is not None:
            self._hold = hold
            self._hold.configure(enabled=self.config.yield_enabled)
            with contextlib.suppress(Exception):
                scheduler.mark_ambient(APPRAISE_JOB)
        handlers = self.handlers()
        registered: list[str] = []
        #: TASK 136 D2: the two jobs the moment's gate REPLACES, unregistered when
        #: the knob is on. `PRESENCE_JOB` and `RESIDENTS_JOB` are untouched by
        #: design -- presence is what tells the gate a person is there, and the
        #: residents' bookkeeping is nobody's duplicate.
        #:
        #: WITH THE KNOB OFF THIS IS A NO-OP BY CONSTRUCTION, and that is the
        #: TESTED case rather than the assumed one: a knob whose off-path nobody
        #: drove is how twenty test files came to exercise a pipeline the robot
        #: was not running (task 84 B). `test_mind_loop.py` asserts both arms.
        superseded = self.superseded_jobs()
        #: BRIEF 390: THE ARMED JOBS THAT WENT WITH THEIR HANDS ARE SAID ONCE
        #: PER START, AT INFO, ON THEIR OWN `not registered` LINE. Until 390
        #: this was a separate WARNING at every boot ("mind_propose is not
        #: registered either"), but nothing asks for `mind_propose` under the
        #: knob -- its one `_arm` is in `tick_appraise`, which the moment's
        #: gate replaces -- so its absence is the cure for brief 173's orphan
        #: and not the orphan. The fault 173 named, a REGISTERED job none of
        #: whose hands is registered, is checked after registration below and
        #: is the WARNING; a healthy boot never writes it.
        for spec in JOB_SPECS:
            if spec.name in superseded:
                hands = self.ARMED_BY.get(spec.name)
                if hands:
                    log.info("mind: %s not registered -- every job that can arm "
                             "it (%s) is superseded (%s=1); brief 173",
                             spec.name, ", ".join(sorted(hands)),
                             "BRAIN_SOCIAL_MOMENT")
                else:
                    log.info("mind: %s not registered -- the moment's gate has "
                             "it (%s=1)", spec.name, "BRAIN_SOCIAL_MOMENT")
                continue
            try:
                scheduler.add_job(spec, handlers[spec.name])
                self._hold_threads(scheduler, spec.name)
            except Exception:  # noqa: BLE001 - one bad job is not a dead brain
                log.warning("mind: job %s could not be registered", spec.name, exc_info=True)
                continue
            registered.append(spec.name)
        #: TASK 137 E1: the knob-gated jobs, after the unconditional ones so the
        #: assertion `registered[:len(JOB_SPECS)]` in the loop's own tests keeps
        #: meaning what it meant.
        for spec in self.knob_jobs():
            try:
                scheduler.add_job(spec, handlers[spec.name])
                self._hold_threads(scheduler, spec.name)
            except Exception:  # noqa: BLE001 - one bad job is not a dead brain
                log.warning("mind: job %s could not be registered", spec.name,
                            exc_info=True)
                continue
            registered.append(spec.name)
        # Task 18 Part C, the one additive call site this part has here: the
        # five reflective faculties and the loop residents task 14 Part C.5
        # assigned to this slice, registered at attach for the same reason the
        # ten above are (`brain/mind_loop/reflective.py`, its job table and the
        # armed-job reasoning). Imported inside the call so a tree without the
        # module -- or one whose engines are half-written -- still attaches.
        try:
            from . import reflective

            registered.extend(reflective.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing faculty is not a dead loop
            log.warning("mind: the reflective jobs could not be registered", exc_info=True)
        # Task 18 Part D, its one additive call site here: the music scrobbler,
        # a tick-side job that consults `state.integration.roon` before it reads
        # anything (`REWRITE-PLAN.md:705-707`, D11). Same import-inside-the-call
        # reasoning as the block above; the briefing's own fetch job is not here
        # because it belongs to its integration (`brain/integrations/briefing.py`).
        try:
            from . import briefing_music

            registered.extend(briefing_music.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing scrobbler is not a dead loop
            log.warning("mind: the music jobs could not be registered", exc_info=True)
        # TASK 181 (decision 71): the inner life, behind `BRAIN_MIND_INNER_LIFE`.
        # Registered here for the same reason the two blocks above are, and it
        # returns an EMPTY list when the knob is off -- so a box without the
        # knob registers exactly what it registered before 181, and the
        # difference between the arms is a test rather than an assumption
        # (task 84 B's precedent).
        # BRIEF 364: `mind_say`, registered for the same reason and in the
        # same shape as the inner life below -- with no knob (decision 83).
        try:
            from . import say

            registered.extend(say.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing faculty is not a dead loop
            log.warning("mind: mind_say could not be registered", exc_info=True)
        #: BRIEF 535: the timers' firing, with no knob: a timer he set fires.
        try:
            from . import timers

            registered.extend(timers.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing faculty is not a dead loop
            log.warning("mind: the timers could not be registered", exc_info=True)
        #: BRIEF 538: a task due while he is in the room is raised then, on
        #: the timer's turn; no knob: a task he asked for is raised.
        try:
            from . import room_tasks

            registered.extend(room_tasks.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing faculty is not a dead loop
            log.warning("mind: the room tasks could not be registered", exc_info=True)
        try:
            from . import inner_life

            registered.extend(inner_life.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing faculty is not a dead loop
            log.warning("mind: the inner life could not be registered", exc_info=True)
        #: BRIEF 457: the subconscious, behind `BRAIN_MIND_SUBCONSCIOUS`, in the
        #: inner life's shape: an EMPTY list when the knob is off.
        try:
            from . import subconscious

            registered.extend(subconscious.register_jobs(scheduler, self))
        except Exception:  # noqa: BLE001 - a missing faculty is not a dead loop
            log.warning("mind: the subconscious could not be registered", exc_info=True)
        #: BRIEF 892: EVERY job registered here is the mind's work, the
        #: faculties' too (`register_jobs` above): 878 held only the ten and
        #: the knob jobs, and 12-08 04:25:31Z the inner life's `ask_worth.held`
        #: thread read goals, opinions and his page after `stop.store`.
        for name in registered:
            self._hold_threads(scheduler, name)
        log.info("mind: %d job(s) registered: %s", len(registered), ", ".join(registered))
        #: BRIEF 390: brief 173's fault, checked where it can actually occur --
        #: an armed job that IS registered while every hand that arms it is not
        #: (a hand whose `add_job` raised above). Not reachable on a healthy
        #: boot under either arm of the knob; `orphaned_jobs` says so.
        for job in self.orphaned_jobs(registered):
            log.warning(
                "mind: %s is registered and nothing registered can arm it (%s "
                "missing) -- a fault wearing a healthy last_status (brief 173)",
                job, ", ".join(sorted(self.ARMED_BY[job])))
        #: BRIEF 173 STEP 2: recorded here, at the end, so the lists are what
        #: this process ACTUALLY registered -- a job that raised on
        #: `add_job` above is in neither list, which is the honest answer and
        #: is why "registered" alone could not be the detector.
        self.registered_jobs = list(registered)
        self.superseded_names = sorted(superseded)
        #: BRIEF 569: the landing's own pass over the people records, once
        #: per boot, here because attach runs once per boot with the store.
        self.people_repair = self._start_people_repair()
        return registered

    def _start_people_repair(self) -> Any:
        """BRIEF 569: `mind.people.repair` -- a relation or fact on a person's
        record with no words of his cited is superseded (kept), the relation
        set from his words if the store holds them, else he is asked once.
        On a worker thread off the event loop when one runs (the faculties'
        `to_thread` with the store), inline otherwise. Never raises."""
        from mind import people as people_engine

        def run() -> dict[str, Any]:
            try:
                got = people_engine.repair(self.store, now=self.now(), tz=self.config.tz)
            except Exception:  # noqa: BLE001 - a repair never costs the boot
                log.warning("mind: the people repair failed", exc_info=True)
                return {}
            if got.get("repaired"):
                log.info("mind: people repaired %s (asked %s)",
                         ", ".join(got["repaired"]), ", ".join(got["asked"]) or "none")
            return got

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return run()
        return loop.create_task(asyncio.to_thread(run), name="people-repair")


#: The ten specs (eleven, less task 300's `mind_taste`, which moved to
#: `knob_jobs` with its classifier).
#: `wall_cap_s` per job, as `jobs.py` requires.
JOB_SPECS: tuple[JobSpec, ...] = (
    JobSpec(name=MOOD_JOB, every_s=MOOD_S, handler=MOOD_JOB, misfire="skip", wall_cap_s=60),
    JobSpec(name=SOMA_JOB, every_s=SOMA_S, handler=SOMA_JOB, misfire="skip", wall_cap_s=60),
    JobSpec(name=DRIVES_JOB, every_s=DRIVES_S, handler=DRIVES_JOB, misfire="skip", wall_cap_s=60),
    JobSpec(
        name=RHYTHM_JOB, every_s=RHYTHM_S, handler=RHYTHM_JOB, misfire="skip",
        wall_cap_s=30, quiet=True,
    ),
    JobSpec(
        name=ROUTE_JOB, every_s=TICK_S, handler=ROUTE_JOB, misfire="skip",
        wall_cap_s=5, quiet=True,
    ),
    JobSpec(
        name=APPRAISE_JOB, every_s=TICK_S, handler=APPRAISE_JOB, misfire="skip",
        # The appraiser's own deadline is 10 s; the cap is the brief, the call
        # and the effects, and it must exceed the deadline or a slow but
        # answering Tier A would be cancelled as a timeout.
        wall_cap_s=25, quiet=True,
    ),
    JobSpec(
        name=RESIDENTS_JOB, every_s=TICK_S, handler=RESIDENTS_JOB, misfire="skip",
        # Three intent-extraction calls at 10 s each is the worst case.
        wall_cap_s=45, quiet=True,
    ),
    JobSpec(
        name=PROPOSE_JOB, handler=PROPOSE_JOB, misfire="skip",
        wall_cap_s=deliver.WAKE_TIMEOUT_S + 20, quiet=True,
    ),
    JobSpec(
        name=DELIVER_JOB, handler=DELIVER_JOB, misfire="skip",
        wall_cap_s=deliver.DELIVER_TIMEOUT_S + 20, quiet=True,
    ),
    JobSpec(
        # Task 31 Part B.6. A store read, at most one `submit`, and a cursor
        # write -- `submit` returns at admission and this job never awaits the
        # turn's terminal, so the cap is small on purpose.
        name=PRESENCE_JOB, every_s=PRESENCE_S, handler=PRESENCE_JOB,
        misfire="skip",
        wall_cap_s=15, quiet=True,
    ),
)


# ------------------------------------------------------------------ helpers


def _match_openings(store: Any, now: float, offer: bool, tz: str) -> dict[str, Any]:
    """BRIEF 445: `intentions.match_openings`, never raising into the spin."""
    try:
        from mind import intentions

        return intentions.match_openings(store, now=now, offer=offer, tz=tz)
    except Exception:  # noqa: BLE001 - one faculty never stops the residents' spin
        log.warning("mind: the intentions matcher failed", exc_info=True)
        return {"armed": 0, "offered": 0, "error": True}


def _refresh_tasks(store: Any, now: float, offer: bool, tz: str) -> dict[str, Any]:
    """BRIEF 513: `intentions.refresh_tasks`, never raising into the spin."""
    try:
        from mind import intentions

        return intentions.refresh_tasks(store, now=now, offer=offer, tz=tz)
    except Exception:  # noqa: BLE001 - one faculty never stops the residents' spin
        log.warning("mind: the tasks could not be refreshed", exc_info=True)
        return {"due": [], "own_hand": [], "error": True}


def _pursue(store: Any, now: float, offer: bool, tz: str,
            quiet: bool = False) -> dict[str, Any]:
    """BRIEF 449: `pursuit.tick`, never raising into the spin."""
    try:
        from mind import pursuit

        return pursuit.tick(store, now=now, offer=offer, tz=tz, quiet=quiet)
    except Exception:  # noqa: BLE001 - one faculty never stops the residents' spin
        log.warning("mind: the pursuit faculty failed", exc_info=True)
        return {"opportunities": 0, "error": True}


def _push_due(store: Any, now: float, spooled: dict, session_id: str) -> tuple[bool, str]:
    return residents.idle_push_due(store, now, rows=spooled, session_id=session_id)


def _kinds_of(store: Any) -> list[str]:
    """This tick's KINDS candidate set (`IV:1899-1903`)."""
    state = read_state(store, taste_engine.STATE)
    return taste_engine.concept_candidates(state, brief_mod.KINDS_MAX) if state else []


def _write_loop_state(
    store: Any, now: float, state: str, why: str = "", brief_key: str | None = None
) -> None:
    row = read_state(store, LOOP_STATE) or {}
    row.update({"ts": now, "at": iso(now), "state": state, "why": why})
    if brief_key is not None:
        row["brief_key"] = brief_key
    write_state(store, LOOP_STATE, row, writer=WRITER)


def apply_self_effects(
    store: Any, effects: list[dict[str, Any]], now: float, hint: str
) -> dict[str, int]:
    """4.3's drain, applied once at parse time (the spool is gone).

    `IV:1281-1294`'s source guard is carried: a NOTE on a `share-thought`
    carrier is a `reflection`, not an `inner_voice` moment -- "an unspoken
    reflection could cluster into a durable preference".
    """
    counts = {"GOAL": 0, "NOTE": 0, "REFLECT": 0, "REMEMBER": 0, "dropped": 0}
    note_source = "reflection" if hint == "share-thought" else "inner_voice"
    for effect in effects:
        kind = str(effect.get("kind"))
        text = str(effect.get("text") or "")
        if kind == "NOTE":
            route_effects.mark_moment(store, text[:500], now=now, source=note_source)
        elif kind in ("REFLECT", "REMEMBER"):
            route_effects.mark_moment(
                store, text[:1000], now=now, source=kind.lower(), significance="normal"
            )
        elif kind == "GOAL":
            # `goals.py` is task 15's faculty; the intent is recorded, not lost.
            route_effects.mark_moment(
                store, f"goal {effect.get('id')} done", now=now,
                source="goal", significance="normal",
            )
        else:
            counts["dropped"] += 1
            continue
        counts[kind] = counts.get(kind, 0) + 1
    return counts


__all__ = [
    "APPRAISE_JOB",
    "DELIVER_JOB",
    "DRIVES_JOB",
    "JOB_SPECS",
    "MOOD_JOB",
    "PRESENCE_JOB",
    "PRESENCE_S",
    "PROPOSE_JOB",
    "RESIDENTS_JOB",
    "RHYTHM_JOB",
    "ROUTE_JOB",
    "SOMA_JOB",
    "TASTE_JOB",
    "Counters",
    "MindConfig",
    "MindLoop",
    "apply_self_effects",
]
