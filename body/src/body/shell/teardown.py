"""The stop, bounded: one thread per step, one line per step, one budget.

WHY THIS MODULE EXISTS

  Results 38 F.29, 2026-09-15: the shell outlasted the daemon's 20 s stop
  budget and was SIGKILLed (`"Process exited with code -9"`). A killed app
  leaves the daemon holding it in ERROR, and `start-app/<other>` then fails
  SILENTLY until a second `stop-current-app` clears it -- so the restore did
  not take and the robot had no working app for 3 minutes 44 seconds. The
  hang is not the expensive part. The ERROR it leaves behind is.

  The journal for the three stops that had a motion system (windows 3, 4 and
  5, Europe/London):

      01:14:22  body.motion.manager: Movement loop stopped   <- last line
      03:42:45  body.motion.manager: Movement loop stopped   <- last line
      04:20:29  body.motion.manager: Movement loop stopped   <- last line

  Read carefully, that says LESS than it looks. `BodyShell.stop()` logs
  nothing at all after `motion.stop()`, so a stop that took 0.2 s and a stop
  that took 19.8 s leave an IDENTICAL journal. The three lines do not show a
  reproducible hang; they show an instrument that cannot tell the two apart.
  Windows 3 and 4 restored cleanly, which means those two apps exited inside
  the 20 s and were DONE rather than ERROR -- so the overrun was window 5's
  alone, and the evidence to name its step does not exist.

  That is the whole design brief for this module. It does not guess which
  step hangs. It makes the next stop SAY which step hangs, and it makes the
  saying cost nothing, because a step that overruns its bound is abandoned
  rather than waited for.

THE THREE PROPERTIES, AND WHERE EACH ONE IS ENFORCED

  1. EVERY STEP HAS A BOUND. `Step.__post_init__` refuses a bound that is
     not finite and positive, so a step without one cannot be constructed.
     There is no "default bound" to inherit and no code path that runs an
     unbounded callable: `run_step` is the only runner and it always joins
     with a timeout.

  2. THE BOUNDS SUM TO THE BUDGET. `validate_plan` requires
     `sum(bounds) == budget_s`, so a new teardown step cannot be added
     without taking its seconds from a step that already has them. A
     developer who adds `audio` to the shell in Part D must decide what the
     audio teardown is worth in a budget that is already spent. That is the
     trap made impossible rather than documented: the arithmetic fails in
     `tests/body/test_shell_teardown.py`, on this box, long before a robot
     sees it.

     `run_plan` does NOT raise on an invalid plan -- a stop that throws is a
     stop that does not finish, which is the fault being fixed. It logs the
     error at ERROR and runs the plan anyway under the budget the plan
     actually adds up to. The raise lives in `validate_plan`, where the test
     calls it.

  3. AN OVERRUNNING STEP IS ABANDONED, NOT AWAITED. Each step runs on its
     own DAEMON thread. If the join times out, the thread is left running,
     the outcome is recorded as `overran`, and the next step starts. The
     thread cannot hold the process open at exit, because a daemon thread is
     not joined by `threading._shutdown`.

     WHY ABANDON RATHER THAN FORCE. There is no way in CPython to interrupt a
     thread parked in a C call -- `Gst.Element.set_state(NULL)`, a
     `pthread_join` inside the SDK, a v4l2 ioctl -- and the two things that
     could be done instead are both worse. Killing the process immediately
     skips the steps that have not run yet (the eyes are left showing the
     last app's colour; the journal socket is left open). Waiting is what
     produced the SIGKILL. Abandoning gets every other step done, gets the
     name of the guilty step into the journal, and gets the process to its
     own exit inside the budget.

     WHAT ABANDONING CANNOT FIX, said plainly: a thread in uninterruptible
     kernel sleep. Results 34 `:292-294` recorded the wedged JPEG encoder
     parking its reader in `v4l2_m2m_fop_poll` where "the process cannot even
     exit". No userspace bound survives that -- and neither did the daemon's
     SIGKILL, which is the point: that case is not made worse here.

WHAT THIS MODULE DOES NOT DO

  It does not know what a shell is. It takes a list of named callables with
  numbers beside them, and the numbers are the caller's argument to make.
  `body.shell.app.BodyShell.TEARDOWN_BOUNDS_S` is where the argument is
  written down, next to the budget it has to fit inside.

UNTESTED UNTIL THE ROBOT

  Nothing in this file. Every branch -- ok, overran, raised, an invalid plan,
  the summary placement -- is driven by `tests/body/test_shell_teardown.py`
  on gx10-1. What is untested here is what the BOUNDS are worth against the
  real `Gst.Element.set_state(NULL)` and the real SDK, because neither runs
  on this box; that is a question for the journal of the next window, not
  for this module.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

log = logging.getLogger("body.teardown")

#: How close two float second-counts have to be to count as equal. A budget
#: table is written by hand in hundredths, so this is three orders of
#: magnitude finer than anything anybody types into it.
EPSILON_S = 1e-6

#: The outcomes, so the words in the journal are a closed set and a reader
#: can grep for one.
OK = "ok"
OVERRAN = "overran"
RAISED = "raised"


@dataclass(frozen=True)
class Step:
    """One teardown step: a name, a bound it may not exceed, and the call.

    `owner` is the object being torn down, when there is one. It is not used
    to run anything -- it exists so a test can ask "is every stoppable thing
    the shell holds covered by the plan?" by identity rather than by name,
    which is what stops the next component from being added to the shell and
    forgotten in the plan.

    `after_summary` marks the one step that must run AFTER the summary line
    is logged: closing the journal socket. A line emitted after that socket
    is closed falls back to stdout, where the daemon re-emits it under ITS
    identity (results 37 B.1.2) -- which is the exact thing this app exists
    to stop doing, and it would be the LAST line of every clean run.
    """

    name: str
    #: Seconds. Finite and positive, always, by construction -- see the
    #: module docstring's property 1.
    bound_s: float
    run: Callable[[], None]
    owner: object | None = None
    after_summary: bool = False

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("a teardown step must have a name")
        bound = self.bound_s
        if not isinstance(bound, (int, float)) or isinstance(bound, bool):
            raise ValueError(f"{self.name}: bound_s must be a number, not {bound!r}")
        if not math.isfinite(bound) or bound <= 0:
            raise ValueError(
                f"{self.name}: bound_s must be finite and positive, not {bound!r}. "
                "A step with no bound is the fault this module exists to stop "
                "(results 38 F.29)."
            )
        if not callable(self.run):
            raise ValueError(f"{self.name}: run must be callable")


@dataclass(frozen=True)
class StepResult:
    """What one step actually did. `elapsed_s` is measured, never assumed."""

    name: str
    bound_s: float
    elapsed_s: float
    outcome: str
    #: The exception's `type: message`, for `raised`. `None` otherwise.
    detail: str | None = None
    #: The thread the step actually ran on. `None` means the teardown's own
    #: naming, which is what every teardown line has always said.
    thread_name: str | None = None
    #: What the CALLER does next when this step is abandoned. The teardown's
    #: wording is the default because the teardown is where this runner was
    #: born; the start assert passes its own, because a line that tells a
    #: reader "the stop carries on" about a step that ran during START is a
    #: reading of the process that is simply false (found on the robot,
    #: 2026-09-15 22:47:31).
    carry_on: str = "the stop carries on without it"

    @property
    def abandoned(self) -> bool:
        return self.outcome == OVERRAN

    def line(self) -> str:
        if self.outcome == OK:
            return f"{self.name}: ok in {self.elapsed_s:.3f}s (bound {self.bound_s:.2f}s)"
        if self.outcome == RAISED:
            return (
                f"{self.name}: RAISED after {self.elapsed_s:.3f}s "
                f"(bound {self.bound_s:.2f}s): {self.detail}"
            )
        thread = self.thread_name or f"body-teardown-{self.name}"
        return (
            f"{self.name}: OVERRAN its {self.bound_s:.2f}s bound and was "
            f"ABANDONED on thread {thread}; {self.carry_on}"
        )


@dataclass
class Report:
    """The whole stop: every step's result, and the one line that sums it up."""

    budget_s: float
    results: list[StepResult] = field(default_factory=list)

    @property
    def elapsed_s(self) -> float:
        return sum(r.elapsed_s for r in self.results)

    @property
    def abandoned(self) -> tuple[str, ...]:
        return tuple(r.name for r in self.results if r.abandoned)

    @property
    def raised(self) -> tuple[str, ...]:
        return tuple(r.name for r in self.results if r.outcome == RAISED)

    def summary(self, *, pending: int = 0) -> str:
        """The one line a window greps for.

        `pending` is how many steps run AFTER this line is emitted, which on
        the shell is exactly one -- closing the journal socket, which has to
        happen after the last line that wants to go into the journal. It is
        named in the line rather than left as a discrepancy between "8 steps"
        here and nine in the plan.
        """
        tail = (
            f"abandoned: {', '.join(self.abandoned)}"
            if self.abandoned
            else "every step completed"
        )
        more = (
            f"; {pending} step(s) follow this line, where the journal closes"
            if pending
            else ""
        )
        return (
            f"teardown: {len(self.results)} steps in {self.elapsed_s:.3f}s "
            f"(budget {self.budget_s:.2f}s); {tail}{more}"
        )

    def as_dict(self) -> dict[str, object]:
        """For `/status` and for a test that wants the table, not the words."""
        return {
            "budget_s": round(self.budget_s, 3),
            "elapsed_s": round(self.elapsed_s, 3),
            "abandoned": list(self.abandoned),
            "raised": list(self.raised),
            "steps": [
                {
                    "name": r.name,
                    "bound_s": round(r.bound_s, 3),
                    "elapsed_s": round(r.elapsed_s, 3),
                    "outcome": r.outcome,
                    "detail": r.detail,
                }
                for r in self.results
            ],
        }


