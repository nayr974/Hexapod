"""TASK 138 E3.1: the hand-off — a gate decision performed, at whichever rung it chose.

**WHAT THIS IS, AND WHAT IT IS NOT.** It is the one place a `Gate.decide` dict becomes
an act: rungs 0 to 3 through `bid.initiate`, rungs 4 and 5 through `l4.words`. It is
NOT the initiate path. **Nothing calls the gate yet** — `Gate.decide` has no production
caller, so no decision reaches this function outside a test, and that remains true
after this module exists. The missing piece is what drains the candidates, holds them
in D1's queue and asks the gate at an opening; it is task 139 and it is not guessed at
here.

That distinction is the whole reason this module is small. The gap found on 2026-10-03
was not a missing line at a junction, it was the junction: D2 shipped the gate, D3
shipped `initiate`, E3 shipped the words job, and nothing joined them. This joins the
last two so that when 139 produces a decision there is exactly one place to send it —
and results 138 § 4a's rule is NARROWED rather than struck, because what produces a
decision is still unwired.

**WHY THE WORDS ROW IS WRITTEN HERE AND THE OTHERS ARE NOT.** `bid.initiate` writes
its own `social.act` row, because it composed the act and knows its parts. `l4.words`
writes a `social.l4` row about the DELIBERATION — the cap, the reason, the run — and
nothing about the act, because the words are a turn on Ryan's session rather than a
frame it sent. So the act row for a remark is written here, from what the words job
reports back: the kind from `rows.KIND_FOR_RUNG` (never invented), `delivered` from
the run's own outcome, and the words job's run id as the join between the two rows.
"""

from __future__ import annotations

import datetime as _dt
import logging
import time
from collections.abc import Mapping
from typing import Any

from . import rows

log = logging.getLogger("brain.social.perform")

WRITER = "brain.social.perform"

#: Every reason `perform` can return without acting. The gate's own refusals are
#: passed through under their own names (`resting`, `cost`, `acted_this_episode`, …),
#: so a census joins one vocabulary rather than two.
#: TASK 158 D3: the two the DECISION ENGINE can add. They are this module's own
#: names and not the gate's, deliberately: the gate never refused these acts --
#: it chose them, and a second decider then said "not now" or "not today". A
#: census that folded them into `cost` or `resting` would lose exactly the
#: difference H4 exists to read.
REFUSAL_WORTH_HOLD = "worth_hold"
REFUSAL_WORTH_DROP = "worth_drop"

REFUSALS: tuple[str, ...] = ("not_chosen", "speech_off", "no_answerer", "no_rung",
                             REFUSAL_WORTH_HOLD, REFUSAL_WORTH_DROP)


async def perform(decision: Mapping[str, Any], *, store: Any, engine: Any = None,
                  answerer: Any = None, speech_enabled: bool = False,
                  rest_factor: float = 1.0,
                  #: TASK 171 / DECISION 69. **THE DEFAULT IS `False` (awake)
                  #: for `in_conversation`'s own stated reason: "a missing
                  #: reading must not quietly suppress an animation Ryan asked
                  #: to keep."** What makes that safe here is that a default
                  #: cannot cover a forgotten caller, so the arm that matters
                  #: drives `MomentTask.tick` at full sleep and asserts
                  #: nothing is performed -- the caller, not the keyword.
                  asleep: bool = False, hold: Any = None,
                  tts_ok: Any = None, session_id: str = "reachy",
                  opening: str | None = None, valence: float = 0.0,
                  beeps: bool = True, speaking: bool = False,
                  decider: Any = None, openness: str = "",
                  in_conversation: bool = False,
                  now: float | None = None,
                  wall: float | None = None) -> dict[str, Any]:
    """Perform one gate decision. Returns what happened; never raises.

    **A decision the gate REFUSED is not performed and not re-judged here.** Its
    reason is returned as the gate wrote it: this function has no opinion about the
    economics and a second opinion would be a second decider, which is what the knob
    exists to prevent one of.

    **TASK 164: `in_conversation` IS WHY THIS FUNCTION IS THE PLACE TO THREAD IT.**
    This is the ONE funnel for every initiated act: rungs 0 to 3 reach
    `bid.initiate` from here directly, and rungs 4 and 5 reach it through
    `_words` -> `l4.words`. Both of those were the two production `.initiate(`
    callers that passed nothing, so one keyword here reaches both and there is no
    third site to keep in step. It travels onward and is never re-derived: a
    second reader of `conversation.state` would be the two-spellings fault, and
    `MomentTask.tick` is the only site that computes it (`moment.py:1790`).

    THE DEFAULT STAYS `False`, i.e. the full animation, for 156(b)'s own reason
    (`bid.py:299-302`): a missing reading must not quietly suppress an animation
    Ryan asked to keep. What 164 adds is a CALLER, not a different default -- the
    fault was never the polarity.
    """
    at = time.time() if now is None else float(now)
    if not decision.get("act"):
        #: `not_chosen` is this module's own name for "the gate said no", and the
        #: gate's own reason rides beside it rather than being replaced.
        return {"performed": False, "reason": "not_chosen",
                "gate_reason": str(decision.get("why") or ""), "rung": decision.get("rung")}

    rung = decision.get("rung")
    if not isinstance(rung, int) or rung not in rows.BUILT_RUNGS:
        return {"performed": False, "reason": "no_rung", "rung": rung}
    who = decision.get("who") if isinstance(decision.get("who"), str) else None

    if rung in (rows.RUNG_WORDS, rows.RUNG_OPEN):
        return await _words(decision, rung=rung, who=who, store=store, engine=engine,
                            answerer=answerer, speech_enabled=speech_enabled,
                            rest_factor=rest_factor, asleep=asleep,
                            hold=hold, tts_ok=tts_ok,
                            session_id=session_id, opening=opening, valence=valence,
                            decider=decider, openness=openness,
                            in_conversation=in_conversation,
                            at=at, wall=wall)

    #: RUNGS 0 TO 3 ARE `bid`'s, unchanged. It composed them, it writes their row, and
    #: it re-applies the rest clamp and the speaking refusal at the act's own door --
    #: which is deliberate, because a decision and its act can be separated by time.
    if answerer is None:
        return {"performed": False, "reason": "no_answerer", "rung": rung}
    try:
        row = answerer.initiate(rung=rung, who=who,
                               why=str(decision.get("why") or "gate"),
                               valence=valence, beeps=beeps, speaking=speaking,
                               in_conversation=in_conversation)
    except Exception:  # noqa: BLE001 - a failed act is a reason, not a crash
        log.warning("perform: the act at rung %s raised", rung, exc_info=True)
        return {"performed": False, "reason": "act_failed", "rung": rung}
    return {"performed": row is not None, "reason": "" if row else "declined",
            "rung": rung, "act": row}


