"""The reflective faculties and this slice's loop residents, as scheduler jobs.

`REWRITE-PLAN.md` 6.4: "The inner-voice daemon becomes a scheduler job at 10 s
with a brief-key dedupe, **plus one job per reflective faculty**."
`docs/rules/mind-inner-voice.md` s1.3 and `mind-faculties.md` s10 are the
table; task 14 Part C.5 named these jobs as task 18's, and
`brain/mind_loop/residents.py`'s docstring lists them one by one. This module
is that list, and one call from `MindLoop.attach`.

**The job table.** `cad.` is the fire interval; `refract` is the rule's own
refractory, re-checked in the handler against the persisted stamp. Every job
is `quiet` (task 12 Part D).

| job | cad. | refract | phase | cap | knob | default | tier/pri |
|---|---|---|---|---|---|---|---|
| `mind_loom` | armed | 900 s | 0 | 4 arms | `BRAIN_MIND_LOOM` | on | b/1 |
| `mind_reverie` | armed | 1500 s | 300 s | 3 arms | `BRAIN_MIND_REVERIE` | on | b/1 |
| `mind_replay` | armed | 600 s | 150 s | -- | `BRAIN_MIND_REPLAY` | on | b/1 |
| `mind_preoccupation` | armed | 1800 s | 450 s | 2 alive | `BRAIN_MIND_PREOCCUPATION` | on | b/1 |
| `mind_belief` | armed | 900 s | 600 s | -- | `BRAIN_MIND_BELIEF` | on | none |
| `mind_relief` | asked | 600 s | 0 | -- | `BRAIN_MIND_RELIEF` | on | b/1 |
| `mind_curiosity_decay` | 300 s | -- | -- | 8/10/10 | `BRAIN_MIND_CURIOSITY_DECAY` | on | none |
| `mind_rest_beats` | 10 s | -- | -- | -- | `BRAIN_MIND_REST_BEATS` | on | none |
| `mind_writeback` | 10 s | -- | 20 s wait | 24 pending | `BRAIN_MIND_WRITEBACK` | on | none |

**Why five of them are *armed* jobs rather than `every_s` ones.** The phase
offsets exist so "equal cadences don't align and stampede the 35B after a
restart" (`inner_voice.py:695-697`), and `Scheduler.arm()` recomputes every
`every_s` job's first fire from the same instant at `start()` -- which would
put loom and belief (900 s each) on the same tick forever, offsets or not. A
job with no schedule of its own is armed by `schedule_in` and re-arms itself
from inside its own run (task 12 Part D), so `add_job(..., delay_s=offset)`
gives each faculty its exact phase and every fire after it stays that far off
its neighbours. The refractory is *also* enforced against the store
(`mind.residents.due`), because the stamp is what survives a restart
(`IV:2570-2573`) and a re-arm does not.

**Why those five are not `mark_ambient`.** `Scheduler.run_job` refuses a held
ambient job's fire *before* the handler runs, and an armed job that does not
run does not re-arm -- it would stop for the life of the process on the first
reply. So the yield rule is applied one layer in, at the Tier call itself:
each handler asks `MindLoop.held()` on the line before the gateway call and
records `note_held` on the same `SpeechHold` the scheduler owns. Same valve,
same counters, same `/health.mind.hold` numbers; only the place differs.
(`mind_predict`, the one `every_s` Tier B job and so the one `mark_ambient`
here, was retired by brief 739 on 2026-12-02: no job, no Tier B call.)

**Where the knob defaults come from.** All five faculties are default-OFF in
RRRobot code (`inner_voice.py:410-437`, 2026-06-30), but the extraction is
explicit that this is not the live value: "arch.md s3.9 says Loom, Reverie and
Preoccupation 'have since earned arm-and-fire voice paths', which implies they
were switched on in the live knob file". So those three defaulted **on** here
and replay and belief **off** -- belief additionally because its graduation is
measured inert. Each module carries its own `ENABLED_DEFAULT` beside the
constant it belongs to, and this table reads those, never a second copy.

**ALL FIVE DEFAULT ON SINCE BRIEF 332 (2026-10-30), WHICH IS WHY THE `default`
COLUMN ABOVE NOW READS `on` TWICE WHERE IT READ `off`.** Ryan's decision 83 --
"There should be no hard gate on inner life ... only triggers and pressure" --
is the authority, and an `ENABLED_DEFAULT` inherited from a 2026-06-30 RRRobot
flag with no decision behind it was precisely such a gate: audit row 4.3 read
BUILT-OFF and "never once run" for 53 days while the other three ran for weeks
on this same harness. Both knobs keep their ALLOWLIST form, so `=0` is the way
back for either, one restart away, and `describe()` prints `on(default)` for
them until somebody sets one -- which is the readable difference between 332's
flip and an operator's.

**`mind_relief` IS ASKED, NEVER ARMED (brief 344, RYAN-DECISIONS 132).** It
is the one faculty in this table with no `JobSpec`: the activity picker
(`activities.Activities.tick`) asks it when it would otherwise reach for music,
and only then, through `run_relief` -- the same `_pass_once` every other Tier B
faculty here rides (knob, refractory, the speech hold at the tier call, the
attempt stamp on an unreachable tier, the outcome counters). It is not in
`PHASES` (`register_jobs` seeds and re-arms only what it schedules), not in
`ARMED`, and not in the reflective ARM budget (`residents.FACULTY_PREFIXES`),
as replay is not: it mints no curiosity. `ON_DEMAND` names it so the pinned
table and the scheduled set can differ by exactly this row.

**THE TABLE IS NOW PINNED, AND WAS NOT BEFORE.** Nothing read this docstring
until `tests/rules/test_332_the_two_built_off_faculties_run.py`: the engines
were pinned against `PHASES` and the dataclass against its own defaults, but
these rows were prose, which is how they could have gone on saying `off` after
the code said otherwise. That test parses this table and compares every cell
with the code it claims to describe, so a row that drifts goes red whichever
side moved.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from mind.common import as_int, read_state

from mind import belief as belief_engine
from mind import goals as goals_engine
from mind import loom as loom_engine
from mind import preoccupation as preoccupation_engine
from mind import projects as projects_engine
from mind import relief as relief_engine
from mind import replay as replay_engine
from mind import residents as mind_residents
from mind import reverie as reverie_engine

from ..gateway import AmbientAborted, AmbientHeld, BadJson, JsonRequest, deferrable
from ..scheduler.hold import ask_deferrable, wait_to_start
from ..scheduler.jobs import JobSpec
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.reflective")

WRITER = "brain.mind_loop.reflective"

LOOM_JOB = "mind_loom"
REVERIE_JOB = "mind_reverie"
REPLAY_JOB = "mind_replay"
PREOCCUPATION_JOB = "mind_preoccupation"
BELIEF_JOB = "mind_belief"
DECAY_JOB = "mind_curiosity_decay"
REST_JOB = "mind_rest_beats"
WRITEBACK_JOB = "mind_writeback"
#: 344: asked by the activity picker, never scheduled (module docstring).
RELIEF_JOB = "mind_relief"
#: The faculties in the table above that have no `JobSpec`, by job name.
ON_DEMAND: tuple[str, ...] = (RELIEF_JOB,)
#: Relief's refractory and phase, beside `PHASES` rather than in it: `PHASES`
#: is the set `register_jobs` seeds and `_rearm` re-arms, and this faculty is
#: neither seeded nor re-armed -- the picker asks it.
RELIEF_PHASE: tuple[float, float] = (relief_engine.REFRACTORY_S, relief_engine.OFFSET_S)
#: BRIEF 370: the goal step is asked, never armed -- by a relief answer that
#: goes back to the open goal, or by the mull's idle tick. BRIEF 483: with NO
#: refractory (the 600 s one is gone): `_pass_once` reads a zero refractory as
#: always due, and `goal_step_due` keeps only the knob and the retry floor
#: after an unreachable tier.
GOAL_STEP_PHASE: tuple[float, float] = (0.0, 0.0)

#: `IV:2551-2555`: the curiosity decay commit's cadence.
DECAY_S = int(mind_residents.DECAY_EVERY_S)
#: `IV:83`: the daemon tick the two "every spin" residents rode.
SPIN_S = 10

#: The `BRAIN_MIND_*` name behind each entry of `ReflectiveConfig.enabled`, and
#: the one modifier that rides beside them. One table, so `from_env` and the
#: start-up line below it cannot name different knobs (TASK 100 D).
KNOB_OF: dict[str, str] = {
    "loom": "BRAIN_MIND_LOOM",
    "reverie": "BRAIN_MIND_REVERIE",
    "replay": "BRAIN_MIND_REPLAY",
    "preoccupation": "BRAIN_MIND_PREOCCUPATION",
    "belief": "BRAIN_MIND_BELIEF",
    "relief": "BRAIN_MIND_RELIEF",
    "preoccupation_recheck": "BRAIN_MIND_PREOCCUPATION_RECHECK",
}


#: BRIEF 490 (3): `_rearm`'s "not read yet".
_UNREAD: Any = object()


@dataclass
class ReflectiveConfig:
    """`BRAIN_MIND_*`, one knob per faculty and per resident.

    Every default is the value `docs/rules/mind-faculties.md` records as live
    (module docstring); the tiers and priorities are 6.4's Tier B at priority 1
    for the LAN-Qwen consumers.
    """

    #: BRIEF 739: no `predict` knob. The faculty is retired, so no
    #: `BRAIN_MIND_PREDICT*` name is read and none can bring it back.

    loom: bool = loom_engine.ENABLED_DEFAULT
    loom_writeback: bool = loom_engine.WRITEBACK_DEFAULT
    reverie: bool = reverie_engine.ENABLED_DEFAULT
    reverie_writeback: bool = reverie_engine.WRITEBACK_DEFAULT
    replay: bool = replay_engine.ENABLED_DEFAULT
    preoccupation: bool = preoccupation_engine.ENABLED_DEFAULT
    #: TASK 90 D.7: the second read on preoccupation's concern. Default ON,
    #: because D.6 is the measurement that earned it (4 of 4 sets clean, no
    #: unresolved bundle called resolved). Off, the faculty behaves exactly
    #: as it did before the check existed.
    preoccupation_recheck: bool = True
    belief: bool = belief_engine.ENABLED_DEFAULT
    #: 344: the deliberation the activity picker asks before music. ON by
    #: decision 83; OFF leaves music unavailable entirely.
    relief: bool = relief_engine.ENABLED_DEFAULT

    #: TASK 100 D: which of `KNOB_OF`'s names the environment this config was
    #: read from actually CARRIED, so `describe()` can say `on(env)` or
    #: `on(default)` without going back to an environment that may not be the
    #: one it read. `None` means the config did not come from the environment
    #: at all (a caller passed it to `ReflectiveJobs`), and the line prints
    #: `injected` rather than inventing a provenance for it.
    env_seen: frozenset[str] | None = None

    #: Task 18 Part C.3's residents. `curiosity_decay` defaults ON although
    #: RRRobot gated the commit behind `INNER_VOICE_CURIOSITY_CREATE` (code
    #: default off, `IV:69,2551-2555`): every reflective arm is written at
    #: salience 0.5 and the three budgets abandon their overflow "sorted by
    #: salience", so an un-decayed salience makes the caps arbitrary. Recorded
    #: as a difference.
    curiosity_decay: bool = True
    rest_beats: bool = True
    writeback: bool = True

    tier: str = "b"
    priority: int = 1

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ReflectiveConfig:
        import os

        get = (env if env is not None else dict(os.environ)).get

        def flag(name: str, default: bool) -> bool:
            raw = get(name)
            if raw is None or raw == "":
                return default
            return raw.strip().lower() in ("1", "true", "yes", "on")

        return cls(
            loom=flag("BRAIN_MIND_LOOM", cls.loom),
            loom_writeback=flag("BRAIN_MIND_LOOM_WRITEBACK", cls.loom_writeback),
            reverie=flag("BRAIN_MIND_REVERIE", cls.reverie),
            reverie_writeback=flag("BRAIN_MIND_REVERIE_WRITEBACK", cls.reverie_writeback),
            replay=flag("BRAIN_MIND_REPLAY", cls.replay),
            preoccupation=flag("BRAIN_MIND_PREOCCUPATION", cls.preoccupation),
            preoccupation_recheck=flag(
                "BRAIN_MIND_PREOCCUPATION_RECHECK", cls.preoccupation_recheck),
            belief=flag("BRAIN_MIND_BELIEF", cls.belief),
            relief=flag("BRAIN_MIND_RELIEF", cls.relief),
            curiosity_decay=flag("BRAIN_MIND_CURIOSITY_DECAY", cls.curiosity_decay),
            rest_beats=flag("BRAIN_MIND_REST_BEATS", cls.rest_beats),
            writeback=flag("BRAIN_MIND_WRITEBACK", cls.writeback),
            # TASK 100 D. The SAME predicate `flag` uses for "absent, take the
            # default" -- `None` or the empty string, so a knob set to " "
            # reads as env-set and off in both places rather than as a default
            # here and a value there.
            env_seen=frozenset(n for n in KNOB_OF.values() if get(n) not in (None, "")),
        )

    @property
    def enabled(self) -> dict[str, bool]:
        return {
            "loom": self.loom,
            "reverie": self.reverie,
            "replay": self.replay,
            "preoccupation": self.preoccupation,
            "belief": self.belief,
            "relief": self.relief,
        }

    @property
    def writebacks(self) -> dict[str, bool]:
        """Which faculties' pendings the drain may fold back (`IV:515-525`).

        Preoccupation's writeback rides its own enable knob -- there is no
        separate `iv_preoccupation_writeback` -- because its writeback is the
        cool, not a moment.
        """
        return {
            "loom": self.loom_writeback,
            "reverie": self.reverie_writeback,
            "preoccupation": self.preoccupation,
        }

    def describe(self) -> str:
        """The one start-up line naming the whole reflective enabled set.

        TASK 100 D, and it closes the same fault `brain.app.log_send_ahead`
        was written against (task 83 Part B): on 2026-09-24 the only way to
        establish that Ryan's "turn them on" had taken was to read
        `/proc/<child pid>/environ` and re-run `from_env` on it by hand,
        because neither `BRAIN_MIND_PREOCCUPATION` nor
        `BRAIN_MIND_PREOCCUPATION_RECHECK` is in that environ at all and both
        read `on` from a code default. The sibling rule, stated in that
        docstring and in `log_decode_pacing`: a knob only a restart can move is
        named at start-up, `off` gets a line too, and an absent line is not
        evidence of either setting.

        **The absent-line half is paid one layer out.** This line is printed
        when the loop attaches, so `BRAIN_MIND_LOOP=0` prints none of it -- and
        that case is not silent either: `Brain._build_mind` logs `mind:
        disabled (BRAIN_MIND_LOOP=0)` (`brain/app.py`). The two together are
        the rule; `test_the_mind_loop_off_case_still_leaves_a_line` is what
        keeps the second from being deleted under the first.

        **It prints the config that is about to be used, never a fresh
        `from_env`.** `ReflectiveConfig` is not built at boot -- the only
        construction is `ReflectiveJobs.__init__`, and a caller may inject one
        -- so a line built from a second read of the environment would be the
        label and not the arithmetic (CLAUDE.md). `register_jobs` calls this on
        `jobs.config`, the object the eight handlers then read.

        The provenance is the point of the line and not decoration: an `on`
        that came from a knob and an `on` that came from this dataclass are
        the same live behaviour and different facts about the box, and it was
        the second that could not be read off the log tonight. It costs one
        frozenset recorded by `from_env`; `injected`
        is printed when there is no environment behind the config, because
        "this did not come from the environment" and "the environment did not
        set it" are different answers (CLAUDE.md's gate rule, `LoadState`
        before `ActiveState`).
        """

        def one(name: str, value: bool) -> str:
            if self.env_seen is None:
                src = "injected"
            else:
                src = "env" if KNOB_OF[name] in self.env_seen else "default"
            return f"{name}={'on' if value else 'off'}({src})"

        parts = [one(name, value) for name, value in self.enabled.items()]
        parts.append(one("preoccupation_recheck", self.preoccupation_recheck))
        tail = (
            "[knob BRAIN_MIND_<NAME>; (default) = the name is absent from this "
            "process's environment and the value is the dataclass default]"
            if self.env_seen is not None
            else "[this config was injected, not read from the environment; no "
            "value here is attributable to a knob]"
        )
        return "reflective: enabled set " + " ".join(parts) + " " + tail


#: **The outcome vocabulary of one faculty fire, and the whole of it.** TASK
#: 100 E.2.3: six distinct things can happen when an armed job fires, and
#: before this they were one `jobs` row reading `last_status=success` with
#: `detail=""` -- `Scheduler._run_capped` reads only `work.exception()` and
#: discards the handler's return value, and these jobs are `quiet=True`, so no
#: ledger history row carries the detail either. On 2026-09-24
#: `mind_preoccupation` recorded a 7 ms `success` against a tier B that was
#: inside an announced outage, and the only place the truth existed was
#: `brain.log` (452 MB, and the brain does not log to the journal).
#:
#: The strings are constants because each is BOTH the `skipped` value the
#: handler returns and the counter key `/health.mind.reflective.outcomes`
#: reports; one spelling, so a row and a counter can never disagree about what
#: happened (CLAUDE.md's reader-and-writer rule).
RAN = "ran"
KNOB_OFF = "knob off"
#: BRIEF 484 (9): the word for a pass the faculty's own pressure held
#: (`residents.due`); kept for the census, and its rows say `held_by`.
REFRACTORY = "refractory"
FACULTY_BAR = "faculty_pressure"
NOTHING_TO_DO = "nothing to work on"
HELD = "held"
#: BRIEF 482 (1): the member a HELD fire's row names its holder under
#: (`SpeechHold.holder`: his voice turn, or the robot speaking).
HELD_BY = "held_by"
UNREACHABLE = "model unreachable"
#: `mind_predict`'s own gate, which the five armed faculties do not have. Kept
#: as a word only: brief 739 retired that job, so nothing returns it now.
GATE_CLOSED = "gate closed"
#: The handler itself raised: the one outcome the `jobs` row DOES tell apart,
#: because `_run_capped` turns it into an ERROR row. Counted here anyway so
#: the per-faculty counters sum to the number of fires.
RAISED = "raised"
#: BRIEF 608: a reading step whose pass found nothing because a page or a
#: search it read could not be read (`goals.lost_sources`). NOT AN ATTEMPT: no
#: attempt is stamped, so the step is still due and is taken again by its own
#: pressure, with the lost page named on the goal (`LOOKUP_FAILED_FIELD`).
SOURCE_LOST = "source lost"
#: BRIEF 920 (b): a web step whose reading pass made no search. NOT AN
#: ATTEMPT: nothing is stamped, and the goal is asked once for a step of
#: another kind (`goals.NOT_WEB_FIELD`).
NOT_WEB = "not a web step"
OUTCOMES: tuple[str, ...] = (
    RAN, KNOB_OFF, REFRACTORY, NOTHING_TO_DO, HELD, UNREACHABLE, GATE_CLOSED, RAISED,
    SOURCE_LOST, NOT_WEB,
)


def _takes(fn: Any, name: str) -> bool:
    """BRIEF 920 (a): does `fn` accept the keyword `name`? False when it cannot
    be read (a double that predates it is called as before)."""
    import inspect

    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is inspect.Parameter.VAR_KEYWORD
                                 for p in params.values())


#: **How soon a faculty comes back after a fire that reached the tier and got
#: nothing. TASK 100 E.3, and the number Ryan may move: this line, and only
#: this line.**
#:
#: **The measured fault it answers, from the live store at 20:5xZ the same
#: night.** Preoccupation's fire at 2026-09-24T19:50:17Z could not reach tier
#: B; the failure path stamped the refractory (1800 s) as though a pass had
#: happened, so its next attempt was 20:20:17Z and the one after 20:50:17Z --
#: three attempts in an hour, all three `TierUnavailable`, every one recorded
#: in `jobs` as `success` in 7 ms. `mind_predict`, an `every_s=300` job that
#: holds no stamp, made FOURTEEN calls to the same tier at the same priority
#: in the same hour and six answered (20:12:53, 20:32:53, 20:37:52, 20:42:52
#: and 20:52:53Z). So tier B was not simply down for that hour, it was
#: FLAPPING -- which is the case a refractory charged for a failure handles
#: worst: a faculty with two shots an hour has to be lucky, one with twelve
#: does not. (Query: `model_gateway` ledger rows since 19:40Z grouped by
#: `$.tags.consumer` and `$.error`, each unwrapped once because those rows are
#: double-encoded; live store opened read-only, 2026-09-24T20:52Z.)
#:
#: It also corrects the brief this part was written from, which read the
#: 20:12:53Z success as "tier B came back at 20:12:53" -- one sample of a
#: flapping tier, and preoccupation failed twice after it.
#:
#: **The trade, and why the naive fix is wrong on its own.** Simply not
#: stamping on a failure floors `_rearm`'s `remaining` at 1 s and hammers the
#: dead tier for as long as it is dead -- task 18 finding F4, recorded in
#: `_rearm`'s docstring: `mind_replay` and `mind_belief` wrote 116.8 lines a
#: minute between them, 76.9 % of everything `brain.log` held since that
#: restart. So the retry is a floor of its own. At 300 s a dead tier takes at
#: most twelve attempts an hour per faculty, and the faculty is back within
#: five minutes of the tier answering again; `mind_predict`'s 300 s cadence is
#: the precedent, being the interval that actually landed six calls in the
#: hour preoccupation landed none. Lower buys
#: back seconds of an outage's tail and pays in log lines and connect attempts
#: against a box that is already in trouble; higher leaves a faculty silent
#: after its tier is well again. `min(refractory, RETRY_S)` is what `_rearm`
#: applies, so this can only ever make a faculty come back SOONER than its
#: refractory, never later.
RETRY_S = 300.0

#: The rules' refractory and phase per faculty, in one place so `seed` and the
#: handlers cannot drift apart. `mind-faculties.md` s10's table.
PHASES: dict[str, tuple[float, float]] = {
    "loom": (loom_engine.REFRACTORY_S, loom_engine.OFFSET_S),
    "reverie": (reverie_engine.REFRACTORY_S, reverie_engine.OFFSET_S),
    "replay": (replay_engine.REFRACTORY_S, replay_engine.OFFSET_S),
    "preoccupation": (preoccupation_engine.REFRACTORY_S, preoccupation_engine.OFFSET_S),
    "belief": (belief_engine.REFRACTORY_S, belief_engine.OFFSET_S),
}

JOB_OF = {
    "loom": LOOM_JOB,
    "reverie": REVERIE_JOB,
    "replay": REPLAY_JOB,
    "preoccupation": PREOCCUPATION_JOB,
    "belief": BELIEF_JOB,
}


class ReflectiveJobs:
    """The eight handlers, over one `MindLoop`'s store, gateway and valve."""

    def __init__(self, mind: Any, config: ReflectiveConfig | None = None) -> None:
        self.mind = mind
        self.store = mind.store
        self.gateway = getattr(mind, "gateway", None)
        self.config = config or ReflectiveConfig.from_env()
        self._scheduler: Any = None
        self.counters: dict[str, int] = {}

    # ------------------------------------------------------------ helpers

    def now(self) -> float:
        return float(self.mind.now())

    def held(self) -> bool:
        try:
            return bool(self.mind.held())
        except Exception:  # noqa: BLE001 - an unattached loop is never held
            return False

    def holder(self) -> str:
        """BRIEF 482 (1): what held this fire, in words; "" when it cannot say."""
        try:
            return str(self.mind.holder() or "")
        except Exception:  # noqa: BLE001 - an unattached loop names nothing
            return ""

    def note_held(self, what: str) -> None:
        with contextlib.suppress(Exception):
            self.mind._hold.note_held(what)

    def _bump(self, faculty: str, outcome: str) -> None:
        """Count one fire of `faculty` under what it turned out to be.

        TASK 100 E.2.3. One structure, not two: `health()["passes"]` is a VIEW
        of this (the `ran` column), so the old "how many passes" number and
        the new per-outcome table cannot drift apart the way two counters
        would (CLAUDE.md, task 44's two registries).
        """
        counts = self.counters.setdefault(faculty, {})
        counts[outcome] = counts.get(outcome, 0) + 1

    async def _counted(
        self, faculty: str, run: Callable[[], Any]
    ) -> dict[str, Any]:
        """Run one handler body and count its outcome, whatever it turns out
        to be -- including a raise, which is the one outcome that leaves a
        truthful `jobs` row.

        The body returns `(outcome, row)`: the outcome is decided at the
        branch that knows it, not inferred here from the row, because
        `loom.apply` and `replay.apply` can return a `skipped` of their own
        AFTER a successful model call ("no substrate or cap reached", "no
        answer") and folding those in with "the tier never answered" would
        rebuild the exact conflation this part exists to remove.
        """
        outcome = RAISED
        try:
            outcome, row = await run()
            return row
        finally:
            self._bump(faculty, outcome)

    def _rearm(self, faculty: str, *, state: Any = _UNREAD) -> None:
        """Put the armed job back on the clock. Always, even on a failure.

        An armed job leaves `Scheduler._next` when it fires, so a handler that
        returns without re-arming stops the faculty for the life of the
        process. The delay is the time to the *next* due moment, so a pass
        that was refused (refractory not up, held) comes back at the right
        instant rather than one full refractory later.

        **A faculty whose knob is off re-arms at its refractory, not at the
        1 s floor** (task 18 Part F, finding F4, and the ruling of 2026-09-07:
        "knob-off jobs do not re-arm at the floor; they arm at their refractory
        or not at all"). The floor exists so a pass refused for a *transient*
        reason comes back the instant it can; a knob-off pass never stamps, so
        `remaining` is computed from a stamp that never advances, is always
        non-positive, and floors at 1 s -- for ever. Measured on this box:
        `mind_replay` and `mind_belief` wrote **116.8 lines a minute** between
        them, 76.9 % of everything `brain.log` held since the restart
        (`bench/18/partF7/11-log-rate-before.txt`). The refractory is the
        right interval because it is the soonest a knob that changed could
        matter, and a knob only changes on a restart, which re-registers the
        job anyway.

        The job is still registered and still fires: `/health.mind.reflective`,
        the `jobs` table and the scheduler's shape are unchanged, which is why
        this is the fix rather than "do not register the job at all".

        **A faculty whose last fire could not reach the tier comes back at
        `min(refractory, RETRY_S)` from that attempt** (TASK 100 E.3). The
        failure no longer stamps the refractory -- an unreachable tier is the
        same category as a hold, nothing happened -- so without this clause
        `remaining` would be non-positive and floor at 1 s, which is F4's
        pathology above pointed at a dead box. Both clauses are a `max`, so
        the retry can only pull a faculty back in from the floor, never push
        it past its own phase: a fire that is not otherwise due yet keeps its
        due moment.
        """
        if self._scheduler is None:
            return
        refractory, offset = PHASES[faculty]
        now = self.now()
        #: BRIEF 490 (3): `state` is the stamp row read on a worker thread by
        #: `_rearm_off_loop`; without it, read here.
        if state is _UNREAD:
            state = mind_residents.load_reflective(self.store)
        _due, remaining = mind_residents.due(
            state, faculty, now, refractory_s=refractory, offset_s=offset
        )
        attempt = mind_residents.last_attempt(state, faculty)
        if attempt is not None:
            remaining = max(remaining, attempt + min(float(refractory), RETRY_S) - now)
        if not self.config.enabled.get(faculty, True):
            remaining = max(remaining, float(refractory))
        with contextlib.suppress(Exception):
            self._scheduler.schedule_in(JOB_OF[faculty], max(remaining, 1.0))

    async def _rearm_off_loop(self, faculty: str) -> None:
        """BRIEF 490 (3): `_rearm` with its stamp row read on a worker thread;
        the re-arm itself (the scheduler's) stays on the loop."""
        if self._scheduler is None:
            return
        state = await asyncio.to_thread(mind_residents.load_reflective, self.store)
        self._rearm(faculty, state=state)

    async def _ask(self, pass_: Any, consumer: str) -> Mapping[str, Any] | None:
        """One Tier B `complete_json`, with the yield rule on the line above.

        6.1: "ambient consumers yield while the robot is speaking". The five
        faculty jobs are armed rather than ambient (module docstring), so the
        valve is asked here instead of at the fire; it is the same
        `SpeechHold`, so `/health.mind.hold.held_by` names the faculty.
        """
        if self.gateway is None:
            return None
        if self.held():
            self.note_held(consumer)
            raise _Held
        #: BRIEF 599 (decision 216): inside an owner's deferrable scope (the
        #: mull, `run_asked`) the call is the owner's: a reply coming aborts it
        #: and the owner asks again. A faculty's own fire is its own owner
        #: (`ask_deferrable`): it does not start while a reply is coming, and
        #: aborted in flight it is asked again after the reply, unstamped.
        if deferrable.current() is not None:
            return await self._complete(pass_, consumer)
        return await ask_deferrable(getattr(self.mind, "_hold", None), consumer,
                                    lambda: self._complete(pass_, consumer))

    async def _complete(self, pass_: Any, consumer: str) -> Mapping[str, Any] | None:
        """`_ask`'s one Tier B `complete_json`."""
        return await self.gateway.complete_json(
            JsonRequest(
                tier=getattr(pass_, "tier", self.config.tier),
                priority=getattr(pass_, "priority", self.config.priority),
                deadline_s=float(getattr(pass_, "timeout_s", 20.0)),
                messages=[
                    {"role": "system", "content": pass_.system},
                    {"role": "user", "content": pass_.user},
                ],
                schema=pass_.schema,
                schema_name=consumer.split(".")[-1],
                max_tokens=int(getattr(pass_, "max_tokens", 200)),
                #: BRIEF 721: a faculty's pass is the robot thinking.
                **_sampling.request_kwargs(_sampling.THINKING),
                tags={"consumer": consumer},
            )
        )

    async def _pass(
        self,
        faculty: str,
        prepare: Callable[..., Any],
        apply: Callable[..., dict[str, Any]],
        *,
        enabled: bool,
        recheck: Callable[..., Any] | None = None,
    ) -> dict[str, Any]:
        """The shape every model-calling faculty shares: knob, refractory,
        prepare, one call, apply, stamp -- and a re-arm whatever happens.

        The body is `_pass_once`; this wrapper is the two things that must
        happen on every path out of it, in the order they must happen in: the
        outcome is counted (TASK 100 E.2.3, `_counted`) and the job is put back
        on the clock (`_rearm`, which reads the stamp `_pass_once` just wrote).
        """
        job = JOB_OF[faculty]
        try:
            return await self._counted(
                faculty,
                lambda: self._pass_once(
                    faculty, prepare, apply, enabled=enabled, recheck=recheck
                ),
            )
        finally:
            await self._rearm_off_loop(faculty)
            log.debug("job %s re-armed", job)

    async def _pass_once(
        self,
        faculty: str,
        prepare: Callable[..., Any],
        apply: Callable[..., dict[str, Any]],
        *,
        enabled: bool,
        recheck: Callable[..., Any] | None = None,
        phase: tuple[float, float] | None = None,
        unparsed_is_answer: bool = False,
        want: float = 1.0,
    ) -> tuple[str, dict[str, Any]]:
        """One fire. Returns `(outcome, row)` -- the outcome named by the
        branch that took it, which is the only place it is known for certain.

        364: `unparsed_is_answer` is for a faculty that must tell "the tier
        answered with text that is not JSON" from "the tier did not answer"
        (`mind.say`: unreachable must never read as an answer, and garbage
        must never read as unreachable). With it, a `BadJson` reaches `apply`
        as a reply of None -- a refusal there, and a pass that RAN -- instead
        of the unreachable branch. Off (every faculty before 364), unchanged.
        """
        if not enabled:
            return KNOB_OFF, {"skipped": KNOB_OFF}
        now = self.now()
        refractory, offset = phase if phase is not None else PHASES[faculty]
        #: BRIEF 618: the stamp row and every stamp below on a worker thread
        #: (`mind_say` asks through here, so this is the decider's path).
        state = await asyncio.to_thread(mind_residents.load_reflective, self.store)
        ready, remaining = mind_residents.due(
            state, faculty, now, refractory_s=refractory, offset_s=offset, want=want
        )
        if not ready:
            #: BRIEF 484 (9): held by the faculty's pressure (the outcome keeps
            #: its `refractory` word for the census; the row names the term).
            return REFRACTORY, {"skipped": REFRACTORY, "in_s": round(remaining, 1),
                                "held_by": FACULTY_BAR}
        pass_ = await asyncio.to_thread(prepare, self.store, now)
        if pass_ is None:
            # A pass with nothing to look at has still run: the stamp moves
            # so the faculty does not re-prepare every ten seconds.
            await asyncio.to_thread(mind_residents.stamp, self.store, faculty, now)
            return NOTHING_TO_DO, {"skipped": NOTHING_TO_DO}
        try:
            reply = await self._ask(pass_, f"mind.{faculty}")
        except (_Held, AmbientHeld, AmbientAborted):
            # Not a run: the stamp stays where it is and the re-arm below
            # brings the faculty back as soon as the reply is over. BRIEF 482
            # (1): and WHAT held it, so a mull row can name it. BRIEF 599: the
            # gateway's own hold, and a call a reply coming aborted (the
            # owner's scope asks again), are not an unreachable tier either:
            # no attempt is stamped, so the step is still due when it reruns.
            return HELD, {"skipped": HELD, HELD_BY: self.holder()}
        except BadJson as exc:
            if not unparsed_is_answer:
                log.info("%s: model call failed (%s: %s)", faculty,
                         type(exc).__name__, exc)
                await asyncio.to_thread(mind_residents.stamp_attempt,
                                        self.store, faculty, now, error=str(exc)[:120])
                return UNREACHABLE, {"skipped": UNREACHABLE}
            reply = None
        except Exception as exc:  # noqa: BLE001 - a dead tier is not a lost job
            # TASK 100 E.3: not a run either, for exactly the reason the line
            # above gives. The ATTEMPT is stamped (so `_rearm` comes back at
            # `RETRY_S` rather than at the 1 s floor) and the refractory stamp
            # is left where it is, so a dead tier does not cost the faculty a
            # full refractory it never spent thinking.
            log.info("%s: model call failed (%s: %s)", faculty, type(exc).__name__, exc)
            await asyncio.to_thread(mind_residents.stamp_attempt,
                                    self.store, faculty, now, error=str(exc)[:120])
            return UNREACHABLE, {"skipped": UNREACHABLE}
        #: BRIEF 697c (1): a pass that carries `lines` (loom, reverie,
        #: preoccupation) is handed its line to him and every open item's line
        #: as vectors, made now, at minting, so a repeat reinforces.
        if hasattr(pass_, "lines") and isinstance(reply, Mapping):
            from . import line_repeat

            pass_.lines = await line_repeat.line_vectors(
                self.store, self.gateway, [reply.get(mind_residents.TO_HIM_FIELD)],
                now=now, origin=faculty)
        out = (
            await asyncio.to_thread(apply, self.store, now, reply, pass_)
            if recheck is None
            else await asyncio.to_thread(
                apply, self.store, now, reply, pass_, recheck=recheck)
        )
        await asyncio.to_thread(mind_residents.stamp, self.store, faculty, now)
        return RAN, out

    # ----------------------------------------------------------- the jobs

    def _heard(self) -> dict[str, Any]:
        """BRIEF 443: his turns on the robot's session, for the substrate."""
        from ..row_keys import HIS_TURN_SOURCES

        return {"session_id": str(self.mind.config.session_id or ""),
                "his_sources": HIS_TURN_SOURCES}

    async def run_loom(self) -> dict[str, Any]:
        return await self._pass(
            "loom",
            lambda store, now: loom_engine.prepare(store, now, loom_engine.LOOM,
                                                   **self._heard()),
            loom_engine.apply,
            enabled=self.config.loom,
        )

    async def run_reverie(self) -> dict[str, Any]:
        return await self._pass(
            "reverie",
            lambda store, now: loom_engine.prepare(store, now, reverie_engine.REVERIE,
                                                   **self._heard()),
            loom_engine.apply,
            enabled=self.config.reverie,
        )

    async def run_replay(self) -> dict[str, Any]:
        return await self._pass(
            "replay",
            lambda store, now: replay_engine.prepare(
                store, now, session_id=self.mind.config.session_id
            ),
            replay_engine.apply,
            enabled=self.config.replay,
        )

    def relief_due(self, now: float, *, want: float = 1.0) -> tuple[bool, str, float]:
        """344: may `mind_relief` be asked now? `(due, why not, seconds)`.

        THE PICKER ASKS THIS BEFORE IT STARTS A DELIBERATION, so "declined" is
        decided without a task and without a model call, and it is a
        different fact from a deliberation that ran and chose against music.
        Three ways to say no, each its own word:

          * the knob is off (`KNOB_OFF`);
          * the 600 s refractory since the last deliberation that ran
            (`REFRACTORY`) -- the stamp `_pass_once` writes on a run;
          * a recent attempt that never reached the tier
            (`UNREACHABLE`), held off for `min(refractory, RETRY_S)` from that
            attempt -- the same floor `_rearm` gives a scheduled faculty, so a
            dead Tier B is not asked every ten-second tick.
        """
        return self.asked_due(relief_engine.NAME, RELIEF_PHASE, now,
                              enabled=self.config.relief, want=want)

    def asked_due(self, name: str, phase: tuple[float, float], now: float, *,
                  enabled: bool = True, want: float = 1.0) -> tuple[bool, str, float]:
        """364: `relief_due`'s body, for ANY asked faculty. `(due, why not, s)`.

        Extracted rather than copied when `mind_say` became the second faculty
        that is asked rather than armed: the knob, the refractory since the
        last pass that ran, and the retry floor after an unreachable attempt,
        read from the same stamps `_pass_once` writes.
        """
        if not enabled:
            return False, KNOB_OFF, 0.0
        refractory, offset = phase
        state = mind_residents.load_reflective(self.store)
        ready, remaining = mind_residents.due(
            state, name, now, refractory_s=refractory, offset_s=offset, want=want)
        if not ready:
            return False, REFRACTORY, remaining
        attempt = mind_residents.last_attempt(state, name)
        if attempt is not None:
            left = attempt + min(float(refractory), RETRY_S) - now
            if left > 0:
                return False, UNREACHABLE, left
        return True, "", 0.0

    def faculty_due(self, faculty: str, now: float) -> tuple[bool, str, float]:
        """354: may an ARMED faculty be run on demand now? `relief_due`'s shape.

        `remember` (a deliberation's choice) runs replay or reverie through
        its own `run_*` handler, and this is the question asked FIRST, so a
        faculty inside its own refractory is declined without a task and
        without a model call -- the same three words `relief_due` says, from
        the same stamps the scheduled fire reads: the knob (`KNOB_OFF`), the
        refractory and its first-fire phase (`REFRACTORY`), and the retry
        floor after an unreachable tier (`UNREACHABLE`).
        """
        if not self.config.enabled.get(faculty, False):
            return False, KNOB_OFF, 0.0
        refractory, offset = PHASES[faculty]
        state = mind_residents.load_reflective(self.store)
        ready, remaining = mind_residents.due(
            state, faculty, now, refractory_s=refractory, offset_s=offset)
        if not ready:
            return False, REFRACTORY, remaining
        attempt = mind_residents.last_attempt(state, faculty)
        if attempt is not None:
            left = attempt + min(float(refractory), RETRY_S) - now
            if left > 0:
                return False, UNREACHABLE, left
        return True, "", 0.0

    async def run_relief(
        self, context: Mapping[str, Any], *, budget_s: float | None = None,
        want: float = 1.0,
    ) -> dict[str, Any]:
        """344: one deliberation, through the same `_pass_once` as the rest.

        Returns the row `relief.apply` built, with `outcome` beside it -- the
        harness's own word for what happened (`RAN`, `REFRACTORY`, `HELD`,
        `UNREACHABLE`, `KNOB_OFF`) -- so the caller can never read a tier that
        did not answer as a robot that decided against music.

        **THE BUDGET IS ENFORCED HERE, AROUND THE WHOLE PASS.** A
        non-streaming call's deadline is an httpx read timeout, which a slow
        but trickling engine never trips. An answer that has not arrived in
        `budget_s` is an attempt that reached nothing: the attempt is stamped
        (so `relief_due` holds the faculty off at the retry floor) and the
        refractory is NOT, exactly as `_pass_once` treats any other failure.
        """
        return await self.run_asked(
            relief_engine.NAME,
            lambda store, now: relief_engine.prepare(store, now, context=context),
            relief_engine.apply,
            phase=RELIEF_PHASE, enabled=self.config.relief,
            budget_s=float(relief_engine.TIMEOUT_S if budget_s is None else budget_s),
            want=want)

    def goal_step_due(self, now: float) -> tuple[bool, str, float]:
        """BRIEF 370: may one step of the open goal be taken now? Relief's
        knob and the retry floor after an unreachable tier.

        BRIEF 483: NO REFRACTORY. Not `asked_due`, whose retry floor is
        `min(refractory, RETRY_S)` and would vanish with it: an unreachable
        tier still waits `RETRY_S`, a step that ran does not wait at all."""
        if not self.config.relief:
            return False, KNOB_OFF, 0.0
        state = mind_residents.load_reflective(self.store)
        attempt = mind_residents.last_attempt(state, goals_engine.STEP_NAME)
        if attempt is not None:
            left = attempt + RETRY_S - now
            if left > 0:
                return False, UNREACHABLE, left
        return True, "", 0.0

    async def run_goal_step(self, goal_id: str, *, by: str = "",
                            read: Callable[..., Any] | None = None) -> dict[str, Any]:
        """BRIEF 370: ONE step of the open enrichment goal, Tier B on the
        reflective lane, through `run_asked` (the speech hold, the budget, the
        attempt stamp, the counters). Only an answer that RAN reaches
        `goals.apply_step`, so an unreachable tier or a timeout advances
        nothing and is not a step.

        BRIEF 372: a step the plan marked as READING is not a Tier B call: it
        is the inner life's existing reading pass (`read`, else the loop's
        `inner_life.mull`) on the goal's question -- `_reading_step`."""
        routed = await self._project_route(goal_id, by=by, read=read)
        if routed is not None:
            return routed
        reading = await asyncio.to_thread(goals_engine.reading_step, self.store, goal_id)
        if reading is not None:
            return await self._reading_step(reading, by=by, read=read)
        return await self.run_asked(
            goals_engine.STEP_NAME,
            lambda store, now: goals_engine.prepare_step(store, now, goal_id=goal_id,
                                                         by=by),
            goals_engine.apply_step,
            phase=GOAL_STEP_PHASE, enabled=self.config.relief,
            budget_s=float(goals_engine.STEP_TIMEOUT_S))

    async def run_goal_daily_step(self, goal_id: str, *, by: str = "",
                                  read: Callable[..., Any] | None = None
                                  ) -> dict[str, Any]:
        """BRIEF 451 (4): the day's ONE step on a goal of the nightly pass,
        through the same harness and under the same name, refractory and
        budget as 370's step (`goal_step_due` is its gate too; 483: no
        refractory). Only an answer
        that RAN reaches `goals.apply_daily_step`, which refuses a second
        step in one robot-day.

        BRIEF 492: a step that LOOKS IT UP is carried out, not imagined: the
        inner life's reading pass (`read`, else the loop's `inner_life.mull`)
        on it, `_reading_step`'s route, recorded by `goals.record_lookup`;
        then ONE Tier B pass writes the next step from the finding, or closes
        the goal with what it came to (`_next_from_finding`)."""
        routed = await self._project_route(goal_id, by=by, read=read)
        if routed is not None:
            return routed
        lookup = await asyncio.to_thread(goals_engine.lookup_step, self.store, goal_id)
        if lookup is not None:
            out = await self._reading_step(lookup, by=by, read=read,
                                           record=goals_engine.record_lookup)
            if out.get("advanced"):
                out["next"] = await self._next_from_finding(goal_id, by=by)
            return out
        return await self.run_asked(
            goals_engine.STEP_NAME,
            lambda store, now: goals_engine.prepare_daily_step(store, now,
                                                               goal_id=goal_id, by=by),
            goals_engine.apply_daily_step,
            phase=GOAL_STEP_PHASE, enabled=self.config.relief,
            budget_s=float(goals_engine.STEP_TIMEOUT_S))

    async def _project_route(self, goal_id: str, *, by: str,
                             read: Callable[..., Any] | None) -> dict[str, Any] | None:
        """BRIEF 911 (P1): a goal step on a PROJECT, or None (the ordinary
        step). `projects.route` (off the loop, 618) says which: a start the
        friction lets through, or a replan, is the ONE Tier A plan call
        (`projects.prepare_plan`/`apply_plan`); a project's step works its
        current stage (`_project_step`). A start the friction holds wrote its
        row there and is the ordinary step."""
        which = await asyncio.to_thread(projects_engine.route, self.store, goal_id,
                                        self.now())
        if which == projects_engine.PLAN_NAME:
            return await self.run_asked(
                projects_engine.PLAN_NAME,
                lambda store, now: projects_engine.prepare_plan(store, now,
                                                                goal_id=goal_id, by=by),
                projects_engine.apply_plan,
                phase=GOAL_STEP_PHASE, enabled=self.config.relief,
                budget_s=float(projects_engine.PLAN_TIMEOUT_S))
        if which == projects_engine.STEP_NAME:
            return await self._project_step(goal_id, by=by, read=read)
        return None

    async def _project_step(self, goal_id: str, *, by: str,
                            read: Callable[..., Any] | None) -> dict[str, Any]:
        """BRIEF 911 (c): ONE act on the current stage -- the inner life's
        reading pass when the stage looks something up, else one Tier B pass
        that writes the work -- its result written to the page's work
        (`page.work`); then ONE judgement against the stage's `done_when` on
        what was written (`projects.apply_judge`: done, not yet, or replan)."""
        found = await asyncio.to_thread(projects_engine.reading, self.store, goal_id)
        if found is not None:
            if self.held():
                self.note_held(f"mind.{projects_engine.STEP_NAME}")
                return {"outcome": HELD, "goal": goal_id, HELD_BY: self.holder()}
            if read is None:
                read = getattr(getattr(self.mind, "inner_life", None), "mull", None)
            if read is None:
                return {"outcome": UNREACHABLE, "goal": goal_id,
                        "refused": "no reading pass is wired"}
            try:
                got = await read(why=str(found["why"]), topic=str(found["topic"]),
                                 now=self.now())
            except Exception as exc:  # noqa: BLE001 - a failed reading adds nothing
                log.info("project %s: the reading pass failed (%s: %s)", goal_id,
                         type(exc).__name__, exc)
                got = {"skipped": f"{type(exc).__name__}: {exc}"}
            out = await asyncio.to_thread(projects_engine.record_reading, self.store,
                                          found, got, now=self.now(), by=by)
            out = {"outcome": RAN if out.get("advanced") else UNREACHABLE, **out}
        else:
            out = await self.run_asked(
                projects_engine.STEP_NAME,
                lambda store, now: projects_engine.prepare_step(store, now,
                                                                goal_id=goal_id, by=by),
                projects_engine.apply_step,
                phase=GOAL_STEP_PHASE, enabled=self.config.relief,
                budget_s=float(projects_engine.STEP_TIMEOUT_S))
        work_n = out.get("work_n")
        if not out.get("advanced") or not work_n:
            return out
        out["judged"] = await self.run_asked(
            projects_engine.JUDGE_NAME,
            lambda store, now: projects_engine.prepare_judge(
                store, now, goal_id=goal_id, work_n=int(work_n), by=by),
            projects_engine.apply_judge,
            phase=GOAL_STEP_PHASE, enabled=self.config.relief,
            budget_s=float(projects_engine.STEP_TIMEOUT_S))
        return out

    async def run_goal_propose(self, want: str, *, by: str = "", session: str = "",
                               tz: str = "") -> dict[str, Any]:
        """BRIEF 495 (1), (3): ONE day proposal of a goal from a held want
        (`goals.prepare_propose` / `goals.apply_propose`: the nightly pass's
        rules), one Tier B pass in the step faculty's harness, under its own
        name (`goals.PROPOSE_NAME`) and relief's knob. Nothing to propose from
        is `NOTHING_TO_DO`; an unreachable tier mints nothing."""
        zone = str(tz or "") or goals_engine.DEFAULT_TZ
        return await self.run_asked(
            goals_engine.PROPOSE_NAME,
            lambda store, now: goals_engine.prepare_propose(
                store, now, want=want, session=session, tz=zone, by=by),
            goals_engine.apply_propose_and_project,
            phase=GOAL_STEP_PHASE, enabled=self.config.relief,
            budget_s=float(goals_engine.PROPOSE_TIMEOUT_S))

    async def run_task(self, ident: str, *,
                       read: Callable[..., Any] | None = None) -> dict[str, Any]:
        """BRIEF 513 (3): a due task of the robot's own hand (search, look),
        carried out with nobody there: the inner life's reading pass on it
        (`intentions.task_reading`), recorded by `intentions.record_task_finding`
        (done, and what it found told as a finding is). Relief's knob, and it
        yields to his voice; nothing read leaves it due."""
        from mind import intentions as intentions_engine

        if not self.config.relief:
            return {"outcome": KNOB_OFF, "id": ident}
        now = self.now()
        reading = await asyncio.to_thread(intentions_engine.task_reading, self.store,
                                          ident, now=now)
        if reading is None:
            return {"outcome": NOTHING_TO_DO, "id": ident}
        if self.held():
            self.note_held("mind.task")
            return {"outcome": HELD, "id": ident, HELD_BY: self.holder()}
        if read is None:
            read = getattr(getattr(self.mind, "inner_life", None), "mull", None)
        if read is None:
            return {"outcome": UNREACHABLE, "id": ident, "refused": "no reading pass is wired"}
        try:
            got = await read(why=str(reading.get("why") or ""),
                             topic=str(reading.get("topic") or ""), now=now)
        except Exception as exc:  # noqa: BLE001 - a failed reading leaves it due
            log.info("task %s: the reading pass failed (%s: %s)", ident,
                     type(exc).__name__, exc)
            got = {"skipped": f"{type(exc).__name__}: {exc}"}
        out = await asyncio.to_thread(intentions_engine.record_task_finding, self.store,
                                      ident, got, now=self.now(), by="own_hand")
        return {"outcome": RAN if out.get("advanced") else UNREACHABLE, **out}

    async def _next_from_finding(self, goal_id: str, *, by: str) -> dict[str, Any]:
        """BRIEF 492: the next step written from the finding (or the goal
        closed), one Tier B pass in the step faculty's harness. Unreachable:
        the goal stays stepless and the step faculty asks again (480)."""
        return await self.run_asked(
            goals_engine.STEP_NAME,
            lambda store, now: goals_engine.prepare_next_from_finding(
                store, now, goal_id=goal_id, by=by),
            goals_engine.apply_next_from_finding,
            phase=GOAL_STEP_PHASE, enabled=self.config.relief,
            budget_s=float(goals_engine.STEP_TIMEOUT_S))

    async def _reading_step(self, reading: Mapping[str, Any], *, by: str,
                            read: Callable[..., Any] | None,
                            record: Callable[..., dict[str, Any]] | None = None
                            ) -> dict[str, Any]:
        """BRIEF 372: one READING step, counted under the step's own name.

        The words `goal_step_due` says (the knob, the retry floor), then
        the speech hold, then ONE reading pass under that pass's own
        `research_budget` and timeout -- no new destination and no new tool.
        Something read: the step is recorded
        (`goals.record_reading`) and the refractory stamped, `RAN`. Nothing
        read (a refused engine, nothing sourced, a budget spent): the goal
        does not advance, nothing is counted on it, and the ATTEMPT is
        stamped, as an unreachable tier's is -- `UNREACHABLE`.
        """
        name = goals_engine.STEP_NAME
        goal_id = str(reading.get("goal_id") or "")
        box: dict[str, str] = {}

        async def once() -> tuple[str, dict[str, Any]]:
            outcome, row = await self._reading_once(reading, goal_id, by=by, read=read,
                                                    record=record)
            box["outcome"] = outcome
            return outcome, row

        row = await self._counted(name, once)
        outcome = box.get("outcome", RAISED)
        out = {"outcome": outcome, "reading": True, **row}
        if outcome != RAN:
            out["why_not"] = str(row.get("refused") or row.get("skipped") or outcome)
        return out

    async def _reading_once(self, reading: Mapping[str, Any], goal_id: str, *,
                            by: str, read: Callable[..., Any] | None,
                            record: Callable[..., dict[str, Any]] | None = None
                            ) -> tuple[str, dict[str, Any]]:
        name = goals_engine.STEP_NAME
        if not self.config.relief:
            return KNOB_OFF, {"skipped": KNOB_OFF, "advanced": False, "goal": goal_id}
        now = self.now()
        due, why_not, left = self.goal_step_due(now)
        if not due:
            return why_not, {"skipped": why_not, "advanced": False, "goal": goal_id,
                             "in_s": round(left, 1)}
        if self.held():
            #: Yield to his voice: not a run, nothing stamped.
            self.note_held(f"mind.{name}")
            return HELD, {"skipped": HELD, "advanced": False, "goal": goal_id,
                          HELD_BY: self.holder()}
        if read is None:
            read = getattr(getattr(self.mind, "inner_life", None), "mull", None)
        if read is None:
            mind_residents.stamp_attempt(self.store, name, now,
                                         error="no reading pass is wired")
            return UNREACHABLE, {"advanced": False, "goal": goal_id,
                                 "refused": "no reading pass is wired"}
        from ..tools import web

        try:
            #: BRIEF 621 (3): the pass does not re-issue a search its goal
            #: already made for nothing (`web.searched_empty`).
            #: BRIEF 920 (a): the pass is run FOR this goal and carries its id,
            #: so what it finds is the goal's (`goals.findings_of`).
            kw: dict[str, Any] = {"goal": goal_id} if _takes(read, "goal") else {}
            with web.searched_empty(reading.get(goals_engine.SEARCHED_EMPTY_FIELD) or ()):
                got = await read(why=str(reading.get("why") or ""),
                                 topic=str(reading.get("topic") or ""), now=now, **kw)
        except Exception as exc:  # noqa: BLE001 - a failed reading is not a step
            log.info("%s: the reading pass failed (%s: %s)", name,
                     type(exc).__name__, exc)
            got = {"skipped": f"{type(exc).__name__}: {exc}"}
        out = await asyncio.to_thread(record or goals_engine.record_reading, self.store,
                                      goal_id, got, now=now, by=by)
        if not out.get("advanced") and out.get(goals_engine.NOT_AN_ATTEMPT):
            #: BRIEF 920 (b): a web step that searched nothing is not an
            #: attempt: nothing stamped; the goal is asked for another kind.
            log.info("%s: the web step made no search; not an attempt, and the goal "
                     "is asked for a recall, a watch or one question", name)
            return NOT_WEB, out
        if not out.get("advanced") and goals_engine.lost_sources(got):
            #: BRIEF 608: the pass LOST ITS SOURCE (a page or a search it read
            #: could not be read) and found nothing else. That is not an attempt
            #: made: nothing is stamped, the step stays due, and the lost page
            #: is named on the goal for the pass that takes it again.
            lost = goals_engine.lost_sources(got)
            log.info("%s: the reading found nothing; its source could not be read "
                     "(%s); the step stays due", name, "; ".join(lost)[:300])
            return SOURCE_LOST, {**out, "lost": lost}
        if not out.get("advanced"):
            mind_residents.stamp_attempt(self.store, name, now,
                                         error=str(out.get("refused") or "")[:120])
            return UNREACHABLE, out
        mind_residents.stamp(self.store, name, now)
        if out.get("row") is not None and self.gateway is not None:
            #: BRIEF 566: the finding embedded at its write, off the turn
            #: (this is the reflective lane), so `recall_memory` finds it by
            #: vector from now; one missed is the nightly backfill's.
            from ..context import findings

            await findings.embed_rows(self.store, self.gateway, [int(out["row"])])
            #: BRIEF 712 (1): and its nearness to what the goal already held.
            from . import yield_near

            await asyncio.to_thread(yield_near.refine_rows, self.store, [int(out["row"])])
        return RAN, out

    async def run_asked(
        self, name: str, prepare: Callable[..., Any],
        apply: Callable[..., dict[str, Any]], *, phase: tuple[float, float],
        enabled: bool, budget_s: float, unparsed_is_answer: bool = False,
        want: float = 1.0,
    ) -> dict[str, Any]:
        """364: `run_relief`'s body, for ANY asked faculty -- relief's and
        `mind_say`'s one harness, not a copy of it.

        One `_pass_once` under a budget enforced around the whole pass, counted
        under `name`, returning the faculty's own row with `outcome` (and, for
        anything but `RAN`, `why_not`) beside it. An answer that has not arrived
        in `budget_s` is an UNREACHABLE attempt: the attempt is stamped and the
        refractory is not.
        """
        budget = float(budget_s)
        box: dict[str, str] = {}

        async def attempt() -> tuple[str, dict[str, Any]]:
            try:
                return await asyncio.wait_for(
                    self._pass_once(name, prepare, apply, enabled=enabled,
                                    phase=phase,
                                    unparsed_is_answer=unparsed_is_answer,
                                    want=want),
                    timeout=budget,
                )
            except TimeoutError:
                mind_residents.stamp_attempt(
                    self.store, name, self.now(),
                    error=f"no answer within {budget:g} s")
                return UNREACHABLE, {"skipped": UNREACHABLE, "timeout_s": budget}

        async def once() -> tuple[str, dict[str, Any]]:
            #: BRIEF 599 (decision 216): 598's two things around the whole
            #: pass, so the wait is never charged to the budget. It does not
            #: start while a reply is coming; a reply coming aborts its call in
            #: flight (HELD, nothing stamped) and it runs again after. Inside
            #: the mull's scope the loss is the mull's, which reruns (598).
            outer = deferrable.current() is not None or deferrable.in_reply()
            while True:
                if not outer:
                    await wait_to_start(getattr(self.mind, "_hold", None))
                with deferrable.deferrable(f"mind.{name}") as scope:
                    outcome, row = await attempt()
                if outer or not scope.lost:
                    break
                log.info("%s: its call was aborted for a reply coming; it is due "
                         "again and runs after the reply", name)
            box["outcome"] = outcome
            return outcome, row

        row = await self._counted(name, once)
        outcome = box.get("outcome", RAISED)
        out = {"outcome": outcome, **row}
        if outcome != RAN:
            #: The reason in words, so the caller's status and row can say WHY
            #: nothing was decided: the budget, or the tier's own error as
            #: `_pass_once` stamped it.
            state = mind_residents.load_reflective(self.store)
            out["why_not"] = (f"no answer within {budget:g} s" if "timeout_s" in row
                              else str(state.get(mind_residents.error_key(name))
                                       or outcome)
                              if outcome == UNREACHABLE else outcome)
        return out

    async def run_preoccupation(self) -> dict[str, Any]:
        return await self._pass(
            "preoccupation",
            lambda store, now: preoccupation_engine.prepare(store, now, **self._heard()),
            preoccupation_engine.apply,
            enabled=self.config.preoccupation,
            recheck=self._preoccupation_recheck() if self.config.preoccupation_recheck
            else None,
        )

    def _preoccupation_recheck(self) -> Callable[..., bool | None] | None:
        """TASK 90 D.7: the second read, as a SYNC callable `apply` can call.

        `apply` runs in a worker thread (`asyncio.to_thread` above), and the
        model call is a coroutine on this loop, so the bridge is explicit:
        the closure hands the coroutine back to the captured loop and blocks
        on the future. Without capturing the loop here there is nothing to
        hand it to -- inside the thread there is no running loop.

        The deadline is the engine's `RESOLVED_CHECK_TIMEOUT_S`, applied on
        BOTH sides: as the request's own and as the wait on the future, so a
        gateway that never answers cannot pin the faculty's thread open.

        Anything that goes wrong -- no gateway, speech hold, timeout, a raise
        -- propagates, and `_refused_by_recheck` turns it into the
        `why="check failed"` refusal. That is fail-closed by the ruling of
        2026-09-24, and the concern is dropped for the pass rather than
        voiced unchecked.
        """
        if self.gateway is None:
            return None
        loop = asyncio.get_running_loop()

        def recheck(text: str, beats: Any) -> bool | None:
            async def call() -> Mapping[str, Any] | None:
                #: BRIEF 599: the recheck is a call of its pass (`_pass`): a
                #: reply coming holds it the way `held()` always did, and its
                #: thread's own timeout is no place to wait. Fail-closed: the
                #: concern is dropped for this pass, voiced unchecked never.
                hold = getattr(self.mind, "_hold", None)
                deferring = getattr(hold, "deferring", None)
                if self.held() or (callable(deferring) and deferring()):
                    self.note_held(preoccupation_engine.RESOLVED_CHECK_CONSUMER)
                    raise _Held
                with deferrable.deferrable(
                        preoccupation_engine.RESOLVED_CHECK_CONSUMER, nested=True):
                    return await self._recheck_call(text, beats)

            future = asyncio.run_coroutine_threadsafe(call(), loop)
            reply = future.result(
                timeout=preoccupation_engine.RESOLVED_CHECK_TIMEOUT_S)
            if not isinstance(reply, Mapping):
                return None  # no answer -> "check failed", not "not resolved"
            return bool(reply.get("resolved"))

        return recheck

    async def _recheck_call(self, text: str, beats: Any) -> Mapping[str, Any] | None:
        """The preoccupation recheck's one Tier B call."""
        return await self.gateway.complete_json(
            JsonRequest(
                tier=preoccupation_engine.TIER,
                priority=preoccupation_engine.PRIORITY,
                deadline_s=preoccupation_engine.RESOLVED_CHECK_TIMEOUT_S,
                messages=[
                    {"role": "system",
                     "content": preoccupation_engine.RESOLVED_CHECK_SYSTEM},
                    {"role": "user",
                     "content": preoccupation_engine.resolution_check_user(text, beats)},
                ],
                schema=preoccupation_engine.RESOLVED_CHECK_SCHEMA,
                schema_name="resolved_check",
                max_tokens=preoccupation_engine.RESOLVED_CHECK_MAX_TOKENS,
                #: BRIEF 721: a closed yes/no on a concern is judging.
                **_sampling.request_kwargs(_sampling.JUDGING),
                tags={"consumer": preoccupation_engine.RESOLVED_CHECK_CONSUMER},
            )
        )

    async def run_belief(self) -> dict[str, Any]:
        """The one faculty with no model call (`beliefs.py`, s10.4).

        So it has no `model unreachable` outcome and needs no attempt stamp:
        its only failure is a raise out of `tick`, which the scheduler already
        records as an ERROR row and `_counted` counts as `raised`.
        """
        try:
            return await self._counted("belief", self._belief_once)
        finally:
            await self._rearm_off_loop("belief")

    async def _belief_once(self) -> tuple[str, dict[str, Any]]:
        if not self.config.belief:
            return KNOB_OFF, {"skipped": KNOB_OFF}
        now = self.now()
        refractory, offset = PHASES["belief"]
        state = mind_residents.load_reflective(self.store)
        ready, remaining = mind_residents.due(
            state, "belief", now, refractory_s=refractory, offset_s=offset
        )
        if not ready:
            return REFRACTORY, {"skipped": REFRACTORY, "in_s": round(remaining, 1)}
        out = await asyncio.to_thread(belief_engine.tick, self.store, now)
        mind_residents.stamp(self.store, "belief", now)
        return RAN, out

    async def run_curiosity_decay(self) -> dict[str, Any]:
        """`IV:2551-2555`, `curiosity.py:538-591`: the decay commit."""
        if not self.config.curiosity_decay:
            return {"skipped": KNOB_OFF}
        #: BRIEF 938: the pass reads the mind's stop between its batches, so
        #: `stop.mind` waits one batch for it, never the whole pass.
        from ..store.holders import stopping

        return await asyncio.to_thread(
            mind_residents.decay_curiosities, self.store, self.now(), should_stop=stopping
        )

    async def run_rest_beats(self) -> dict[str, Any]:
        """`IV:2512-2545`: a moment on every `resting` flip."""
        if not self.config.rest_beats:
            return {"skipped": KNOB_OFF}
        return await asyncio.to_thread(mind_residents.rest_beats, self.store, self.now())

    async def run_writeback(self) -> dict[str, Any]:
        """`IV:515-526,980-1038`: fold a voiced realization back as a moment."""
        if not self.config.writeback:
            return {"skipped": KNOB_OFF}
        return await asyncio.to_thread(
            self._drain_once, self.store, self.now(), self.config.writebacks
        )

    @staticmethod
    def _drain_once(store: Any, now: float, knobs: Mapping[str, bool]) -> dict[str, Any]:
        return mind_residents.writeback_drain(
            store,
            now,
            enabled=knobs,
            on_voiced=preoccupation_engine.cool_from_writeback,
        )

    # -------------------------------------------------------------- wiring

    def handlers(self) -> dict[str, Any]:
        return {
            LOOM_JOB: self.run_loom,
            REVERIE_JOB: self.run_reverie,
            REPLAY_JOB: self.run_replay,
            PREOCCUPATION_JOB: self.run_preoccupation,
            BELIEF_JOB: self.run_belief,
            DECAY_JOB: self.run_curiosity_decay,
            REST_JOB: self.run_rest_beats,
            WRITEBACK_JOB: self.run_writeback,
        }

    def health(self) -> dict[str, Any]:
        """What `/health.mind.reflective` reports.

        And as of TASK 100 E.2.3 it really does: `MindLoop._reflective_health`
        is the caller this sentence named from the day it was written and did
        not have until then.
        """
        state = mind_residents.load_reflective(self.store)
        return {
            "enabled": self.config.enabled,
            #: TASK 90 D.7: not in `enabled`, which is the faculty map -- this
            #: is a modifier on one faculty, not a faculty. It is reported so
            #: an operator can see whether the second read is on without
            #: reading the environment.
            "preoccupation_recheck": self.config.preoccupation_recheck,
            "writeback": self.config.writebacks,
            "phases": {k: {"refractory_s": v[0], "offset_s": v[1]} for k, v in PHASES.items()},
            "retry_s": RETRY_S,
            #: **264: `last` IS THE REFRACTORY STAMP AND IS NOT A FIRE.**
            #: `residents.seed` writes this key at boot for every unseen
            #: faculty, so a faculty that has never run carries a value
            #: here. Kept under its own name because the scheduler's
            #: question -- when is this due again -- is answered by it, and
            #: a reader asking that is not asking whether it ran.
            "last": {k: state.get(mind_residents.run_key(k)) for k in PHASES},
            #: **AND THE FIRE, ABSENT UNTIL ONE HAPPENS.** Written only by
            #: `residents.stamp`, which runs on an executed pass. A faculty
            #: that has never fired has NO KEY here -- not `None`, not 0 --
            #: so `fired` and `last` disagreeing is the readable form of
            #: "seeded but never run", which is what belief has been since
            #: 2026-09-07 while `last` said otherwise (results 263 part 7).
            "fired": {k: state[mind_residents.fired_key(k)]
                      for k in PHASES if mind_residents.fired_key(k) in state},
            # TASK 100 E.3. `last` is the last PASS; this is the last fire that
            # reached the tier and got nothing, and the error it got. They are
            # two keys because they are two facts: a `last_attempt` newer than
            # `last` is a faculty currently retrying against a tier that is not
            # answering, which is precisely the state the 19:50:17Z fire was in
            # while its `jobs` row read `success`. `error` is cleared by the
            # next clean stamp (E.2.1), so a string here is about the failure
            # at `last_attempt` and no older one.
            "last_attempt": {
                k: state.get(mind_residents.attempt_key(k)) for k in PHASES
            },
            "error": {k: state.get(mind_residents.error_key(k)) for k in PHASES},
            # TASK 100 E.2.3. `passes` keeps its old meaning exactly -- fires
            # that reached `apply` -- and is a VIEW of `outcomes` rather than a
            # second counter, so the two cannot disagree. `outcomes` is the
            # answer to "is this faculty firing or declining, and why", which
            # before this existed only in `brain.log`: `Scheduler._run_capped`
            # discards the handler's return value and writes `success` with
            # `detail=""` for all six outcomes, and these jobs are `quiet` so
            # no history row carries it either.
            #
            # In-memory, so it counts THIS process's fires and resets on a
            # restart -- which is the honest shape for a question about what a
            # running brain is doing; the facts that must survive a restart are
            # the three state-backed keys above and `unheard` below.
            "passes": {k: v.get(RAN, 0) for k, v in self.counters.items()},
            "outcomes": {k: dict(v) for k, v in self.counters.items()},
            # Task 23 Part B. A realization that was delivered and whose
            # `speech_outcome` never landed is dropped rather than credited,
            # and this is where that shows: a number that climbs means the
            # recorder is broken, not that the robot went quiet. It is read
            # from the drain's own state so it survives a restart, which a
            # pass counter does not.
            "unheard": as_int(
                (read_state(self.store, mind_residents.WRITEBACK_STATE)
                 or {}).get("unheard_total"), 0,
            ),
        }


