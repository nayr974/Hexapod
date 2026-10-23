"""An inert floor announces itself: the watch behind `/health.social.decision`.

255 step 4, and it exists because of what step 3 measured. `worth` carried a
floor of 0.8 from 2026-10-13 to 2026-10-22 and cleared it 0 times in 598
decisions: the decision engine changed nothing the robot did for nine days and
nothing anywhere said so. A floor is a number that can be silently wrong, and
the only evidence that it is wrong is the absence of an effect -- which is
exactly the shape no counter catches, because nothing increments.

So the quantity here is not "how many decisions" but **"how many decisions
since this floor was last cleared"**, published beside the floor and the
highest `top_p` the question has actually produced. A reader comparing those
two numbers can tell a floor set above the distribution from a quiet hour.

**WHY THE THRESHOLD IS ONE NUMBER AND NOT ONE PER QUESTION, which is a
recorded deviation from the brief's wording.** Brief 255 step 4 says "N from
its rate, about a day's worth". Measured from the live rows the brief itself
cites (results 255, 2026-10-13 to 2026-10-22, nine days): `worth` 598
decisions, about 66 a day; `response` 23, about 2.6 a day. A per-question N
would therefore declare `response` inert after THREE decisions, and `response`
is the one question known to clear -- 2 of 10 on its held-out set -- so three
unlucky decisions would raise an alarm about the question that works. One
threshold taken from the busiest question's day is the conservative choice:
`worth`-rate questions are judged after a day, slower ones after longer, and
the failure mode is a late alarm rather than a false one. The knob moves it
without a deploy.

**THE STATES ARE FIVE AND THE DISTINCTION BETWEEN TWO OF THEM IS THE POINT.**
`inert` means a floor had its chance and never cleared; `not_usable` means a
question is unconsumed BY DESIGN (`questions.NOT_USABLE`, ruling (i) of step
3's ruling). Collapsing those two would report the three deliberately
unconsumed questions as faults every time anyone read the page, and an alarm
that is always on is not read -- so only accidental inertness reaches
`describe()['inert']`. `never_asked` is kept apart from `asking` for the
absent-versus-zero reason this repo keeps relearning: a question nobody has
asked has NO maximum, and publishing 0.0 there would read as a service that
answers with no confidence rather than one that was never consulted.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from . import questions as _q

log = logging.getLogger(__name__)

#: About a day of the busiest question's traffic; see the docstring for why
#: this is not per question. 598 `worth` decisions over nine days is 66.4 a
#: day, rounded down to a power of two so the figure reads as a chosen
#: threshold rather than a measurement.
INERT_AFTER: int = 64

#: **READ, NOT MERELY DECLARED.** A knob with no reader is the fault this
#: repo keeps finding (`tierb_kv_usage` was declared and never written for a
#: month), so the resolver below is the reader and `test_decision_inert.py`
#: drives it. ALLOWLIST FORM: an unset, unparseable or out-of-range value
#: leaves the measured default in place, and the last two WARN -- a floor
#: that silently reverted would be the same class of fault as the one this
#: whole module exists to catch.
KNOB_INERT_AFTER = "BRAIN_DECIDE_INERT_AFTER"


def env_inert_after(environ: Mapping[str, str] | None = None) -> int:
    """The threshold, from the environment, bounded at 1.

    Takes the mapping so a test drives it without touching the process's own
    environment, and defaults to it so production has one spelling.
    """
    env = os.environ if environ is None else environ
    raw = env.get(KNOB_INERT_AFTER)
    if raw is None or str(raw).strip() == "":
        return INERT_AFTER
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        log.warning("%s=%r is not an integer; keeping %d",
                    KNOB_INERT_AFTER, raw, INERT_AFTER)
        return INERT_AFTER
    if value < 1:
        log.warning("%s=%d is below 1; keeping %d",
                    KNOB_INERT_AFTER, value, INERT_AFTER)
        return INERT_AFTER
    return value

#: The five states. `inert` is the only one that is a fault.
STATE_NEVER_ASKED = "never_asked"
STATE_ASKING = "asking"
STATE_INERT = "inert"
STATE_LIVE = "live"
STATE_NOT_USABLE = "not_usable"


@dataclass
class KindWatch:
    """One question's counters. Process-local, like every `/health` number."""

    asked: int = 0
    cleared: int = 0
    since_cleared: int = 0
    #: None until the question has been asked once. NEVER 0.0 as a stand-in.
    max_top_p: float | None = None
    #: The floor in force at the last observation, so the page shows the
    #: number the decisions were actually judged against rather than the
    #: default a reader would otherwise look up.
    floor: float | None = None


