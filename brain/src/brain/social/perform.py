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

import asyncio
import datetime as _dt
import logging
import time
from collections.abc import Mapping, Sequence
from typing import Any

from mind.goals import ORIGIN as GOAL_ORIGIN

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

#: TASK 202. The mull's own two. `no_muller` is the `no_answerer` of rung 6 and is
#: a SEPARATE name on purpose: a box with the inner life's knob off wires no
#: faculty, and a census that folded that into `no_answerer` could not tell "the
#: speech path is unwired" from "the thinking path is". `mull_failed` is the
#: faculty raising, which `no_caller`-shaped silence would otherwise swallow.
REFUSAL_NO_MULLER = "no_muller"
REFUSAL_MULL_FAILED = "mull_failed"

#: TASK 315: the agenda origin whose raise has a refractory to stamp. It is
#: `mind.intentions.agenda_items`' own `origin=` argument, spelled here because
#: `brain` reads it off the DECISION and not off the faculty, and pinned equal
#: to the faculty's by `tests/rules/test_315_intentions_written_where_read.py`.
INTENTION_ORIGIN = "intention"

#: TASK 316: the agenda origin whose raise is a CLAIM-AND-HONOUR transaction.
#: `mind.rituals.agenda_items`' own `origin=`, spelled here for 315's reason --
#: `brain` reads it off the DECISION and never off the faculty -- and pinned
#: equal to the faculty's by driving the faculty in
#: `tests/rules/test_316_a_ritual_is_claimed_and_honoured.py`.
RITUAL_ORIGIN = "ritual"

#: TASK 324: the third such origin is `GOAL_ORIGIN`, and it is IMPORTED at the
#: top of this file (`mind.goals.ORIGIN`) rather than spelled as a literal
#: here. 315 and 316 each wrote their origin out because `brain` reads it off
#: the DECISION, and each then needed a test to pin the two strings equal; one
#: import makes that equality structural instead of asserted.

#: TASK 316: the raise that found its beat unselectable. It is this module's own
#: name and a SEPARATE one from every refusal above, deliberately: the gate chose
#: the act and `rituals.claim` then said "not this beat, not now" -- the window,
#: the 1800 s spacing, a blocked spool, or nobody named present. Folding it into
#: `not_chosen` would lose the one reading that tells "the agenda offered a beat
#: rituals would not fire" from "the gate refused".
REFUSAL_RITUAL_UNCLAIMED = "ritual_unclaimed"

#: BRIEF 392 (1): the raise whose ritual's CONDITION no longer held (a
#: welcome-back item at a 7 h absence). Separate from `ritual_unclaimed`: that
#: is "not now", this is "not true", and the item is marked superseded.
REFUSAL_RITUAL_CONDITION = "ritual_condition"

REFUSALS: tuple[str, ...] = ("not_chosen", "speech_off", "no_answerer", "no_rung",
                             REFUSAL_WORTH_HOLD, REFUSAL_WORTH_DROP,
                             REFUSAL_NO_MULLER, REFUSAL_MULL_FAILED,
                             REFUSAL_RITUAL_UNCLAIMED, REFUSAL_RITUAL_CONDITION)


def words_want(decision: Mapping[str, Any]) -> float:
    """BRIEF 484 (11): how far the gate's act cleared its floor, at least 1.

    `act_p / floor` off the decision; 1.0 when either is missing or the floor
    is not positive (an obligation's rung, a hand-built decision)."""
    act_p, floor = decision.get("act_p"), decision.get("floor")
    if not isinstance(act_p, (int, float)) or not isinstance(floor, (int, float)) \
            or isinstance(act_p, bool) or isinstance(floor, bool) or float(floor) <= 0.0:
        return 1.0
    return max(1.0, float(act_p) / float(floor))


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
                  #: TASK 202: THE MULL'S PERFORMER, injected exactly as
                  #: `answerer` is and for the same reason -- this module
                  #: performs a decision and does not know how to think. In
                  #: production it is the `InnerLife` the mind registered
                  #: (`inner_life.register_jobs` sets `mind.inner_life`),
                  #: reached through a callable so a faculty built after the
                  #: bind is still found. None on every box with
                  #: `BRAIN_MIND_INNER_LIFE` off, and the refusal is recorded
                  #: rather than guessed at.
                  muller: Any = None,
                  in_conversation: bool = False,
                  #: TASK 316: WHO IS IN THE ROOM, threaded from the one site
                  #: that computes it exactly as `in_conversation` and `asleep`
                  #: are, and for the same stated reason -- a second reader of
                  #: the scene row would be the two-spellings fault. These are
                  #: the social layer's ROSTER KEYS (`id:Ryan`, `anon:<pid>`);
                  #: `rituals.claim`'s vocabulary is `slug(name)` and the two
                  #: meet at `people.record_key_for` and nowhere else
                  #: (`mind/people.py:310`). Empty is a legitimate reading and
                  #: it drops a ritual raise, which is correct: a beat about a
                  #: named person cannot be claimed for nobody.
                  present: Sequence[str] = (),
                  #: BRIEF 693 (b): the words job's call at the line's FINAL
                  #: (`l4.words`' `voiced`), for the reply window.
                  voiced: Any = None,
                  #: BRIEF 693b: the words job's call as a follow-up starts
                  #: waiting for the robot's own audio (`l4.words`' `waiting`).
                  waiting: Any = None,
                  #: BRIEF 665: an async callable, the warm of his prefix.
                  restore: Any = None,
                  now: float | None = None,
                  wall: float | None = None) -> dict[str, Any]:
    """Perform one gate decision. Returns what happened; never raises.

    **BRIEF 665: A BID, SPOKEN OR WORDLESS, GOES OUT WHEN THE WARM OF HIS PREFIX
    HAS FINISHED.** His answer to a bid took 13 to 21 s to first token when the
    inner voice's passes had evicted his prefix. The robot chooses the moment
    of a bid and arriving a few seconds later costs nothing, so `restore` is
    awaited here, before any rung is routed, and the wait is that warm's own
    length and nothing else (p50 256 ms on a held prefix). Rung 6 (a mull)
    says nothing to him and does not wait. A warm that fails costs the bid
    nothing: it goes out anyway.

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

    #: **TASK 202: RUNG 6 IS THE THINKING RUNG AND IT GOES NOWHERE NEAR
    #: `_words` OR `bid.initiate`.** Both of those perform something the room
    #: can see; a mull says nothing and moves nothing. It is routed first
    #: because the two branches below are an if/else over everything else, and
    #: an unrouted rung would fall through to `answerer.initiate`, which
    #: `bid.compose` would decline structurally -- a correct refusal under the
    #: wrong name, which is the "two answers must not arrive as the same
    #: message" rule.
    if rung == rows.RUNG_MULL:
        return await _mull(decision, rung=rung, muller=muller, at=at)

    if restore is not None:
        try:
            await restore()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a warm never costs the bid
            log.warning("perform: the warm before the bid raised", exc_info=True)

    if rung in (rows.RUNG_WORDS, rows.RUNG_OPEN):
        return await _words(decision, rung=rung, who=who, store=store, engine=engine,
                            answerer=answerer, speech_enabled=speech_enabled,
                            rest_factor=rest_factor, asleep=asleep,
                            hold=hold, tts_ok=tts_ok,
                            session_id=session_id, opening=opening, valence=valence,
                            decider=decider, openness=openness,
                            in_conversation=in_conversation,
                            present=present, voiced=voiced, waiting=waiting,
                            at=at, wall=wall)

    #: RUNGS 0 TO 3 ARE `bid`'s, unchanged. It composed them, it writes their row, and
    #: it re-applies the rest clamp and the speaking refusal at the act's own door --
    #: which is deliberate, because a decision and its act can be separated by time.
    if answerer is None:
        return {"performed": False, "reason": "no_answerer", "rung": rung}
    #: TASK 355: THE WANT IN WORDS, resolved here by the same resolver and the
    #: same three cases the words job's frame uses (`_want_of`), and handed to
    #: the act's writer so the row carries it and a delivered act keeps it for
    #: the conversation (`last_bid.record`, inside `initiate`).
    #: BRIEF 521: every read below goes to a worker thread, as 516's did in
    #: `_words`: `perform` runs outside the read-ahead's `serving()`.
    _key, _note, want = await asyncio.to_thread(_want_of, store, decision)
    #: BRIEF 367 (1): THE CAUSE, FROM THE DECISION'S OWN FIELDS. `why` is the
    #: CANDIDATE's (the gate's own `why` is the literal "act" on every act it
    #: allows), the cause carries the producer, its source, its words and the
    #: gate's terms, and the opening's kind is the one `_decide` put on it.
    from .bid import cause_of

    #: BRIEF 449 x 452: a LOOK names its object, so the glance part turns the
    #: head to the thing the question is about, not to his face.
    #: BRIEF 458 (2): AND an attention look at a thing (`moment._look_label`)
    #: rides the same `look_at` -- one way to look at a thing, not two.
    look_at = (await asyncio.to_thread(_look_label, store, decision,
                                       at=float(at if wall is None else wall))
               or str(decision.get("look_label") or "").strip())
    #: BRIEF 467 (1): a wordless occasion's emotion carries the mood's tag.
    emotion = str(decision.get("emotion") or "").strip()
    from .bid import kept

    #: BRIEF 521: the thing's bearing, resolved on a worker thread.
    resolve_look = getattr(answerer, "resolve_look", None)
    if look_at and callable(resolve_look):
        await asyncio.to_thread(resolve_look, look_at)
    try:
        row = answerer.initiate(rung=rung, who=who,
                               why=_act_why(decision),
                               valence=valence, beeps=beeps, speaking=speaking,
                               in_conversation=in_conversation,
                               want=want,
                               subject_chars=len(str(decision.get("subject") or "")),
                               origin=str(decision.get("origin") or ""),
                               agenda_id=str(decision.get("agenda_id") or ""),
                               cause=cause_of(decision),
                               opening=(opening if isinstance(opening, str) and opening
                                        else decision.get("opening")),
                               bid_key=(str(decision["bid_key"])
                                        if decision.get("bid_key") else None),
                               **({"look_at": look_at} if look_at else {}),
                               **({"emotion": emotion} if emotion else {}))
    except Exception:  # noqa: BLE001 - a failed act is a reason, not a crash
        log.warning("perform: the act at rung %s raised", rung, exc_info=True)
        return {"performed": False, "reason": "act_failed", "rung": rung}
    #: BRIEF 521: the act's want, kept on a worker thread (`bid.kept`).
    await kept(answerer)
    if row is not None and row.get("delivered") is True:
        spent_at = float(at if wall is None else wall)
        look = await asyncio.to_thread(_look_key, store, decision, at=spent_at)
        if look:
            #: BRIEF 449 (2): A LOOK DOES NOT SPEND THE QUESTION IT LOOKS FOR,
            #: and one inner-life pass follows it with the view row as source.
            out = {"performed": True, "reason": "", "rung": rung, "act": row}
            out["look"] = await _look_pass(store, look, muller=muller, at=spent_at)
            return out
        await asyncio.to_thread(_habituate, store, decision, at=spent_at)
    return {"performed": row is not None, "reason": "" if row else "declined",
            "rung": rung, "act": row}


def _look_key(store: Any, decision: Mapping[str, Any], *, at: float) -> str:
    """BRIEF 449 (2): the curiosity this act LOOKS at, or "".

    A curiosity candidate's row with a live opportunity (`mind.pursuit`): read
    off the row and not the candidate's meta, so a candidate that waited in
    the held queue (whose meta keeps only `store_key`) is a look too.
    """
    if str(decision.get("source") or "") != "curiosity":
        return ""
    key = str(decision.get("cause_source") or "")
    try:
        from mind.pursuit import live_opportunity
        from mind.residents import CURIOSITY_PREFIX, _raw
    except Exception:  # noqa: BLE001 - an unbuilt faculty looks at nothing
        return ""
    if not key.startswith(CURIOSITY_PREFIX):
        return ""
    return key if live_opportunity(_raw(store, key), now=at) else ""


def _look_label(store: Any, decision: Mapping[str, Any], *, at: float) -> str:
    """BRIEF 449 x 452: the label a look's live opportunity matched, or "".

    Only an OBJECT arm names a thing; a person or activity arm's look is the
    face glance it always was."""
    key = _look_key(store, decision, at=at)
    if not key:
        return ""
    try:
        from mind.pursuit import ARM_OBJECT, live_opportunity
        from mind.residents import _raw

        opp = live_opportunity(_raw(store, key), now=at) or {}
        if opp.get("arm") != ARM_OBJECT:
            return ""
    except Exception:  # noqa: BLE001 - an unread row is a face glance
        return ""
    label = opp.get("label")
    return label.strip() if isinstance(label, str) else ""


async def _look_pass(store: Any, key: str, *, muller: Any, at: float) -> dict[str, Any]:
    """The one inner-life pass after a look, then the look counted. Never raises.

    The pass is the mull's (`InnerLife.mull(topic=)`, its own budget and tool
    wall), told what it looked at and the row to cite; its RESOLVE closes the
    question via `look` (`inner_life._resolve_curiosity`) or leaves it open."""
    from mind import pursuit

    faculty = muller
    if faculty is not None and not hasattr(faculty, "mull") and callable(faculty):
        faculty = faculty()
    passed = False
    if faculty is not None and hasattr(faculty, "mull"):
        try:
            topic = await asyncio.to_thread(pursuit.look_topic, store, key, now=at)
            got = await faculty.mull(f"look {key}", now=at, topic=topic)
            passed = isinstance(got, Mapping) and bool(got.get("run_id"))
        except Exception:  # noqa: BLE001 - a failed pass is a look still counted
            log.warning("perform: the look's pass raised", exc_info=True)
    try:
        counted = await asyncio.to_thread(pursuit.looked, store, key, now=at)
    except Exception:  # noqa: BLE001 - the record never costs the act
        log.warning("perform: the look on %s was not counted", key, exc_info=True)
        counted = {}
    return {"key": key, "passed": passed, "resolved": bool(counted.get("resolved"))}


def _act_why(decision: Mapping[str, Any]) -> str:
    """BRIEF 367: the act row's `why` is the CANDIDATE's, never the gate's "act"."""
    return str(decision.get("candidate_why") or decision.get("why") or "gate")