class _Held(Exception):
    """The valve was shut on the line before the Tier call. Not a failure."""


#: The eight specs (nine until brief 739 retired `mind_predict`). Five armed
#: (the phase offsets, module docstring), three on a
#: plain interval; every one `quiet` (task 12 Part D) because between them they
#: fire about 26,000 times a day and `ledger` is never pruned (store contract
#: rule 2).
#:
#: **What the mind records per pass, stated as the code actually does it.**
#: TASK 100 E.2.2: this comment used to read "written regardless: one
#: `reflective_pass` row per faculty pass", and that was false for every path
#: that does not reach `apply`. The row is written by the ENGINES' `apply`
#: (`loom._record`, `replay`, `preoccupation`) and by `belief.tick`, so a fire
#: leaves one only when the model answered and `apply` ran -- five of the six
#: outcomes in `OUTCOMES` (knob off, refractory, nothing to work on, held,
#: model unreachable) write no row at all, and `belief.tick` writes none when
#: its own tally declines. That is not a defect to fix here (these jobs are
#: `quiet` precisely so 26,000 fires a day do not fill an unpruned table);
#: it is the reason the outcome COUNTERS exist, and the reason the 19:50:17Z
#: tier failure left nothing but a log line.
JOB_SPECS: tuple[JobSpec, ...] = (
    JobSpec(name=LOOM_JOB, handler=LOOM_JOB, misfire="skip", wall_cap_s=90, quiet=True),
    JobSpec(name=REVERIE_JOB, handler=REVERIE_JOB, misfire="skip", wall_cap_s=90, quiet=True),
    JobSpec(name=REPLAY_JOB, handler=REPLAY_JOB, misfire="skip", wall_cap_s=90, quiet=True),
    JobSpec(
        name=PREOCCUPATION_JOB, handler=PREOCCUPATION_JOB, misfire="skip",
        wall_cap_s=90, quiet=True,
    ),
    JobSpec(name=BELIEF_JOB, handler=BELIEF_JOB, misfire="skip", wall_cap_s=30, quiet=True),
    JobSpec(
        name=DECAY_JOB, every_s=DECAY_S, handler=DECAY_JOB, misfire="skip",
        wall_cap_s=30, quiet=True,
    ),
    JobSpec(
        name=REST_JOB, every_s=SPIN_S, handler=REST_JOB, misfire="skip",
        wall_cap_s=5, quiet=True,
    ),
    JobSpec(
        name=WRITEBACK_JOB, every_s=SPIN_S, handler=WRITEBACK_JOB, misfire="skip",
        wall_cap_s=10, quiet=True,
    ),
)