def validate_plan(steps: list[Step], budget_s: float) -> None:
    """Raise `ValueError` unless the plan is runnable and adds up.

    Three conditions, and every one of them is a way a future step gets added
    without a bound:

      * the plan is not empty;
      * no two steps share a name (the journal line is keyed on the name, and
        two `camera` lines is an instrument that cannot be read);
      * the bounds sum to the budget EXACTLY.

    The third is the one that matters. A budget that is merely an upper bound
    invites a new step with a generous bound and nobody noticing the total; a
    budget that must be spent exactly makes the next author take the seconds
    from somewhere and say where in the diff.
    """
    if not steps:
        raise ValueError("a teardown plan with no steps is not a teardown plan")
    names = [s.name for s in steps]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"duplicate teardown step names: {', '.join(duplicates)}")
    total = math.fsum(s.bound_s for s in steps)
    if abs(total - budget_s) > EPSILON_S:
        raise ValueError(
            f"the teardown bounds sum to {total:.3f}s but the budget is "
            f"{budget_s:.3f}s. Every step's bound is a share of ONE budget: to "
            f"add a step, take its seconds from a step that has them "
            f"(body/src/body/shell/app.py TEARDOWN_BOUNDS_S)."
        )
    after = [s.name for s in steps if s.after_summary]
    if len(after) > 1:
        raise ValueError(
            f"at most one step may run after the summary line; got {after}"
        )
    if after and steps[-1].name != after[0]:
        raise ValueError(
            f"the after-summary step must be last in the plan; {after[0]} is not"
        )