def _habituate(store: Any, decision: Mapping[str, Any], *, at: float) -> bool:
    """BRIEF 367 (3a): a delivered act ON a curiosity spends that curiosity.

    The curiosity is the decision's `cause_source` for a curiosity candidate,
    and for an agenda item DRAWN from one it is the item's `store_key`
    (`agenda.Item.store_key`, the producing faculty's row: loom, reverie and
    the glances arm `curiosity.*` rows). Any other key is not a curiosity and
    nothing is spent. Never raises.
    """
    try:
        from mind.residents import CURIOSITY_PREFIX

        from mind import curiosity as mind_curiosity
    except Exception:  # noqa: BLE001 - an unbuilt faculty spends nothing
        return False
    keys = []
    if str(decision.get("source") or "") == "curiosity":
        keys.append(str(decision.get("cause_source") or ""))
    keys.append(str(decision.get("store_key") or ""))
    for key in keys:
        if key.startswith(CURIOSITY_PREFIX):
            return mind_curiosity.habituate(store, key, now=float(at)) is not None
    return False


async def _words(decision: Mapping[str, Any], *, rung: int, who: str | None,
                 store: Any, engine: Any, answerer: Any, speech_enabled: bool,
                 rest_factor: float, asleep: bool, hold: Any, tts_ok: Any,
                 session_id: str,
                 opening: str | None, valence: float, decider: Any,
                 openness: str, at: float, wall: float | None,
                 in_conversation: bool = False,
                 present: Sequence[str] = (),
                 voiced: Any = None, waiting: Any = None) -> dict[str, Any]:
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
        if consulted.action == decide_mod.WORTH_DROP:
            #: BRIEF 522: a drop declines the agenda item (`agenda.load`,
            #: `save`, the lifecycle row), store work taken on a worker thread;
            #: a hold is the moment's own queue and stays on the loop.
            consulted = await asyncio.to_thread(decider.apply, consulted, decision,
                                                at=row_at)
        else:
            consulted = decider.apply(consulted, decision, at=row_at)
        if consulted.action in (decide_mod.WORTH_HOLD, decide_mod.WORTH_DROP):
            decider.record(consulted, live_answer=decide_mod.LIVE_NOT_RUN, at=row_at)
            return {"performed": False,
                    "reason": (REFUSAL_WORTH_HOLD
                               if consulted.action == decide_mod.WORTH_HOLD
                               else REFUSAL_WORTH_DROP),
                    "rung": rung, "gate_reason": str(decision.get("why") or ""),
                    "worth": consulted.action}

    #: **TASK 219 STEP 1: THE WANT IS RESOLVED TO THE ROBOT'S OWN WORDS HERE.**
    #:
    #: The agenda item carries its producing faculty's exact store key
    #: (`agenda.Item.store_key`, through `to_candidate`'s meta and the decision)
    #: and never the realization text, because the text is the robot's own
    #: sentence and lives in the faculty's own row. 213 forwarded `subject`,
    #: which `as_row` SLUGS, so for a loom or reverie item the model was handed
    #: `curiosity loom <hex>` as the thing it had been meaning to say -- and it
    #: said so out loud, 7 of 7 post-213 loom and reverie remarks.
    #:
    #: THIS IS THE ONE SITE AND `residents.note_for_key` IS THE ONE RESOLVER.
    #: It lives beside the row's writer (`mind.residents.arm_curiosity`), it is
    #: bounded there (`NOTE_CHARS`), and it returns "" for every miss. There is
    #: no second spelling in `brain` and no shape test anywhere: whether the
    #: frame refuses is decided by `store_key` being present and `note` being
    #: empty, which is structural.
    #: BRIEF 516: `perform` runs after the tick, outside the read-ahead's
    #: `serving()`, so every store read here is a direct read on the loop
    #: thread. This one, the counts below and the ritual branch's reads go to
    #: a worker thread.
    store_key, note, want = await asyncio.to_thread(_want_of, store, decision)
    #: BRIEF 654: DECISION 214's MARK RIDES THE RAISE'S WORDS. What the robot
    #: wondered or worked out (a curiosity's question and findings, a goal's
    #: finding, an inferred fact) is quoted to the words frame marked as its
    #: own thought, never his words (`residents.inferred_mark`).
    if note:
        mark = await asyncio.to_thread(_inferred_mark, store, store_key)
        if mark:
            note = f"{note} ({mark})"
        #: BRIEF 668: A QUESTION ABOUT A THING IT LOOKED AT SPEAKS FROM THE
        #: LOOK: what the close look saw first, the question after it still
        #: marked as its own inference (`sighting.speak_from_look`).
        seen = await asyncio.to_thread(_seen_for, store, store_key)
        if seen:
            from mind import sighting as mind_sighting

            note = mind_sighting.speak_from_look(note, seen)
        #: BRIEF 711: A QUESTION ONLY ITS EYES REPORTED, UNCONFIRMED, IS ASKED
        #: AS A CHECK OF WHAT IT SAW (`worth.eyes_only`, `check_words`). One a
        #: close look saw speaks from the look above; one 668 grounds on a
        #: thing waits for that look and never reaches here unlooked.
        elif await asyncio.to_thread(_eyes_only, store, store_key):
            from mind import worth as mind_worth

            note = mind_worth.check_words(note)
    #: **TASK 310 STEP 5: WHAT IT ALREADY RAISED TODAY, AS TWO COUNTS.**
    #:
    #: Read here and not in `l4` for 219's reason above: this is the site that
    #: already holds the agenda and `l4` has none. Both come off the cooling
    #: table keyed by the topic hash, which is the key that makes two
    #: near-duplicate arms one topic (results 309 option 5) -- counting raises
    #: by ident would say "once" about a topic raised four times under four
    #: idents, which is the fault this step exists to close.
    raised_today, unanswered = await asyncio.to_thread(
        _raised_counts, store, decision, at=float(row_at))
    #: BRIEF 728: WHERE IT COMES FROM AND ITS FORM, read off the refs the item
    #: already carries (`mind.telling`), on a worker thread as the reads above.
    grounds, form = await asyncio.to_thread(_telling_of, store, decision, at=float(row_at))
    #: BRIEF 803 (3): the days its grounds were had, for 730's day check on
    #: every line (not only a follow-up's).
    ground_days = await asyncio.to_thread(_ground_days, store, decision, at=float(row_at))
    #: BRIEF 921: what he knows of the item, off its row's stamp.
    he_knows = await asyncio.to_thread(_he_knows_of, store, decision, at=float(row_at))
    #: BRIEF 774 (step 3): ON A LINE IT STARTS (not an afterthought, not inside
    #: an open conversation with it), the camera's account that he looks busy,
    #: from the two newest gists (`moment.interruptible_reading`).
    busy = ""
    if str(decision.get("origin") or "") != l4.AFTERTHOUGHT_ORIGIN and not in_conversation:
        from . import moment as moment_mod

        gists = await asyncio.to_thread(moment_mod.recent_gists, store)
        busy = busy_ground(gists, now=float(at))
        #: BRIEF 898 (b): and talk it overheard, when recent, as counts only
        #: (`overheard_talk.ground`), a second line of the same frame. Talk
        #: before his newest arrival is not counted (his greeting).
        from . import overheard_talk

        heard = await asyncio.to_thread(overheard_talk.ground_now, store, now=float(at))
        busy = "\n".join(g for g in (busy, heard) if g)
    #: **TASK 315: AN INTENTION'S REFRACTORY IS STAMPED HERE, BEFORE THE ACT.**
    #:
    #: Design 6.3, verbatim: "the refractory stamped before the act so nothing
    #: fires twice". So the call is on this side of the await and not beside
    #: `_mark_raised` below -- a stamp taken after the terminal leaves open
    #: exactly the window the rule exists to close, and the two orders are
    #: indistinguishable from the end state.
    #:
    #: It is AFTER the worth decider's hold/drop returns above, because those
    #: return without acting at all and an intention must not be spent by a
    #: decision that never reached speech. What it IS spent by is a run that
    #: then answered `STAY_SILENT`: that is the cost of 6.3's order, it is
    #: pinned by its own arm, and it is not hidden behind `spoke`.
    #:
    #: `fired` CLOSES A `once` ROW and only stamps a `recurring` one, so the
    #: lifecycle is the faculty's and this site decides nothing about it.
    #: **BRIEF 472 -> 477: THE LINE IS COUNTED HERE, BEFORE THE WORDS, AND
    #: NOTHING IS REFUSED BY THE COUNT.** Every raise of an agenda item in
    #: words -- the agenda's own items, a goal, 449's pursued curiosity, 456's
    #: night note, the subconscious's connect -- funnels through this one
    #: site. `reach_out.spend` counts it into the day's `used` (a fact) and
    #: adds its line to the pressure the gate prices the NEXT spoken rung at
    #: (`moment.Gate.decide`, `said`): decision 187, decision 83. Whether a
    #: line is spoken was decided by that gate before this call. Before the
    #: intention's fire and the ritual's claim; after the worth decider's
    #: hold/drop, which never speak. A run that then says nothing gives the
    #: line back (`_release`), so it adds no pressure.
    reach = None
    if str(decision.get("agenda_id") or ""):
        from mind import reach_out

        reach = await asyncio.to_thread(
            reach_out.spend, store, now=float(row_at),
            caller=str(decision.get("origin") or "agenda"),
            ref=_agenda_ref(str(decision.get("agenda_id") or "")))
    intention = None
    intention_prior = None
    if str(decision.get("origin") or "") == INTENTION_ORIGIN:
        #: BRIEF 530: the row as it stood, so a refused raise can put it back.
        intention_prior = await asyncio.to_thread(_intention_row, store, decision)
        intention = await asyncio.to_thread(_fire_intention, store, decision, at=row_at)
    #: **TASK 316: A RITUAL BEAT IS CLAIMED HERE, BEFORE THE WORDS ARE ASKED
    #: FOR, AND HONOURED ON EVERY EXIT BELOW.**
    #:
    #: Design 6.4, verbatim: rituals are "honoured by a claim-and-honour
    #: transaction so a beat cannot fire twice, starved if claimed and never
    #: spoken". Both halves have to be here and nowhere else:
    #:
    #: * THE CLAIM IS BEFORE THE AWAIT for 315's reason one line up -- a claim
    #:   taken after the terminal leaves exactly the double-greet window the
    #:   transaction exists to close, and the two orders are indistinguishable
    #:   from the end state. `claim` is also the ONE write that carries the
    #:   heartbeat, the reconcile, the accrual and the lifecycle, so this call
    #:   is what makes any of those run in service at all.
    #: * AND IT IS AFTER THE WORTH DECIDER'S hold/drop above, for 315's reason
    #:   too: those return without acting and a beat must not be spent by a
    #:   decision that never reached speech.
    #:
    #: **None IS NOT A FAILURE, IT IS "NOT THIS BEAT, NOT NOW"** -- outside the
    #: window, inside the 1800 s spacing, a blocked proposal spool, or nobody
    #: named present. The raise is dropped without asking for words, because
    #: `agenda_items` OFFERS and `claim` is the authority on whether a beat
    #: fires (the faculty's own docstring draws that line). The item is left on
    #: the agenda: not-selectable-now is not spent.
    #:
    #: **BRIEF 392: THE ITEM'S OWN RITUAL, AND ITS CONDITION, AT THE RAISE.** The
    #: claim used to fire WHICHEVER beat was selectable, so on 11-07 the
    #: welcome-back item claimed morning-greeting and the model was told "welcome
    #: back" after a 7 h absence, and said "a week". Now the item's ritual is
    #: the only one claimable, its condition is re-checked first (refused and the
    #: item marked superseded when it no longer holds), and the cause line with
    #: the measured gap rides into the frame.
    ritual = None
    ritual_cause = ""
    if str(decision.get("origin") or "") == RITUAL_ORIGIN:
        ritual_id = await asyncio.to_thread(_ritual_of, store, decision)
        #: BRIEF 498: an `entities` query per present key, on a worker thread
        #: (live: `people.record_key_for` held the loop over 200 ms).
        names = await asyncio.to_thread(_record_names, store, present)
        try:
            from mind import rituals as mind_rituals
        except Exception:  # noqa: BLE001 - an unbuilt faculty is a refusal, not a crash
            mind_rituals = None
        if ritual_id and mind_rituals is not None:
            #: BRIEF 516: live 2026-11-17 02:10:15Z this read (`arrival_events`,
            #: a ledger query) held the loop 205 ms in `Store._decode`.
            cond = await asyncio.to_thread(mind_rituals.check_condition, store,
                                           ritual_id, present=names, now=float(row_at))
            if cond.get("holds") is False:
                detail = {k: cond.get(k) for k in ("ritual_id", "reason", "person",
                                                   "absence_h", "threshold_h")}
                detail["agenda_id"] = str(decision.get("agenda_id") or "")
                await asyncio.to_thread(mind_rituals.count_raise, store,
                                        mind_rituals.REFUSED_CONDITION,
                                        now=float(row_at), detail=detail)
                if detail["agenda_id"]:
                    from mind import agenda as mind_agenda

                    await asyncio.to_thread(mind_agenda.supersede_condition, store,
                                            detail["agenda_id"], now=float(row_at),
                                            detail=detail)
                await asyncio.to_thread(_release, store, reach, at=row_at)
                return {"performed": False, "reason": REFUSAL_RITUAL_CONDITION,
                        "rung": rung, "gate_reason": str(decision.get("why") or ""),
                        "condition": detail}
        if not ritual_id:
            #: An item that names no ritual this faculty has cannot be claimed
            #: for some OTHER beat -- that substitution is the 11-07 fault.
            await asyncio.to_thread(_release, store, reach, at=row_at)
            return {"performed": False, "reason": REFUSAL_RITUAL_UNCLAIMED,
                    "rung": rung, "gate_reason": str(decision.get("why") or "")}
        #: BRIEF 516: the claim reads `arrival_events` and the entities too.
        #: Its one caller is this branch, awaited in turn by the moment task.
        ritual = await asyncio.to_thread(_claim_ritual, store, present=present,
                                         at=row_at, ritual_id=ritual_id)
        if ritual is None:
            await asyncio.to_thread(_release, store, reach, at=row_at)
            return {"performed": False, "reason": REFUSAL_RITUAL_UNCLAIMED,
                    "rung": rung, "gate_reason": str(decision.get("why") or "")}
        ritual_cause = str(ritual.get("cause") or "")
        if mind_rituals is not None:
            await asyncio.to_thread(
                mind_rituals.count_raise, store, mind_rituals.RAISED, now=float(row_at),
                detail={"ritual_id": str(ritual.get("id") or ""),
                        "person": ritual.get("person"), "absence_h": ritual.get("absence_h"),
                        "agenda_id": str(decision.get("agenda_id") or ""),
                        "cause": ritual_cause})
    #: TASK 316: the sentence the honour needs, "" until there is one. The
    #: `finally` is what makes `rituals.honor` run on EVERY exit of this path --
    #: spoken, silent, every refusal `l4.words` reports, and an exception -- and
    #: run exactly ONCE, which a honour per return path could not promise. A
    #: beat left holding a claim nobody honours is 6.4's starvation state, and
    #: `reconcile` is deliberately left to be the only thing that ever reverts
    #: one: it has the 360 s evidence this site does not.
    spoken = ""
    delivered = False
    #: BRIEF 530: the words were asked for and NO RUN came back (the engine's
    #: BUSY for a non-person turn past his run, or the social gate shut). That
    #: never reached speech, so it is not 6.3's "chose silence" cost: what was
    #: stamped before the words is put back and the item stays offered.
    refused = False
    #: BRIEF 774: the line was a check (`l4.OUTCOME_FIRST`); set below.
    first = False
    #: **BRIEF 473: SPEAKING UP, THE HEAD TURNS TO THE LISTENER FIRST.** Every
    #: line this function asks for is one no turn of his opened -- the agenda's
    #: items, a pursuit line, the night note, the subconscious's connect, a
    #: ritual's greeting, a goal, an intention -- so this is the one site.
    #: After every refusal above (none of them speaks) and BEFORE the words
    #: run, so the look is commanded before the first word; held through the
    #: line by the relay's claim and released at the line's speech end, or in
    #: the `finally` below when nothing was spoken.
    look = await address_listener(answerer, who=who, present=present)
    try:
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
                              #: TASK 213: THE WANT, forwarded. The gate's decision has
                              #: carried `subject` and `origin` since 158 D3
                              #: (`moment.py:2246`) and this call dropped them, so the
                              #: model was asked to say the one thing it had been
                              #: meaning to say and was never told what that was. Three
                              #: keywords, not a re-read of the candidate: `l4` has no
                              #: agenda and a second reader of the item would be the
                              #: two-spellings fault.
                              subject=str(decision.get("subject") or ""),
                              origin=str(decision.get("origin") or ""),
                              source=str(decision.get("source") or ""),
                              #: TASK 219 step 1: THE NOTE, RESOLVED HERE, ONCE.
                              #: `store_key` is the key verbatim and `note` is the
                              #: faculty's own `question` text for it, resolved just
                              #: above by the one resolver that lives beside the
                              #: row's writer. `l4` is handed both and reads the key
                              #: only as present-or-absent: with a key and no note
                              #: the frame refuses structurally, with no key it
                              #: quotes the subject as it did before 219.
                              store_key=store_key, note=note,
                              #: TASK 310 step 5: counts only, read just above.
                              raised_today=raised_today, unanswered=unanswered,
                              #: BRIEF 392: the measured cause ("Ryan has been
                              #: away 7 hours ..."), "" for every other origin.
                              cause=ritual_cause,
                              in_conversation=in_conversation,
                              #: BRIEF 632 (rider 2): said as a change of subject.
                              topic_turn=bool(decision.get("topic_turn")),
                              #: BRIEF 690 (5): the item's own why and the person
                              #: it speaks to, for the line's checks.
                              item_why=str(decision.get("candidate_why") or ""),
                              listener=_listener(who, present),
                              #: BRIEF 484 (11): the want the words job weighs
                              #: against its own pressure.
                              want=words_want(decision),
                              voiced=voiced, waiting=waiting,
                              #: BRIEF 728: the telling frame's grounds and form.
                              grounds=grounds, form=form, busy=busy,
                              ground_days=ground_days,
                              #: BRIEF 921: what he knows of it.
                              he_knows=he_knows,
                              now=at)
        #: `delivered` IS THE RUN'S OWN OUTCOME, not the submission's: `l4.words` reports
        #: `reason=""` only when the reply was words, and `stay_silent`, `instead`,
        #: `capped` or one of E2's five refusals otherwise. An act row that read
        #: `delivered: true` because a turn was submitted would be the
        #: queued-count-versus-spoken fault in a new place.
        spoke = said.get("admitted") is True and said.get("reason") == ""
        delivered = spoke
        #: BRIEF 690 (2), (3): NOTHING WAS HEARD, AND NOT BY THE MODEL'S
        #: CHOICE -- refused before the call (530's `refused`), preempted, an
        #: error or a timeout, the directive echoed, a line dropped unspoken.
        #: What was stamped before the words is put back and the item stays
        #: offered; `silent` and `instead` are the model's own and spend as
        #: before. A words dict without an outcome (before 690) reads as 530's
        #: test did.
        #: BRIEF 897 (a): and a choice of silence keeps its want as a refusal
        #: does (`l4.WANT_KEPT`); it is still charged to the words job.
        refused = (said.get("outcome") in l4.WANT_KEPT if said.get("outcome")
                   else said.get("admitted") is False)
        #: BRIEF 774 (step 3): IT ASKED FIRST WHETHER HE HAS A MOMENT. The line
        #: was heard, the want was not spent: nothing below marks it raised,
        #: the reach is released as for an unheard line, its want is kept for
        #: his reply (`last_bid`'s `first` state) and one response check is
        #: armed, so no reply cools it as an unanswered line does.
        first = said.get("outcome") == l4.OUTCOME_FIRST
        #: TASK 316: THE SENTENCE, from the one branch of `l4.words` that
        #: reports one. It is read under `spoke` rather than unconditionally
        #: because that is the same predicate the words branch is, and a text
        #: carried off any other outcome would be a line nobody heard.
        if spoke:
            spoken = str(said.get("text") or "")
            #: BRIEF 473: the claim is this run's; its speech end releases it.
            address_settled(answerer, look, said.get("run_id"))
        elif first:
            address_settled(answerer, look, said.get("run_id"))
            await asyncio.to_thread(_arm_first, store, decision, at=row_at,
                                    session_id=session_id,
                                    run_id=str(said.get("run_id") or ""))
        #: D3's row is written HERE and not before the call, because `live_answer` is
        #: the one column H4 scores the engine against and it does not exist until the
        #: words job has reported. A row written at `ask` time would have carried the
        #: engine's answer with nothing to compare it to.
        if consulted is not None:
            decider.record(consulted, live_answer=decide_mod.live_answer_for(said),
                           at=row_at, run_id=said.get("run_id"))
        #: **TASK 213 ITEMS 1 AND 2: THE SPEECH PATH MARKS THE ITEM RAISED.**
        #:
        #: Until this, `agenda.mark_raised` had exactly one caller -- `Decider._drop`,
        #: on the DECLINE path -- so nothing anywhere marked an item raised when the
        #: robot actually said it. `agenda.once_per_day_per_person` reads that map as
        #: design 3.5's habituation, the double-greet guard, and it was therefore
        #: inert in both directions at once: empty in the store, and structurally
        #: unable to see a success even when one happened. An item that genuinely
        #: reached speech was re-offered and eligible again the same day, which is
        #: exactly what the guard exists to stop (gx10-1's finding, 2026-10-17).
        #:
        #: **GATED ON `spoke`, WHICH IS THE RUN'S OWN OUTCOME**, not on submission.
        #: A remark that was admitted and then answered `STAY_SILENT` did not raise
        #: the want and must not spend its day -- marking it there would turn the
        #: robot's choosing not to speak into a day-long silence about that item,
        #: which is the opposite of what the guard is for.
        #:
        #: THE STATE WRITE IS THE BEHAVIOURAL HALF AND THE ROW IS ONLY THE RECORD,
        #: and they land together for a reason worth keeping: an accurate
        #: `agenda.raised` series over a guard that still could not fire would read
        #: as evidence the guard was working.
        if spoke:
            await asyncio.to_thread(_mark_raised, store, decision, at=row_at,
                                    session_id=session_id,
                                    run_id=str(said.get("run_id") or ""))
            #: BRIEF 367 (3a): raising an item drawn from a curiosity spends it.
            await asyncio.to_thread(_habituate, store, decision, at=float(row_at))
        #: **TASK 324: A RAISED GOAL STAMPS `last_proactive_at`, HERE, GATED ON
        #: `spoke`.**
        #:
        #: Brief 324 clause 5: the offer returns only when the goal was "not
        #: raised within 3 days (`last_proactive_at`)", and s12's rule for the
        #: stamp is "raising is proactive timing, not progress" -- so this
        #: writes the timing and touches neither `progress` nor
        #: `last_progressed`, and a goal mentioned every day and never worked on
        #: still goes stale.
        #:
        #: GATED ON `spoke` AND BESIDE `_mark_raised`, not before the await
        #: where 315's intention fires. The two rules pull opposite ways and
        #: both are quoted: design 6.3 wants an intention's refractory spent
        #: "before the act so nothing fires twice", while this stamp is a
        #: three-day ANTI-NAG window over something actually said to him -- and
        #: `_mark_raised`'s own comment is the argument, verbatim: "a remark
        #: that was admitted and then answered STAY_SILENT did not raise the
        #: want and must not spend its day". A silent run leaves the goal
        #: offerable at the next `collect`, which is right: it was not raised.
        #: **BRIEF 506 (1): THE LINE IS KEPT FOR THE TURNS THAT ANSWER IT**,
        #: with a finding's whole substance read BEFORE `_tell_finding` marks
        #: it (and the older untold ones it carries) told. The words spoken
        #: are `spoken`, untouched: the hook is worded as it was.
        if spoke:
            from . import own_line

            finding = (await asyncio.to_thread(own_line.finding_of, store,
                                               decision.get("store_key"))
                       if _goal_of_store_key(decision.get("store_key")) else None)
            await asyncio.to_thread(
                own_line.record,
                store, at=float(row_at), said=spoken, session_id=session_id,
                run_id=str(said.get("run_id") or ""),
                origin=str(decision.get("origin") or ""),
                agenda_id=str(decision.get("agenda_id") or ""),
                agenda_ref=_agenda_ref(str(decision.get("agenda_id") or "")),
                want=want, finding=finding,
                #: BRIEF 738 (4): the curiosity the line put to him, if any.
                curiosity=str(decision.get("store_key") or ""))
        if spoke and str(decision.get("origin") or "") == GOAL_ORIGIN:
            if _goal_of_store_key(decision.get("store_key")):
                #: BRIEF 499: A FINDING IS TOLD ONCE. Marked told on its goal
                #: (open or closed) with what was said, and its item leaves
                #: the agenda -- after `_mark_raised`, which resolves the item.
                #: BRIEF 500 (planning's ruling, decision 189): telling it IS
                #: bringing the goal up, so `goals.told` stamps
                #: `last_proactive_at` and the next goal offer pays for it.
                await asyncio.to_thread(_tell_finding, store, decision, at=row_at,
                                        said=spoken, run_id=str(said.get("run_id") or ""))
            else:
                #: BRIEF 441: with what was said and the run that said it, so
                #: the raise lands on the goal's log with the spoken turn's id.
                await asyncio.to_thread(_stamp_goal_raise, store, decision, at=row_at,
                                        said=spoken, run_id=str(said.get("run_id") or ""))
        #: **TASK 315: A CLOSED INTENTION'S ITEM LEAVES THE AGENDA, AND IT LEAVES
        #: HERE RATHER THAN AT THE FIRE.**
        #:
        #: Two orderings are forced and they pull opposite ways. The fire is before
        #: the act (design 6.3); the retraction is AFTER `_mark_raised`, because
        #: that is what arms 310's response check and it resolves the item through
        #: `agenda.from_row` -- retracting first would hand it a missing row and the
        #: raise would cool nothing, which is a shared mechanism losing a reading to
        #: fix this faculty's.
        #:
        #: NOT GATED ON `spoke`. The refractory was spent before the act whatever
        #: the run then answered, so an item left behind by a silent run would be
        #: re-offered tomorrow against a row that is already closed.
        #:
        #: The cost is one extra agenda load and save on the raise that closes an
        #: intention, which is rare by construction (`once`, and then the row is
        #: gone).
        #: BRIEF 513: and a task done or told, whose recurring row stays open.
        if (refused or first) and intention_prior is not None:
            await asyncio.to_thread(_unfire_intention, store, intention_prior,
                                    at=row_at, why=str(said.get("reason") or "refused"))
            intention = None
        if _spent_intention(intention):
            await asyncio.to_thread(_drop_item, store, decision)
        #: BRIEF 730: WHAT A PRODUCER OF WHAT IT HAS MADE IS TOLD ONCE (a
        #: lookup, a story, a follow-up): marked told on the producer's own
        #: row and its item dropped, after `_mark_raised`, as a finding is.
        if spoke and _told_once(decision):
            await asyncio.to_thread(_tell_produced, store, decision, at=row_at)
        #: BRIEF 445: the fired intention closes with the turn that carried it
        #: (None when the run said nothing), on every exit after the words.
        if intention is not None:
            await asyncio.to_thread(_close_intention, store, decision,
                                    run_id=str(said.get("run_id") or ""))
        #: **TASK 316: A CLAIMED BEAT'S ITEM LEAVES THE AGENDA TOO**, after
        #: `_mark_raised` and not gated on `spoke`, both for 315's reasons
        #: above: the mark is what arms 310's response check and resolves the
        #: item, and the claim was spent before the act whatever the run then
        #: answered. `claim` stamped `last_fired`, so `selectable` refuses this
        #: beat for the rest of its cooldown either way, and the faculty offers
        #: it again at the next `collect` once it is selectable -- the drop is
        #: about this raise, not about the beat.
        if ritual is not None and not refused and not first:
            await asyncio.to_thread(_drop_item, store, decision)
        row = rows_act(rung=rung, who=who, why=_act_why(decision),
                       opening=opening, delivered=spoke or first, decision=decision,
                       openness=openness, run_id=said.get("run_id"), at=row_at,
                       want=want, look=look["look"],
                       look_bearing_deg=look["bearing_deg"],
                       outcome=said.get("outcome"),
                       unspeakable=said.get("unspeakable"))
        try:
            store.append("ledger", {"source": rows.SOURCE, "json": row}, writer=WRITER)
        except Exception:  # noqa: BLE001 - a row never costs the act
            log.warning("perform: the act row failed", exc_info=True)
        #: TASK 355: a SPOKEN act's want, with what was said, kept for the
        #: conversation. `record` refuses an undelivered row itself, so a
        #: `stay_silent` or a refused run keeps nothing.
        from . import last_bid

        await asyncio.to_thread(last_bid.record, store, row, at=row_at,
                                agenda_id=str(decision.get("agenda_id") or ""),
                                said=str(said.get("text") or "") if first else spoken,
                                #: BRIEF 774: a check line keeps its want for
                                #: his reply, with the run that said it.
                                first=first, run_id=str(said.get("run_id") or ""))
        #: **BRIEF 326: THE RAISE IS REGISTERED FOR AN OUTCOME, HERE, FROM THE
        #: ONE PLACE THIS MODULE WRITES ITS ACT ROW.**
        _register_outcome(answerer, row, run_id=said.get("run_id"))
        return {"performed": spoke, "reason": said.get("reason") or "", "rung": rung,
                "act": row, "words": said, "outcome": said.get("outcome"),
                "heard": not refused}
    finally:
        #: BRIEF 472: a raise that was not spoken spent nothing.
        if not delivered:
            await asyncio.to_thread(_release, store, reach, at=row_at)
            #: BRIEF 473: and a line not spoken holds no look (BRIEF 774: a
            #: check line was spoken, and its speech end releases it).
            if look["claimed"] and not first:
                answerer.unaddress()
        if ritual is not None:
            #: `was_silent` IS "no line to quote", which is the same reading
            #: `honor` itself takes: a non-empty `spoken` is the honoured day,
            #: and everything else is `silent` -- `skip_recent += 1`, no honour
            #: day, no `said` row for the relational judge. The `reverted`
            #: outcome is NOT reachable from here on purpose (see above).
            #: BRIEF 530: a refused raise REVERTS the claim (`honor`'s third
            #: outcome: neither spoken nor silent), so no day is skipped.
            await asyncio.to_thread(_honor_ritual, store, ritual, spoken=spoken,
                                    was_silent=not spoken and not refused, at=row_at)