#: The armed ones, and the offset each is first armed at.
ARMED = {
    LOOM_JOB: loom_engine.OFFSET_S,
    REVERIE_JOB: reverie_engine.OFFSET_S,
    REPLAY_JOB: replay_engine.OFFSET_S,
    PREOCCUPATION_JOB: preoccupation_engine.OFFSET_S,
    BELIEF_JOB: belief_engine.OFFSET_S,
}


def register_jobs(scheduler: Any, brain: Any) -> list[str]:
    """Register the eight jobs on `scheduler`. `brain` is the `MindLoop`.

    Called from `MindLoop.attach` -- the one additive call site this part has
    in `loop.py` -- for the reason task 14's `attach` gives: which jobs exist
    depends on what this process was built with, and a job in `jobs.yaml`
    whose handler is missing records an error row on every fire.

    The `ReflectiveJobs` object is left on the loop as `.reflective` so
    `/health` can read it and a test can drive the handlers directly.
    """
    jobs = getattr(brain, "reflective", None)
    if not isinstance(jobs, ReflectiveJobs):
        config = getattr(getattr(brain, "config", None), "reflective", None)
        jobs = ReflectiveJobs(brain, config if isinstance(config, ReflectiveConfig) else None)
        with contextlib.suppress(Exception):
            brain.reflective = jobs
    jobs._scheduler = scheduler
    # TASK 100 D: the enabled set, printed from the config these handlers hold
    # and at the moment it is known to be theirs. `ReflectiveConfig.describe`
    # says why it is here and not at boot.
    try:
        log.info("%s", jobs.config.describe())
    except Exception as exc:  # noqa: BLE001 - one line is not worth eight jobs
        # And it is a WARNING, not a suppressed nothing: a line that vanishes
        # quietly is the ambiguity this line exists to remove.
        log.warning(
            "reflective: the enabled set could not be described (%s: %s)",
            type(exc).__name__,
            exc,
        )
    # The stamps are seeded before the first fire so a cold start's phases are
    # the rules' phases and not "everything at once" (`IV:695-697`).
    with contextlib.suppress(Exception):
        mind_residents.seed(jobs.store, PHASES, jobs.now())
    handlers = jobs.handlers()
    registered: list[str] = []
    for spec in JOB_SPECS:
        try:
            scheduler.add_job(spec, handlers[spec.name], delay_s=ARMED.get(spec.name))
        except Exception:  # noqa: BLE001 - one bad job is not a dead brain
            log.warning("reflective: job %s could not be registered", spec.name, exc_info=True)
            continue
        registered.append(spec.name)
    # Nothing here is `mark_ambient` since brief 739 retired `mind_predict`,
    # the one `every_s` Tier B job: the five armed faculties cannot be
    # (module docstring), and the residents make no model call.
    log.info("reflective: %d job(s) registered: %s", len(registered), ", ".join(registered))
    return registered


__all__ = [
    "ARMED",
    "BELIEF_JOB",
    "DECAY_JOB",
    "DECAY_S",
    "GATE_CLOSED",
    "HELD",
    "HELD_BY",
    "JOB_OF",
    "KNOB_OF",
    "KNOB_OFF",
    "JOB_SPECS",
    "LOOM_JOB",
    "NOTHING_TO_DO",
    "OUTCOMES",
    "SOURCE_LOST",
    "PHASES",
    "PREOCCUPATION_JOB",
    "RAISED",
    "RAN",
    "ON_DEMAND",
    "REFRACTORY",
    "RELIEF_JOB",
    "RELIEF_PHASE",
    "REPLAY_JOB",
    "REST_JOB",
    "RETRY_S",
    "REVERIE_JOB",
    "SPIN_S",
    "UNREACHABLE",
    "WRITEBACK_JOB",
    "ReflectiveConfig",
    "ReflectiveJobs",
    "register_jobs",
]