#: The thread-name prefix and the abandoned-line ending that the teardown
#: itself uses. They are named here so that a caller which is NOT the
#: teardown has to pass its own -- see `run_step`'s `label` for the same
#: argument made about the other half of the line.
TEARDOWN_THREAD_PREFIX = "body-teardown-"
TEARDOWN_CARRY_ON = "the stop carries on without it"


def run_step(
    step: Step,
    *,
    logger: logging.Logger = log,
    prefix: str = "",
    label: str = "teardown step",
    thread_prefix: str = TEARDOWN_THREAD_PREFIX,
    carry_on: str = TEARDOWN_CARRY_ON,
) -> StepResult:
    """Run one step on its own daemon thread and join it for at most its bound.

    Returns rather than raises, always: a teardown that stops at its first
    exception leaves every step after it undone, and the steps after the
    failure are the ones that close the sockets.

    `label` exists because this runner is no longer only the teardown's. The
    start-pose assert (`shell/app.py`, task 40 Part B.2) wants exactly these
    three properties -- a bound a step cannot be built without, an overrun
    that is abandoned rather than awaited, and one line per step naming the
    outcome and its measured duration -- at the OTHER end of the process. It
    passes its own label so a journal reader is not told that a line emitted
    during startup is part of a teardown. The default keeps every existing
    line byte-identical.

    `thread_prefix` and `carry_on` are the REST of that same sentence, and
    they were missed the first time. Read on the robot at 22:47:31 on
    2026-09-15, an overrunning start assert announced itself as

        start assert start_pose: OVERRAN its 4.00s bound and was ABANDONED
        on thread body-teardown-start_pose; the stop carries on without it

    -- naming a thread that does not exist under that name and telling the
    reader the process is stopping when it is starting. Both halves are the
    caller's to say, and both default to the teardown's own words, so every
    existing teardown line stays byte-identical.
    """
    box: dict[str, BaseException] = {}

    def worker() -> None:
        try:
            step.run()
        except BaseException as exc:  # noqa: BLE001 -- recorded, never re-raised
            box["error"] = exc

    thread_name = f"{thread_prefix}{step.name}"
    thread = threading.Thread(target=worker, name=thread_name, daemon=True)
    started = time.monotonic()
    thread.start()
    thread.join(timeout=step.bound_s)
    elapsed = time.monotonic() - started
    if thread.is_alive():
        result = StepResult(
            step.name,
            step.bound_s,
            elapsed,
            OVERRAN,
            thread_name=thread_name,
            carry_on=carry_on,
        )
        logger.error("%s %s%s", label, prefix, result.line())
        return result
    error = box.get("error")
    if error is not None:
        result = StepResult(
            step.name,
            step.bound_s,
            elapsed,
            RAISED,
            f"{type(error).__name__}: {error}",
            thread_name=thread_name,
            carry_on=carry_on,
        )
        logger.error("%s %s%s", label, prefix, result.line())
        return result
    result = StepResult(
        step.name,
        step.bound_s,
        elapsed,
        OK,
        thread_name=thread_name,
        carry_on=carry_on,
    )
    logger.info("%s %s%s", label, prefix, result.line())
    return result