async def _mull(decision: Mapping[str, Any], *, rung: int, muller: Any,
                at: float) -> dict[str, Any]:
    """Rung 6: hand the decision to the inner life and report what it did (202).

    **NOTHING ABOUT THE PASS CHANGES HERE.** The brief is explicit that
    performing a `mull` is "the existing pass ... on `reachy-iv`", so this
    function composes nothing, prompts nothing and writes no act row: it
    resolves the faculty, calls it, and turns its answer into the same
    `{performed, reason, rung}` shape every other rung returns. The pass's own
    ledger row (197's) is the record of what it thought, and the decision's
    `social.initiate` row is the record of why it was allowed to -- a third row
    here would be a second spelling of one event with no field the other two
    lack.

    **THE RESOLUTION TELLS AN ABSENT FACULTY FROM AN UNFIT ONE**, which is
    decision 67's lesson in a new seam: `app.py:2575` handed `Moment` a
    `RestWatcher` where a `RestScalar` was meant and a `getattr(..., 0.0)` read
    the wrong object exactly as it read a missing one, so the resting door never
    shut. A `None` here is a box with `BRAIN_MIND_INNER_LIFE` off and is normal;
    an object that cannot `mull` is a wiring fault and must not wear the same
    name.

    `performed` is the RUN, not the call: `InnerLife.mull` returns an
    `admission` and no `run_id` when the engine refused, and that is the case
    the brief's step 3 says discharges nothing. Reporting it as performed would
    make the one distinction the discharge rule rests on invisible to a census.
    """
    faculty = muller
    if faculty is not None and not hasattr(faculty, "mull") and callable(faculty):
        #: A CALLABLE RESOLVER IS ALLOWED so the bind can be taken before the
        #: mind registers its jobs -- `register_jobs` sets `mind.inner_life`
        #: during the scheduler build, which runs after the social task is
        #: constructed. Discriminated by the method and not by `callable`,
        #: because a faculty that ever grows a `__call__` would otherwise be
        #: invoked instead of asked.
        faculty = faculty()
    if faculty is None:
        return {"performed": False, "reason": REFUSAL_NO_MULLER, "rung": rung}
    if not hasattr(faculty, "mull"):
        log.warning("perform: the muller cannot mull (%s)", type(faculty).__name__)
        return {"performed": False, "reason": REFUSAL_MULL_FAILED, "rung": rung,
                "detail": type(faculty).__name__}
    why = str(decision.get("why") or "") or "the stimulation need"
    #: BRIEF 481 (2): the wants that raised it, off the candidate's meta, so
    #: the mull works the one it was raised by and its row names them. Passed
    #: only to a faculty that takes them.
    wants = list((getattr(decision.get("candidate"), "meta", None) or {})
                 .get("wants") or ())
    kwargs: dict[str, Any] = {"now": at}
    if wants and _takes(faculty.mull, "wants"):
        kwargs["wants"] = wants
    try:
        got = await faculty.mull(why, **kwargs)
    except Exception:  # noqa: BLE001 - a failed thought is a reason, not a crash
        log.warning("perform: the mull raised", exc_info=True)
        return {"performed": False, "reason": REFUSAL_MULL_FAILED, "rung": rung}
    got = got if isinstance(got, Mapping) else {}
    run_id = got.get("run_id")
    #: BRIEF 370: an idle tick that took ONE step of the open goal performed
    #: the mull with no turn of its own; a step that did not advance did not.
    if not run_id and got.get("goal_step") is not None:
        return {"performed": bool(got.get("advanced")),
                "reason": "" if got.get("advanced") else str(
                    (got.get("goal_step") or {}).get("outcome") or "no_step"),
                "rung": rung, "pass": dict(got)}
    if not run_id:
        return {"performed": False, "reason": str(got.get("admission") or "no_run"),
                "rung": rung, "pass": dict(got)}
    return {"performed": True, "reason": "", "rung": rung, "pass": dict(got)}