@dataclass
class FloorWatch:
    """Every question's counters, and the one place the verdict is computed."""

    inert_after: int = INERT_AFTER
    kinds: dict[str, KindWatch] = field(default_factory=dict)
    #: Kinds that crossed into `inert` and whose row has not been written yet.
    #: Drained by the writer, because this object has no store and must not
    #: grow one: a counter that writes rows is a counter that can fail a turn.
    _pending: list[str] = field(default_factory=list)

    def observe(self, kind: str, *, top_p: float | None,
                cleared: bool, floor: float | None = None) -> None:
        """One question was offered its floor. Never raises."""
        try:
            w = self.kinds.setdefault(str(kind), KindWatch())
            w.asked += 1
            if floor is not None:
                w.floor = float(floor)
            if top_p is not None:
                p = float(top_p)
                w.max_top_p = p if w.max_top_p is None else max(w.max_top_p, p)
            if cleared:
                w.cleared += 1
                w.since_cleared = 0
                return
            before = w.since_cleared
            w.since_cleared = before + 1
            #: ON THE CROSSING ONLY, so the row is written once per spell and
            #: not once per decision for the rest of the process's life.
            #:
            #: **AND NEVER FOR A QUESTION IN `NOT_USABLE`, WHICH IS NOT THE
            #: SAME RULE AS THE PAGE'S.** `describe()` shows those three with
            #: their figures, because ruling (i) of step 3 points this line at
            #: them; a ROW is different. The row exists so a floor nobody
            #: declared dead cannot sit silent for nine days -- and
            #: `worth`'s, `response`'s and `addressed`'s deadness is already
            #: declared, in source, with its reason, in
            #: `questions.NOT_USABLE`. A row for those would make a count on
            #: this event mean "some question is quiet" instead of "a floor
            #: is quiet and nobody knows", which is the only reading worth
            #: having. Found by driving the watch by hand before any test
            #: existed: the page said `not_usable` and the queue said inert.
            if (w.cleared == 0 and before < self.inert_after <= w.since_cleared
                    and kind not in _q.NOT_USABLE):
                if kind not in self._pending:
                    self._pending.append(str(kind))
        except Exception:  # noqa: BLE001 - a counter never costs a decision
            log.debug("the inert-floor watch could not observe", exc_info=True)

    def state(self, kind: str) -> str:
        """The verdict for one question, by design first."""
        if kind in _q.NOT_USABLE:
            return STATE_NOT_USABLE
        w = self.kinds.get(kind)
        if w is None or w.asked == 0:
            return STATE_NEVER_ASKED
        if w.cleared > 0:
            return STATE_LIVE
        return STATE_INERT if w.since_cleared >= self.inert_after else STATE_ASKING

    def drain_newly_inert(self) -> list[str]:
        """The kinds owed a row. Drains, so each crossing is written once."""
        out, self._pending = list(self._pending), []
        return out

    def row(self, kind: str) -> dict[str, Any]:
        """The `social.floor_inert` row's payload for one kind."""
        w = self.kinds.get(kind) or KindWatch()
        return {"kind": str(kind), "floor": w.floor,
                "max_top_p": w.max_top_p, "asked": w.asked,
                "since_cleared": w.since_cleared,
                "inert_after": int(self.inert_after)}

    def describe(self) -> dict[str, Any]:
        """`/health.social.decision`. Numbers and states, never any text."""
        out: dict[str, Any] = {"inert_after": int(self.inert_after)}
        per: dict[str, Any] = {}
        inert: list[str] = []
        for q in _q.ALL_QUESTIONS:
            kind = q.kind
            w = self.kinds.get(kind) or KindWatch()
            st = self.state(kind)
            entry: dict[str, Any] = {
                "state": st,
                "floor": (w.floor if w.floor is not None
                          else float(_q.DEFAULT_MIN_P[kind])),
                #: ABSENT, NOT ZERO, until the question has been asked.
                "max_top_p": w.max_top_p,
                "asked": w.asked, "cleared": w.cleared,
                "since_cleared": w.since_cleared,
            }
            if kind in _q.NOT_USABLE:
                entry["by_design"] = _q.NOT_USABLE[kind]
            per[kind] = entry
            if st == STATE_INERT:
                inert.append(kind)
        out["questions"] = per
        #: Only ACCIDENTAL inertness. See the docstring: an alarm that is
        #: always on is not read.
        out["inert"] = inert
        return out

    def reset(self) -> None:
        """For a fixture. The singleton below is swapped or reset, never left."""
        self.kinds.clear()
        self._pending.clear()
        #: Back to the ENVIRONMENT's value and not the module constant: a
        #: reset that installed the default would make a fixture disagree
        #: with the running process wherever the knob is set.
        self.inert_after = env_inert_after()


#: **THE SINGLETON, AND WHY THIS IS NOT AN INJECTED DEPENDENCY.**
#: `questions.consume` is the one place an answer becomes an action, and it is
#: a pure function with no store and no self. Threading a watch through it
#: would put the counter at three call sites that can each forget one -- and a
#: repair that removes the chance to forget outranks a rule that records we
#: must not (189, 192). So `consume` feeds this, every caller is covered by
#: construction, and a test that touches it resets it in its own fixture.
WATCH = FloorWatch(inert_after=env_inert_after())


def observe_consume(decision: Any, *, min_p: float, cleared: bool) -> None:
    """Feed the watch from `consume`. Never raises, never costs a decision."""
    if decision is None:
        return
    try:
        WATCH.observe(str(getattr(decision, "kind", "")),
                      top_p=float(getattr(decision, "top_p", 0.0)),
                      cleared=bool(cleared), floor=float(min_p))
    except Exception:  # noqa: BLE001 - a counter never costs a decision
        log.debug("the inert-floor watch could not be fed", exc_info=True)


def inert_rows(store: Any, *, writer: str, event: str,
               source: str, at: float) -> int:
    """Write one row per newly inert floor. Returns how many were written.

    Called by the decision sites that HAVE a store, directly after `consume`.
    `FloorWatch` deliberately cannot do this itself.
    """
    written = 0
    for kind in WATCH.drain_newly_inert():
        payload = WATCH.row(kind)
        payload["event"] = event
        payload["ts"] = float(at)
        try:
            store.append("ledger", {"source": source, "json": payload},
                         writer=writer)
            written += 1
        except Exception:  # noqa: BLE001 - a row never costs the act
            log.warning("the inert-floor row failed", exc_info=True)
    return written