def run_plan(
    steps: list[Step], *, budget_s: float, logger: logging.Logger = log
) -> Report:
    """Run every step, in order, each inside its own bound. Never raises.

    The total is bounded by `sum(bounds)` plus the cost of starting one
    thread per step, which is tens of microseconds -- there is no path here
    that waits on anything without a timeout, so the bound is a property of
    the construction and not of the steps' behaviour.
    """
    try:
        validate_plan(steps, budget_s)
    except ValueError as exc:
        # Logged, not raised: see the module docstring, property 2. The test
        # is where this is meant to be caught; here the job is to stop.
        budget_s = math.fsum(s.bound_s for s in steps) if steps else 0.0
        logger.error("the teardown plan is invalid (%s); running it anyway", exc)
    report = Report(budget_s=budget_s)
    total = len(steps)
    summary_logged = False
    for index, step in enumerate(steps, start=1):
        if step.after_summary and not summary_logged:
            logger.info("%s", report.summary(pending=total - index + 1))
            summary_logged = True
        report.results.append(
            run_step(step, logger=logger, prefix=f"{index}/{total} ")
        )
    if not summary_logged:
        logger.info("%s", report.summary())
    return report


__all__ = [
    "EPSILON_S",
    "TEARDOWN_CARRY_ON",
    "TEARDOWN_THREAD_PREFIX",
    "OK",
    "OVERRAN",
    "RAISED",
    "Report",
    "Step",
    "StepResult",
    "run_plan",
    "run_step",
    "validate_plan",
]