def _takes(fn: Any, name: str) -> bool:
    """Does `fn` accept the keyword `name`? False when it cannot be read."""
    import inspect

    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is inspect.Parameter.VAR_KEYWORD
                                 for p in params.values())


def _register_outcome(answerer: Any, row: Mapping[str, Any], *,
                      run_id: Any) -> bool:
    """BRIEF 326: put the DELIVERED raise on the outcome window. Never raises.

    **THE PREDICATE IS THE ROW'S OWN `delivered`, NOT A SECOND READING OF THE
    SAME FACT.** `spoke` is in scope at the call site and would have done the
    same thing today; the row's field is preferred because the row is what
    claims the act was delivered, so a registration taken off it cannot
    disagree with the record of what it registered. And it is checked here
    rather than at the call site so the "nothing is registered" arms -- refused,
    `stay_silent`, `instead`, `overlong`, `capped`, every E2 refusal -- are one
    returned False and not seven call sites to keep in step.

    **MEASURED AGAINST THE ROWS THE LIVE PATH ACTUALLY WRITES, NOT AGAINST A
    FIXTURE** (brief 325's near-miss: `value_asked is not None` exempted every
    item because `from_row` set the field on every row). On gx10-1's store,
    2026-10-30, 3,055 act rows at rung 4 or 5: 294 carry `delivered: true` and
    2,761 do not, so the field is a discriminator here and not a constant. And
    `parts` is non-empty on 294 of those 294 and on only 56 of the 2,761, so
    the run id this defers on is never missing on the population that reaches
    this function. Rung 5 is 0 of 3,055: nothing asks for it
    (`candidates.Candidate.lowest_rung`'s own note).

    **A DELIVERED RAISE WITH NO RUN ID IS NOT REGISTERED AND IS LOGGED.** It
    cannot be: the window has to open at the END of the speech and the run is
    the only key the falling edge carries. Registering it on the act's own
    instant would score the remark four seconds into its own twenty, which is
    the fault clause 2 exists to remove -- so the honest answer is no row and a
    line in the log, not a row measured against the wrong window.
    """
    if answerer is None or not hasattr(answerer, "register"):
        return False
    if row.get("delivered") is not True:
        return False
    rid = str(run_id or "")
    if not rid:
        log.warning("perform: a delivered raise carried no run id; its outcome "
                    "window cannot open at the speech's end and it is not scored")
        return False
    try:
        answerer.register(dict(row), posterior=rows.POSTERIOR_INITIATED,
                          run_id=rid)
    except Exception:  # noqa: BLE001 - a missing outcome never costs the act
        log.warning("perform: the raise could not be registered for an outcome",
                    exc_info=True)
        return False
    return True