async def _words(decision: Mapping[str, Any], *, rung: int, who: str | None,
                 store: Any, engine: Any, answerer: Any, speech_enabled: bool,
                 rest_factor: float, asleep: bool, hold: Any, tts_ok: Any,
                 session_id: str,
                 opening: str | None, valence: float, decider: Any,
                 openness: str, at: float, wall: float | None,
                 in_conversation: bool = False) -> dict[str, Any]:
    """Rungs 4 and 5: the words job, then the act row from what it reports.

    **THE KNOB IS CHECKED HERE AND THE REFUSAL IS RECORDED**, because a decision the
    robot made and did not perform is a fact worth counting: `speech_off` says the
    gate chose to speak on a box that cannot, which is exactly what the first week of
    an arming wants to know. Nothing else changes with the knob off -- no turn, no
    call, no act row.
    """
    if not speech_enabled:
        return {"performed": False, "reason": "speech_off", "rung": rung,
                "gate_reason": str(decision.get("why") or "")}

    from . import decide as decide_mod
    from . import l4

    #: **TASK 158 D3, AT THE ONE SITE JOB 1 RUNS**, and after the speech knob, because
    #: with speech off there is no call for the question to be about. `ask` returns
    #: None when `BRAIN_DECIDE_WORTH` is off -- no call, no socket, no row -- and a
    #: `Consulted` otherwise whose `action` is already `raise` for every way the
    #: engine did not decide (no client, a failure, an answer under the floor), so
    #: there is exactly one branch here and not four.
    consulted = None
    if decider is not None:
        try:
            #: TASK 166: awaited, because `ask` is a coroutine now -- the
            #: socket work is in the client's worker and this loop is not
            #: inside it. `_words` was already async; the call was not.
            consulted = await decider.ask(decision)
        except Exception:  # noqa: BLE001 - an opinion never costs an act
            log.warning("perform: the worth decider raised", exc_info=True)
            consulted = None
    row_at = at if wall is None else wall
    if consulted is not None:
        #: `apply` carries out a consumed hold or drop and hands back what ACTUALLY
        #: happened: one it could not carry out comes back as `raise` with
        #: `consumed` false, so an unhonoured hold runs the call rather than
        #: becoming the drop it was not.
        consulted = decider.apply(consulted, decision, at=row_at)
        if consulted.action in (decide_mod.WORTH_HOLD, decide_mod.WORTH_DROP):
            decider.record(consulted, live_answer=decide_mod.LIVE_NOT_RUN, at=row_at)
            return {"performed": False,
                    "reason": (REFUSAL_WORTH_HOLD
                               if consulted.action == decide_mod.WORTH_HOLD
                               else REFUSAL_WORTH_DROP),
                    "rung": rung, "gate_reason": str(decision.get("why") or ""),
                    "worth": consulted.action}

    #: **THE ANSWERER IS FORWARDED**, and the first version passed None, which the
    #: brief's own third sequence caught: with no answerer a lower-rung reply reads as
    #: `instead_declined` and the smaller act never happens. "Answer with a lower
    #: rung, honoured" means PERFORMED, and `bid` is what performs it.
    said = await l4.words(engine, store, enabled=True, rest_factor=rest_factor,
                          asleep=asleep,
                          hold=hold, tts_ok=tts_ok, answerer=answerer,
                          valence=valence,
                          session_id=session_id, who=who,
                          agenda_id=str(decision.get("agenda_id") or ""),
                          why=str(decision.get("why") or "gate"),
                          in_conversation=in_conversation, now=at)
    #: `delivered` IS THE RUN'S OWN OUTCOME, not the submission's: `l4.words` reports
    #: `reason=""` only when the reply was words, and `stay_silent`, `instead`,
    #: `capped` or one of E2's five refusals otherwise. An act row that read
    #: `delivered: true` because a turn was submitted would be the
    #: queued-count-versus-spoken fault in a new place.
    spoke = said.get("admitted") is True and said.get("reason") == ""
    #: D3's row is written HERE and not before the call, because `live_answer` is
    #: the one column H4 scores the engine against and it does not exist until the
    #: words job has reported. A row written at `ask` time would have carried the
    #: engine's answer with nothing to compare it to.
    if consulted is not None:
        decider.record(consulted, live_answer=decide_mod.live_answer_for(said),
                       at=row_at, run_id=said.get("run_id"))
    row = rows_act(rung=rung, who=who, why=str(decision.get("why") or "gate"),
                   opening=opening, delivered=spoke, decision=decision,
                   openness=openness, run_id=said.get("run_id"), at=row_at)
    try:
        store.append("ledger", {"source": rows.SOURCE, "json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a row never costs the act
        log.warning("perform: the act row failed", exc_info=True)
    return {"performed": spoke, "reason": said.get("reason") or "", "rung": rung,
            "act": row, "words": said}


def rows_act(*, rung: int, who: str | None, why: str, opening: str | None,
             delivered: bool, decision: Mapping[str, Any], run_id: Any,
             at: float, openness: str = "") -> dict[str, Any]:
    """The `social.act` row for a spoken act, through `bid.act_row`.

    Built by the WRITER of every other act row rather than assembled here, so a
    remark's row has the same shape and the same key set as a glance's -- two
    spellings of one row is how a census ends up joining on a field one side does not
    write. `parts` is the words job's id, which is the join to its `social.l4` row;
    the row carries no sentence, because the words are the robot's own conversation
    and the `social` source's rule is kinds, times and counts.
    """
    from .bid import act_row

    return act_row(
        ts=_iso(at),
        kind=rows.KIND_FOR_RUNG[rung],
        rung=rung, who=who, why=why, opening=opening,
        delivered=delivered,
        #: CLIENTS IS 0 AND MEANS NOTHING HERE. For rungs 0 to 3 it is
        #: `broadcast_robot`'s queued count -- how many body clients took the frame.
        #: A remark is not a frame: it is a turn on Ryan's session, and its delivery
        #: is the run's terminal. 0 rather than a borrowed number, with the reason
        #: said here so nobody reads it as "nobody heard".
        clients=0,
        #: **THE OPENNESS IS THE CALLER'S, BECAUSE A GATE DECISION HAS NO SUCH
        #: KEY.** Measured on a real `Gate.decide` dict: 26 keys -- `welcome`,
        #: `benefit`, `intrude`, `drive`, `gain`, `pressure`, `act_p`, `depth`,
        #: `floor`, `penalty`, `dampers` and the rest -- and no `openness`. So
        #: `decision.get("openness")` was `""` on every call, and gx10-1's census
        #: of its own store measured the consequence exactly: 2,274 of 2,274
        #: `kind=remark` rows empty against every one of 1,448 `composed` and 452
        #: `glance` rows set, 2026-10-04T21:51:19Z to 2026-10-13T07:54:32Z. The
        #: two working kinds go through `bid.initiate`, which reads
        #: `self._moment.openness` (bid.py:309 and :386); this path had no moment
        #: to read, so the value is threaded from `MomentTask._perform`, which
        #: does. A DEFAULT OF `""` keeps a caller that passes none honest rather
        #: than inventing a band.
        openness=openness,
        f=decision.get("value") if isinstance(decision.get("value"), (int, float)) else None,
        parts=[str(run_id)] if run_id else [],
        render=None)


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


__all__ = ["REFUSALS", "WRITER", "perform", "rows_act"]