def _raised_counts(store: Any, decision: Mapping[str, Any], *,
                   at: float) -> tuple[int, int]:
    """TASK 310 step 5's two counts, `(raised_today, unanswered)`, for the
    decision's agenda item. Never raises. BRIEF 516: moved out of `_words`
    unchanged, so it runs on a worker thread."""
    if not str(decision.get("agenda_id") or ""):
        return 0, 0
    try:
        from mind import agenda as mind_agenda
        from mind import cooling as mind_cooling

        state = mind_agenda.load(store)
        row = next((r for r in (state.get("items") or ())
                    if str(r.get("id")) == str(decision.get("agenda_id"))), None)
        item = mind_agenda.from_row(row) if isinstance(row, Mapping) else None
        if item is None:
            return 0, 0
        key = mind_agenda.key_for(item)
        return (mind_cooling.raised_today(state, key, now=float(at)),
                mind_cooling.unanswered(state, key))
    except Exception:  # noqa: BLE001 - a missing count is a quieter frame, not a crash
        log.warning("perform: the day's raises could not be read", exc_info=True)
        return 0, 0


def _seen_for(store: Any, store_key: str) -> dict[str, Any] | None:
    """BRIEF 668: the close look that saw this record's thing, or None."""
    try:
        from mind import sighting as mind_sighting

        return mind_sighting.seen_for(store, store_key)
    except Exception:  # noqa: BLE001 - an unread look is no look
        return None


def _eyes_only(store: Any, store_key: str) -> bool:
    """BRIEF 711: does this record's question rest only on what its eyes
    reported, unconfirmed (`worth.eyes_only`)? False on any failure."""
    if not str(store_key or "").startswith("curiosity."):
        return False
    try:
        from mind import sighting as mind_sighting
        from mind import worth as mind_worth

        return mind_worth.eyes_only(mind_sighting._record(store, store_key))
    except Exception:  # noqa: BLE001 - an unread record is asked as it stands
        return False


def _ground_days(store: Any, decision: Mapping[str, Any], *, at: float) -> list[str]:
    """BRIEF 803 (3): the ISO day, in the robot's zone, of each ground the
    frame carries that has a stamp (`telling.grounds`' `at`), first-seen
    order. `[]` on any failure. Never raises."""
    try:
        import datetime as dt
        from zoneinfo import ZoneInfo

        from mind.common import DEFAULT_TZ

        from mind import telling

        zone = ZoneInfo(DEFAULT_TZ)
        out: list[str] = []
        for g in telling.grounds(store, decision, now=at):
            if g.at is None:
                continue
            day = dt.datetime.fromtimestamp(float(g.at), zone).date().isoformat()
            if day not in out:
                out.append(day)
        return out
    except Exception:  # noqa: BLE001 - a line with no dated ground is not held to one
        log.warning("perform: the grounds' days could not be read", exc_info=True)
        return []


def _telling_of(store: Any, decision: Mapping[str, Any], *,
                at: float) -> tuple[list[str], str]:
    """BRIEF 728: `(ground lines, form)` for a decision (`mind.telling`).
    `([], "tell")` on any failure. Never raises."""
    try:
        from mind import telling

        found = telling.grounds(store, decision, now=at)
        return telling.ground_lines(found), telling.form_of(store, decision, now=at)
    except Exception:  # noqa: BLE001 - a frame with no grounds is still a frame
        log.warning("perform: the telling's grounds could not be read", exc_info=True)
        return [], "tell"


def _he_knows_of(store: Any, decision: Mapping[str, Any], *, at: float) -> list[str]:
    """BRIEF 921: the frame's lines on what he knows of the item
    (`mind.telling.he_knows_lines`), from the stamp the agenda's collect put
    on its row and the item's grounds. `[]` on any failure. Never raises."""
    try:
        from mind import telling

        row = telling.item_row(store, decision)
        if row is None:
            return []
        return telling.he_knows_lines(row.get(telling.HE_KNOWS_FIELD),
                                      origin=str(decision.get("origin") or ""),
                                      grounds=telling.all_grounds(store, decision, now=at))
    except Exception:  # noqa: BLE001 - a frame without it is the frame as it was
        log.warning("perform: what he knows could not be read", exc_info=True)
        return []


def _inferred_mark(store: Any, store_key: str) -> str:
    """BRIEF 654: `residents.inferred_mark`, or "". Never raises."""
    try:
        from mind import residents as mind_residents

        return mind_residents.inferred_mark(store, store_key)
    except Exception:  # noqa: BLE001 - an unread mark is no mark
        log.warning("perform: the want's mark could not be read", exc_info=True)
        return ""


def _want_of(store: Any, decision: Mapping[str, Any]) -> tuple[str, str, str]:
    """`(store_key, note, want)` for a decision. Never raises.

    **TASK 219 STEP 1's RESOLUTION, MOVED HERE UNCHANGED SO TASK 355 HAS ONE
    CALLER OF IT FOR EVERY RUNG.** The agenda item carries its producing
    faculty's exact store key (`agenda.Item.store_key`, through
    `to_candidate`'s meta and the decision) and never the realization text,
    because the text is the robot's own sentence and lives in the faculty's own
    row. `residents.note_for_key` is the one resolver; it lives beside the row's
    writer, is bounded there, and returns "" for every miss.

    `want` is `l4.want_text` over the same three values -- the selection the
    words frame quotes -- so a keyed item whose row did not resolve is `""` and
    never its key.
    """
    from .l4 import want_text

    store_key = str(decision.get("store_key") or "")
    note = ""
    if store_key:
        try:
            from mind import residents as mind_residents

            note = mind_residents.note_for_key(store, store_key)
        except Exception:  # noqa: BLE001 - an unresolved note is a refusal, not a crash
            log.warning("perform: the want's note could not be resolved", exc_info=True)
            note = ""
    want = want_text(subject=str(decision.get("subject") or ""), note=note,
                     store_key=store_key)
    return store_key, note, want


async def address_listener(answerer: Any, *, who: str | None,
                           present: Sequence[str] = ()) -> dict[str, Any]:
    """BRIEF 473: the addressing look, through the answerer's relay. Never raises.

    **BRIEF 474: THE ONE ENTRY** for every line the robot speaks with no turn
    of the listener's before it: `_words` here, and the mind loop's presence
    wakes (the arrival greeting, the stranger's name-ask) and its delivered
    proposal (`MindLoop.tick_presence`, `MindLoop.run_deliver`). Called after
    every refusal and BEFORE the line's run is asked for; settled by
    `address_settled` once the run is known.

    The person addressed is the decision's `who`; a decision naming nobody
    addresses the one person present when there is exactly one. Returns
    `{look, bearing_deg, claimed}`; `look: none` with no answerer, nobody to
    address, or no bearing of theirs ever stored.
    """
    out: dict[str, Any] = {"look": rows.ADDRESS_LOOK_NONE, "bearing_deg": None,
                           "claimed": False}
    person = who
    if not person:
        keys = [k for k in present if isinstance(k, str) and k]
        person = keys[0] if len(keys) == 1 else None
    if not person or answerer is None:
        return out
    try:
        #: BRIEF 521: the stored bearing is read on a worker thread and handed
        #: in; the claim stays on the loop with the relay. Live 2026-11-17
        #: `person_last_bearing` under `address` held the loop 801 ms.
        last_bearing = getattr(answerer, "last_bearing", None)
        if callable(last_bearing):
            seen = await asyncio.to_thread(last_bearing, person)
            got = answerer.address(person, seen=seen)
        else:
            got = answerer.address(person)
    except Exception:  # noqa: BLE001 - a look never costs the line
        log.warning("perform: the addressing look raised", exc_info=True)
        return out
    if not isinstance(got, Mapping):
        return out
    look = got.get("look")
    if look not in rows.ADDRESS_LOOKS:
        return out
    out["look"] = look
    out["bearing_deg"] = got.get("bearing_deg")
    out["claimed"] = look != rows.ADDRESS_LOOK_NONE
    return out


def address_settled(answerer: Any, look: Mapping[str, Any], run_id: Any) -> None:
    """BRIEF 474: the run a claimed line became. Never raises.

    A run id hands the claim to that run, whose speech end releases it
    (`Answerer.addressed`, which also releases at once when the edge has
    already landed); no run -- the engine did not admit the line -- releases
    it now. The speaking row's `CEILING_S` bounds a run that never speaks.
    """
    if answerer is None or not look.get("claimed"):
        return
    try:
        if run_id:
            answerer.addressed(run_id)
        else:
            answerer.unaddress()
    except Exception:  # noqa: BLE001 - a release never costs the line
        log.warning("perform: the addressing claim was not settled", exc_info=True)


def rows_act(*, rung: int, who: str | None, why: str, opening: str | None,
             delivered: bool, decision: Mapping[str, Any], run_id: Any,
             at: float, openness: str = "", want: str = "",
             look: str | None = None,
             look_bearing_deg: float | None = None,
             outcome: str | None = None,
             unspeakable: str | None = None) -> dict[str, Any]:
    """The `social.act` row for a spoken act, through `bid.act_row`.

    Built by the WRITER of every other act row rather than assembled here, so a
    remark's row has the same shape and the same key set as a glance's -- two
    spellings of one row is how a census ends up joining on a field one side does not
    write. `parts` is the words job's id, which is the join to its `social.l4` row;
    the row carries no sentence, because the words are the robot's own conversation
    and the `social` source's rule is kinds, times and counts.
    """
    from .bid import act_row, cause_of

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
        #: TASK 213: THE WANT'S LENGTH AND ITS SHELF, NEVER THE WANT. Read off the
        #: DECISION, which is the same object the frame was built from, so the row
        #: and the prompt cannot disagree about whether there was a want. 0 is a
        #: decision that carried no subject and is a reading; the key is on every
        #: act row because one that appears later is a parser surprise.
        subject_chars=len(str(decision.get("subject") or "")),
        origin=str(decision.get("origin") or ""),
        #: TASK 355: the want in words, as the frame quoted it.
        want=want,
        render=None,
        #: BRIEF 367 (1): the cause, as for every other act the gate allowed.
        cause=cause_of(decision),
        #: BRIEF 473: where the head was turned before the line, and to what.
        look=look, look_bearing_deg=look_bearing_deg,
        #: BRIEF 632: the bar was lowered for it (`mind.engagement`).
        engaged=float(decision.get("bar_factor") or 1.0) < 1.0,
        #: BRIEF 690 (1): what became of its words call, NAMED, and a dropped
        #: line's reason.
        outcome=outcome, unspeakable=unspeakable)


def _listener(who: str | None, present: Sequence[str]) -> str:
    """BRIEF 690 (5): the roster key of the person a line speaks to: the
    decision's `who`, else the one named person present, else ""."""
    if isinstance(who, str) and who:
        return who
    named = [key for key in present or () if str(key).startswith("id:")]
    return str(named[0]) if len(named) == 1 else ""


def _fire_intention(store: Any, decision: Mapping[str, Any], *,
                    at: float) -> Mapping[str, Any] | None:
    """TASK 315: stamp the raised intention's refractory. Never raises.

    **THE ID IS THE DECISION'S `subject` AND THAT IS NOT A COINCIDENCE.** An
    intention's agenda item carries `subject=row["id"]`
    (`intentions.agenda_items`) and the id is `slug(do)[:48]`
    (`intentions.intention_id`), so it is the one kind of subject that survives
    `agenda.as_row`'s own `slug(subject)[:48]` unchanged and can be looked up
    again here. `agenda_id` cannot serve: it is `origin:target:subject` and its
    own docstring says nothing ever parses it back apart.

    A miss returns None and costs the remark nothing -- but it also means the
    refractory was not stamped, so it is logged rather than swallowed: the one
    row shape that would miss is an intention whose id was overridden with
    something `slug` rewrites (`nightly_mint`'s `self-lived-<turn_id>`, whose
    own path is unreachable today because `lived_plans` has no engine).
    """
    ident = str(decision.get("subject") or "").strip()
    if not ident:
        return None
    try:
        from mind import intentions

        row = intentions.fired(store, ident, now=float(at),
                               note=str(decision.get("why") or "gate"))
    except Exception:  # noqa: BLE001 - a missing stamp never costs the act
        log.warning("perform: the intention's refractory could not be stamped",
                    exc_info=True)
        return None
    if row is None:
        log.warning("perform: no intention row answered to the raised subject")
    return row


def _intention_row(store: Any, decision: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 530: a copy of the intention row the raise is about to fire. Never raises."""
    ident = str(decision.get("subject") or "").strip()
    if not ident:
        return None
    try:
        import copy

        from mind import intentions

        for row in intentions.load(store).get("intentions") or ():
            if row.get("id") == ident:
                return copy.deepcopy(dict(row))
    except Exception:  # noqa: BLE001 - a missing copy costs only the restore
        log.warning("perform: the intention's row could not be read", exc_info=True)
    return None


def _unfire_intention(store: Any, prior: Mapping[str, Any], *, at: float,
                      why: str) -> None:
    """BRIEF 530: put a refused raise's intention back. Never raises."""
    try:
        from mind import intentions

        intentions.unfired(store, prior, now=float(at), why=why)
    except Exception:  # noqa: BLE001 - a failed restore never costs the act
        log.warning("perform: the refused intention could not be restored",
                    exc_info=True)


def _spent_intention(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 513: does the firing take the raised item with it
    (`intentions.spent_by_firing`)? Never raises."""
    if row is None:
        return False
    try:
        from mind import intentions

        return intentions.spent_by_firing(row)
    except Exception:  # noqa: BLE001 - the old test, if the faculty cannot answer
        return row.get("status") != "open"


def _close_intention(store: Any, decision: Mapping[str, Any], *,
                     run_id: str) -> Mapping[str, Any] | None:
    """BRIEF 445: name the spoken turn on the fired intention. Never raises."""
    ident = str(decision.get("subject") or "").strip()
    if not ident:
        return None
    try:
        from mind import intentions

        return intentions.closed_with(store, ident, turn=_spoken_turn_id(store, run_id),
                                      run_id=run_id)
    except Exception:  # noqa: BLE001 - a missing close never costs the act
        log.warning("perform: the intention's turn could not be recorded", exc_info=True)
        return None


def _spoken_turn_id(store: Any, run_id: str) -> int | None:
    """BRIEF 441: the id of the assistant turn this run wrote, or None. Never raises.

    The same read `deliver.await_terminal` makes for the run's text: the
    newest `role='assistant'` turn carrying the run's id.
    """
    if not run_id:
        return None
    try:
        rows = store.query("turns", where={"run_id": run_id, "role": "assistant"},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - an unnamed turn never costs the stamp
        log.warning("perform: the spoken turn could not be read", exc_info=True)
        return None
    turn = rows[0].get("id") if rows else None
    return int(turn) if isinstance(turn, int) and not isinstance(turn, bool) else None


def _told_once(decision: Mapping[str, Any]) -> bool:
    """BRIEF 730: is the decision's origin one told once (`reach.TOLD_ONCE`)?"""
    from mind import reach

    return str(decision.get("origin") or "") in reach.TOLD_ONCE


def _tell_produced(store: Any, decision: Mapping[str, Any], *, at: float) -> bool:
    """BRIEF 730: mark the producer's entry told and drop its item. Never raises."""
    from mind import reach

    marked = reach.told(store, str(decision.get("origin") or ""),
                        str(decision.get("store_key") or ""), now=float(at))
    if not marked:
        log.warning("perform: no %s entry answered to the told key", decision.get("origin"))
    _drop_item(store, decision)
    return marked


def _goal_of_store_key(key: object) -> str:
    """BRIEF 492: the goal a finding's agenda item names by its key, or ""."""
    from mind import goals

    return goals.goal_of_key(key)


def _tell_finding(store: Any, decision: Mapping[str, Any], *, at: float,
                  said: str = "", run_id: str = "") -> Mapping[str, Any] | None:
    """BRIEF 499: the finding the decision named was spoken: `goals.told`
    marks it told, then its item is dropped (`_drop_item`). Never raises."""
    from mind import goals

    try:
        row = goals.told(store, decision.get("store_key"), now=float(at),
                         said=str(said or ""),
                         turn=_spoken_turn_id(store, str(run_id or "")),
                         agenda_id=_agenda_ref(str(decision.get("agenda_id") or "")))
    except Exception:  # noqa: BLE001 - a missing mark never costs the act
        log.warning("perform: the finding could not be marked told", exc_info=True)
        row = None
    if row is None:
        log.warning("perform: no finding answered to the told key")
    _drop_item(store, decision)
    return row


def _stamp_goal_raise(store: Any, decision: Mapping[str, Any], *,
                      at: float, said: str = "",
                      run_id: str = "") -> Mapping[str, Any] | None:
    """TASK 324: stamp the raised goal's three-day timing window. Never raises.

    **THE ID IS THE DECISION'S `subject`, FOR 315's REASON EXACTLY.** A goal's
    agenda item carries `subject=<goal id>` (`goals.agenda_items`) and a goal id
    is already `slug(title)[:48]` (`goals.goal_id`), so it is one of the two
    kinds of subject that survive `agenda.as_row`'s own `slug(subject)[:48]`
    unchanged and can be looked up again here. `agenda_id` cannot serve: it is
    `origin:target:subject` and its own docstring says nothing ever parses it
    back apart.

    BRIEF 441: `said` (the sentence spoken) and the spoken turn's id, read off
    `run_id`, go to `goals.raised`, which appends the raise to the goal's log.

    A miss returns None and costs the remark nothing -- and is logged rather
    than swallowed, because an unstamped raise means the anti-nag window did not
    close and the same goal is offerable at the next `collect`.
    """
    from mind import goals

    #: BRIEF 492: a finding's item names its goal by its `store_key`.
    ident = (goals.goal_of_key(decision.get("store_key"))
             or str(decision.get("subject") or "")).strip()
    if not ident:
        return None
    try:
        row = goals.raised(store, ident, now=float(at),
                           note=str(decision.get("why") or "gate"),
                           said=str(said or ""),
                           turn=_spoken_turn_id(store, str(run_id or "")))
    except Exception:  # noqa: BLE001 - a missing stamp never costs the act
        log.warning("perform: the goal's proactive window could not be stamped",
                    exc_info=True)
        return None
    if row is None:
        log.warning("perform: no goal row answered to the raised subject")
    return row


def _ritual_of(store: Any, decision: Mapping[str, Any]) -> str:
    """BRIEF 392: the ritual id the raised item is FOR, or "". Never raises.

    The agenda row's own `ritual_id` (written since 392); for a row written
    before it, the ritual whose slugged id is the item's subject -- which is
    how `as_row` stored it, `slug(row["id"])`, inside rituals' own vocabulary.
    """
    try:
        from mind.common import slug

        from mind import agenda as mind_agenda
        from mind import rituals as mind_rituals

        agenda_id = str(decision.get("agenda_id") or "")
        if agenda_id:
            for row in mind_agenda.load(store).get("items") or ():
                if str(row.get("id")) == agenda_id and row.get("ritual_id"):
                    return str(row["ritual_id"])
        subject = slug(decision.get("subject") or "")
        for row in mind_rituals.load(store).get("rituals") or ():
            if subject and slug(row.get("id") or "") == subject:
                return str(row.get("id"))
    except Exception:  # noqa: BLE001 - an unresolved item is a refusal, not a crash
        log.warning("perform: the raised item's ritual could not be read", exc_info=True)
    return ""


def _record_names(store: Any, present: Sequence[str]) -> list[str]:
    """The present roster keys as `mind.people` record keys, through the one join."""
    names: list[str] = []
    try:
        from mind import people as mind_people
    except Exception:  # noqa: BLE001
        return names
    for key in present or ():
        if not isinstance(key, str) or not key:
            continue
        try:
            name = mind_people.record_key_for(store, key)
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            name = None
        if name and name not in names:
            names.append(name)
    return names


def _claim_ritual(store: Any, *, present: Sequence[str],
                  at: float, ritual_id: str | None = None) -> Mapping[str, Any] | None:
    """TASK 316: claim the raised beat, or None. Never raises.

    **THE TWO PERSON VOCABULARIES MEET AT `people.record_key_for` AND NOWHERE
    ELSE** (`mind/people.py:310`). `present` is the social layer's roster keys,
    which is what the scene carries; `rituals.claim` does `person = slug(name)`
    over what it is handed and its own rows say `"person": "ryan"`. The mapping
    is the `entities` table: `key.split(":", 1)[1]` is NOT it, because the key
    carries the label as WRITTEN (`id:Ryan`) and a slug is lowercased with its
    punctuation stripped -- the invented join this repo has paid for twice.

    An `anon:` or `tr:` key, a key with no row and a row with no label all
    resolve to None and are left out: a stranger has no name, and a beat about a
    named person must not be claimed for one.

    **THE CALL HAPPENS EVEN WITH NOTHING RESOLVED**, which is deliberate rather
    than an oversight: `claim` is the only site that runs `reconcile` (which
    starves a claim whose honour never came) and the heartbeat, and both are
    worth doing on a raise that then claims nothing. It returns None on an empty
    roster by construction -- its selection loop is over `present`.
    """
    names: list[str] = []
    try:
        from mind import people as mind_people
        from mind import rituals
    except Exception:  # noqa: BLE001 - an unbuilt faculty is a refusal, not a crash
        log.warning("perform: the rituals faculty could not be reached", exc_info=True)
        return None
    for key in present or ():
        if not isinstance(key, str) or not key:
            continue
        try:
            name = mind_people.record_key_for(store, key)
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("perform: the roster key %s did not resolve", key, exc_info=True)
            name = None
        if name and name not in names:
            names.append(name)
    try:
        return rituals.claim(store, now=float(at), present=names, ritual_id=ritual_id)
    except Exception:  # noqa: BLE001 - a failed claim is a refusal, not a crash
        log.warning("perform: the beat could not be claimed", exc_info=True)
        return None


def _honor_ritual(store: Any, ritual: Mapping[str, Any], *, spoken: str,
                  was_silent: bool, at: float) -> None:
    """TASK 316: settle the claimed beat. Never raises, and called exactly once.

    `fire_id` is the claim's own stamp and `honor` is a no-op against any other,
    so an honour that arrives for a beat `reconcile` already reverted changes
    nothing -- which is why this site does not re-read the row first.
    """
    fire_id = str((ritual or {}).get("fire_id") or "")
    if not fire_id:
        log.warning("perform: a claimed beat carried no fire_id to honour")
        return
    try:
        from mind import rituals

        rituals.honor(store, fire_id, now=float(at), spoken=str(spoken or ""),
                      was_silent=bool(was_silent))
    except Exception:  # noqa: BLE001 - a missing honour never costs the act
        log.warning("perform: the claimed beat's honour was not written", exc_info=True)


def _drop_item(store: Any, decision: Mapping[str, Any]) -> bool:
    """TASK 315: take the raised item off the agenda. Never raises.

    Only for a want whose faculty has closed its own row -- today that is a
    `once` intention that has fired, a claimed beat, and (BRIEF 499) a
    finding told. `agenda.drop`'s docstring carries the reason the agenda
    needed a retraction at all; this is its one caller.
    """
    ident = str(decision.get("agenda_id") or "")
    if not ident:
        return False
    from mind import agenda

    try:
        state = agenda.load(store)
        if not agenda.drop(state, ident):
            return False
        return bool(agenda.save(store, state))
    except Exception:  # noqa: BLE001 - a stale item never costs the act
        log.warning("perform: the spent item could not be retracted", exc_info=True)
        return False


#: BRIEF 774 (step 3): with the reading `unknown`, the activities that still
#: read as busy, and how the busy ground words each.
BUSY_ACTIVITIES: dict[str, str] = {
    "desk": "he was busy at his desk",
    "eating": "he was busy eating",
    "talking": "he was busy talking",
}
#: With the reading `occupied` and no such activity.
BUSY_OCCUPIED = "he was occupied"


def _seen_ago(age: float) -> str:
    minutes = int(max(0.0, age) // 60)
    if minutes < 1:
        return "just now"
    return "a minute ago" if minutes == 1 else f"{minutes} minutes ago"


def busy_ground(gists: Sequence[Mapping[str, Any]], *, now: float) -> str:
    """BRIEF 774 (step 3): ONE GROUND, in `telling.STANDING_WORDS`' seen form:
    the camera's account that he looks busy with his activity, and how old.
    "" unless the reading (`moment.interruptible_reading`, the two newest
    gists) is `occupied`, or is `unknown` with the newest gist's confirmed
    activity one of `BUSY_ACTIVITIES` and that gist inside the reading's age
    bound. Pure."""
    from mind import telling

    from ..context.blocks import GIST_MAX_AGE_S, as_epoch
    from . import moment as moment_mod

    newer = gists[0] if len(gists) > 0 else None
    older = gists[1] if len(gists) > 1 else None
    reading = moment_mod.interruptible_reading(newer, older, now=float(now))
    if reading == rows.INTERRUPTIBLE_FREE or not isinstance(newer, Mapping):
        return ""
    seen = as_epoch(newer.get("ts"))
    if seen is None or not 0.0 <= float(now) - seen <= GIST_MAX_AGE_S:
        return ""
    activity = str(newer.get("activity_confirmed") or "")
    what = BUSY_ACTIVITIES.get(activity, "")
    if reading == rows.INTERRUPTIBLE_OCCUPIED:
        what = what or BUSY_OCCUPIED
    if not what:
        return ""
    return f"{telling.STANDING_WORDS[telling.SEEN]}: {what} ({_seen_ago(float(now) - seen)})"


def _arm_first(store: Any, decision: Mapping[str, Any], *, at: float,
               session_id: str = "", run_id: str = "") -> bool:
    """BRIEF 774 (step 3): a check line was heard and the want kept: ONE
    response check on the item's topic (`cooling.note_raise(first=True)`),
    so no reply, a no or "not now" inside its window cools the topic as an
    unanswered line does (`cooling.settle`). Nothing is marked raised and no
    day is spent. Never raises."""
    ident = str(decision.get("agenda_id") or "")
    if not ident:
        return False
    from mind import agenda, cooling

    try:
        state = agenda.load(store)
        row = next((r for r in (state.get("items") or ())
                    if str(r.get("id")) == ident), None)
        item = agenda.from_row(row) if isinstance(row, Mapping) else None
        if item is None or item.obligation:
            return False
        cooling.note_raise(store, state, key=agenda.key_for(item), ident=ident,
                           origin=str(item.origin or ""),
                           session_id=str(session_id or ""), now=float(at),
                           run_id=str(run_id or ""), first=True)
        return bool(agenda.save(store, state))
    except Exception:  # noqa: BLE001 - an unarmed check leaves the want warm
        log.warning("perform: the check line's response check was not armed",
                    exc_info=True)
        return False


def _mark_raised(store: Any, decision: Mapping[str, Any], *, at: float,
                 session_id: str = "", arm_check: bool = True,
                 invited: bool = False, run_id: str = "") -> bool:
    """Spend the agenda item's day and record the raise. Never raises.

    Returns whether the state write took, so a caller could branch on it; today
    nobody does, and a failure costs the guard one day rather than the remark.

    **THE ROW IS WRITTEN ONLY AFTER THE SAVE**, the same bargain `Decider._drop`
    strikes: a raise that failed to persist must not leave a record claiming it
    happened, because the next reader would see a guard that fired and a map
    that is empty and have no way to tell which is lying.
    """
    ident = str(decision.get("agenda_id") or "")
    if not ident:
        #: Only an agenda item HAS a day to spend. A curiosity or rhythm
        #: candidate carries no agenda id and no row to mark, and inventing one
        #: here would put a key in the habituation map that no faculty owns.
        return False
    from mind import agenda, cooling

    try:
        state = agenda.load(store)
        #: BRIEF 368: a row with no family yet is keyed on this first touch,
        #: so the mark below spends the FAMILY's day as well as the item's.
        agenda.stamp_families(store, state)
        agenda.mark_raised(state, ident, now=float(at))
        #: BRIEF 641 (2): an invited reply's raise, in the same save, so the
        #: next invitation offers the next item (`agenda.invited_pick`).
        if invited:
            agenda.mark_invited(state, ident, now=float(at))
        #: **TASK 310 step 3: THE RAISE ARMS ONE RESPONSE CHECK.**
        #:
        #: Here and nowhere else, because this is the one site that knows the
        #: robot actually SAID it -- the same `spoke` gate the same-day mark is
        #: under, for the same reason (a remark admitted and then answered
        #: `STAY_SILENT` raised nothing and must cool nothing).
        #:
        #: The topic key comes off the item's own row rather than being
        #: re-derived here: `agenda.key_for` is the one speller of it and
        #: `perform` has no business resolving a curiosity row a second time
        #: (219's rule, and `store_key`/`note` already came down the same way).
        #: An obligation arms no check -- `agenda.cooling_factor` would ignore
        #: the result anyway, and a pending check nothing can act on is a row
        #: that reads as a watch and is not one.
        row = next((r for r in (state.get("items") or ())
                    if str(r.get("id")) == ident), None)
        item = agenda.from_row(row) if isinstance(row, Mapping) else None
        #: TASK 355: `arm_check=False` is the conversation's TAKE-UP of a
        #: wordless bid (`last_bid.take_up_run`). His turn IS the answer, so a
        #: response check armed after it would cool a topic he just engaged with.
        if arm_check and item is not None and not item.obligation:
            #: BRIEF 368: A RAISE IN WORDS stamps its family; the check this
            #: arms carries the family, so silence steps it (1, 2, 4, 8, 14
            #: days) and a reply takes it up (14 days).
            family = agenda.family_of_row(state, ident)
            if family:
                agenda.note_family_raise(state, family, now=float(at))
            cooling.note_raise(store, state, key=agenda.key_for(item), ident=ident,
                               origin=str(item.origin or ""),
                               session_id=str(session_id or ""), now=float(at),
                               family=family,
                               #: BRIEF 440: the curiosity this raise names by
                               #: its key, so his reply can close it.
                               curiosity=agenda.met_curiosity(item),
                               #: BRIEF 725 (C2): the line's run, whose booking
                               #: says what it actually asked.
                               run_id=str(run_id or ""),
                               #: BRIEF 441: the goal this raise names by its
                               #: id, so his reply reaches its log.
                               goal=((_goal_of_store_key(item.store_key)
                                      or str(item.subject or ""))
                                     if str(item.origin or "") == GOAL_ORIGIN else ""))
        saved = bool(agenda.save(store, state))
        #: BRIEF 725 (C3): THE FRAME, by id: the row this raise put to the line,
        #: so the judgement on his next turn checks the line asked it.
        if saved and run_id and item is not None:
            from mind import voiced

            voiced.note_frame(store, str(run_id), [agenda.met_curiosity(item)],
                              origin=voiced.ORIGIN_RAISE, now=float(at))
        if saved:
            agenda.log_lifecycle(store, agenda.EVENT_RAISED, ident=ident,
                                 origin=str(decision.get("origin") or ""),
                                 now=float(at),
                                 #: BRIEF 369 (5): a topic's raise names its topic.
                                 topic=agenda.topic_of(item))
        #: BRIEF 454 -> 472 -> 477: the reach-out line is NOT counted here.
        #: `_words` counts it before the words run (and refuses nothing), so a
        #: raise is counted once whatever its origin, and a take-up
        #: (`arm_check=False`, his turn) never reaches that spend.
        return saved
    except Exception:  # noqa: BLE001 - the guard never costs the remark
        log.warning("perform: the raised item could not be marked", exc_info=True)
        return False


def invited_raise(store: Any, item: Mapping[str, Any], *, at: float, said: str = "",
                  session_id: str = "", run_id: str = "") -> bool:
    """BRIEF 641 (2): he asked what is on its mind and the reply told him the
    agenda's item: THE SAME QUEUE. The raise is `_mark_raised`'s, under origin
    `invited` (`agenda.INVITED_ORIGIN`): the item's raise pressure (the decider
    does not bring it to him again unprompted), its family's raise, 310's
    response check (his reply, or none, cools it as any raise does), the
    `agenda.raised` row; then 367's spend of a curiosity it is drawn from and,
    for a goal's finding, 499's told-once. For a worker thread. Never raises."""
    from mind import agenda

    ident = str(item.get("id") or "")
    if not ident:
        return False
    decision = {"agenda_id": ident, "origin": agenda.INVITED_ORIGIN,
                "store_key": str(item.get("store_key") or "")}
    try:
        raised = _mark_raised(store, decision, at=float(at), session_id=session_id,
                              invited=True, run_id=run_id)
        _habituate(store, decision, at=float(at))
        if str(item.get("origin") or "") == GOAL_ORIGIN and \
                _goal_of_store_key(decision["store_key"]):
            _tell_finding(store, decision, at=float(at), said=said, run_id=run_id)
        return raised
    except Exception:  # noqa: BLE001 - a bookkeeping row never costs the reply
        log.warning("perform: the invited raise was not recorded", exc_info=True)
        return False


def taken_up_raise(store: Any, key: str, text: str = "", *, at: float, said: str = "",
                   session_id: str = "", run_id: str = "") -> bool:
    """BRIEF 633 (1): a lively reply went on to an item on its mind (`key`, the
    On-my-mind section's: a `curiosity.*` row or a preoccupation's). THE SAME
    QUEUE AS 641: the agenda item standing on it (its `store_key`, or its id)
    is raised under origin `taken_up` (`_mark_raised`: its day, its family,
    310's response check, the `agenda.raised` row) and 367's spend of the
    curiosity follows; a question with no agenda item is spent as asked
    (`_habituate`). A key that is neither raises nothing. For a worker thread.
    Never raises."""
    from mind import agenda

    ident = str(key or "")
    if not ident:
        return False
    try:
        state = agenda.load(store)
        row = next((r for r in (state.get("items") or ())
                    if ident in (str(r.get("store_key") or ""), str(r.get("id") or ""))
                    and not r.get(agenda.SUPERSEDED_FIELD)), None)
        if row is None:
            return _habituate(store, {"store_key": ident}, at=float(at))
        decision = {"agenda_id": str(row.get("id") or ""), "origin": agenda.TAKEN_UP_ORIGIN,
                    "store_key": str(row.get("store_key") or "")}
        raised = _mark_raised(store, decision, at=float(at), session_id=session_id,
                              run_id=run_id)
        _habituate(store, decision, at=float(at))
        if str(row.get("origin") or "") == GOAL_ORIGIN and \
                _goal_of_store_key(decision["store_key"]):
            _tell_finding(store, decision, at=float(at), said=said, run_id=run_id)
        return raised
    except Exception:  # noqa: BLE001 - a bookkeeping row never costs the reply
        log.warning("perform: the taken-up raise was not recorded", exc_info=True)
        return False


def _agenda_ref(ident: str) -> str:
    """The agenda id's ref (`candidates.ref_for`), "" when unhashable: the key a
    reach-out line is stamped with and answered by (`last_bid.take_up_run`)."""
    try:
        from mind.candidates import ref_for

        return str(ref_for(ident) or "")
    except Exception:  # noqa: BLE001 - a missing ref never costs the line
        return ""


def _release(store: Any, reach: Any, *, at: float) -> None:
    """BRIEF 472 -> 477: give back a reach-out line that was not spoken."""
    if reach is None:
        return
    from mind import reach_out

    reach_out.release(store, reach, now=float(at))


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


__all__ = ["GOAL_ORIGIN", "INTENTION_ORIGIN", "REFUSALS", "RITUAL_ORIGIN", "WRITER",
           "address_listener", "address_settled", "invited_raise", "perform", "rows_act",
           "taken_up_raise"]
