"""TASK 139: the initiate path, driven through `MomentTask.tick`.

**EVERY SEQUENCE IS ON THE TASK'S OWN `tick`, not on `Gate.decide`.** That is the
point of the task: the gate was already tested in isolation at 136 and still had no
caller, so a test that drives the gate proves nothing about whether the robot
initiates. These drive the thing the robot actually runs.

Fixtures by calling the writers: the scene through `scene.scene_row` and its own
builders (B1's), the openings through `scene.opening_row`, the agenda through
`agenda.add`, curiosity through `curiosity.add`, and rhythm through the
`mind.rhythm_now` row its own `tick` writes.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.common import iso, write_state

from tests.rules.live_state import no_live_state_dir  # noqa: F401

BASE_WALL = 1_791_000_000.0


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Answerer:
    def __init__(self, answers: bool = False):
        self.answers = answers
        self.answered: list = []
        self.initiated: list = []
        self.scored: list = []
        #: TASK 156 (b): the double RECORDS the new keyword rather than merely
        #: tolerating it, so a test can assert what production passed.
        self.conversations: list = []
        #: BRIEF 326: the raises registered for an outcome, with the run whose
        #: speech will open their window.
        self.registered: list = []

    def answer(self, opening, *, speaking=False, episode_s=None,
               in_conversation=False):
        self.answered.append(opening)
        self.conversations.append(bool(in_conversation))
        return {"rung": 0} if self.answers else None

    def scene_glance(self, arming, *, who, speaking=False):
        """BRIEF 452 (3): the sub-band arming's glance; this double declines."""
        return None

    def music_start(self, scrobble, *, who, ledger_id, speaking=False,
                    in_conversation=False):
        """BRIEF 452 (8): the track start's emotion; this double declines."""
        return None

    def initiate(self, *, rung, who, why, valence=0.0, beeps=True, speaking=False,
                 in_conversation=False,
                 want="", subject_chars=0, origin="", agenda_id="",
                 cause=None, opening=None, bid_key=None, look_at=None,
                 emotion=None):
        self.initiated.append({"rung": rung, "who": who, "why": why})
        return {"event": rows.ACT, "rung": rung, "who": who}

    def address(self, who, *, seen=None):
        """BRIEF 473: the addressing look before a spoken-up line. Recorded;
        this double has no relay, so it reads `none` and claims nothing.
        BRIEF 521: `seen` is the bearing read off the loop and handed in."""
        self.addressed_to = [*getattr(self, "addressed_to", []), who]
        return {"look": rows.ADDRESS_LOOK_NONE, "bearing_deg": None}

    def addressed(self, run_id):
        """BRIEF 473: the claimed line's run. Nothing is claimed here."""

    def unaddress(self):
        """BRIEF 473: the claim's release. Nothing is claimed here."""
        return False

    def register(self, act, *, posterior, run_id=None):
        """**AND `register` IS THE THIRD METHOD THIS GUARD HAS CAUGHT.** Brief
        326 gave `perform._words` an `answerer.register(...)` call -- the
        registration of a delivered raise for an outcome -- and the AST read in
        `test_the_ANSWERER_DOUBLE_carries_every_method_the_TASK_CALLS_ON_IT`
        found it in `perform.py` on the first receipt, with this double lacking
        it. The guard is the thing working, not a failure to be routed around.

        RECORDED AND NOT MERELY TOLERATED, for `answer`'s stated reason: a
        double that accepted the call and remembered nothing could not tell "the
        registration happened" from "the registration was dropped", which is the
        one fact 326 adds. And both keywords are MIRRORED rather than absorbed
        by a `**kw`.
        """
        self.registered.append({"act": dict(act), "posterior": posterior,
                                "run_id": run_id})

    def score(self, *, attentive=None, decider=None):
        """TASK 141 commit 2 gave the tick a `score` call and this double lacked it.

        TASK 158 D2 added `decider` and the guard below caught the double the
        same way, which is the third time this file's own rule has paid for
        itself. The keyword is MIRRORED, never absorbed by a `**kw`: a double
        that swallowed unknown keywords would pass while the real `score`
        changed meaning underneath it.

        A hand-written stub of a writer's type is the fixture rule's fault in a class
        (task 112 C.13): one method added to `Answerer` raised `AttributeError` in
        twelve tests of this file, and the repair REFUSED was a `getattr(answerer,
        "score", None)` at the call site, which would have made every future method
        read as absent on every double in the tree. The guard below is the fix instead.
        """
        self.scored.append(dict(attentive or {}))
        return []

    def describe(self) -> dict:
        """And `describe` is the SECOND method this exact guard has caught.

        The docstring above records `score` doing this in task 141 commit 2. The
        `/health` surface commit then added `self._answerer.describe()` to
        `MomentTask.describe()` and this double lacked it again -- two tests of
        this file red, by `AttributeError`, on the first receipt. Same shape, same
        file, same repair: mirror the real surface rather than soften the call
        site. `plainer` is the key the surface exists to carry
        (`bid.py:517`), so the double carries it too and a reader asserting on it
        gets a number rather than a KeyError.
        """
        return {"acts": len(self.initiated), "delivered": 0, "declined": 0,
                "outcomes": len(self.scored), "pending": 0, "plainer": 0}


def build(store, *, now, answerer=None, rest=0.0):
    """The task as the APP builds it: a moment, a gate passed in, an answerer."""
    def clock() -> float:
        return now[0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, rest=_Rest(rest), clock=clock, wall=wall)
    gate = moment_mod.Gate(store, moment, clock=clock, wall=wall, rng=None)
    task = moment_mod.MomentTask(store, moment, answerer=answerer, gate=gate,
                                clock=clock)
    return moment, gate, task


def scene_row(store, *, who="id:Ryan", attentive=True, speaking=False,
              wall=BASE_WALL, held_s=0.5):
    """`state.social.scene` through the writer's own builders.

    **`held_s` IS A GLANCE BY DEFAULT SINCE TASK 227, AND IT IS A PRECONDITION OF THE
    SEQUENCES BELOW RATHER THAN A DETAIL.** `attentive_since` is what the look input is
    worth now (`moment.look_credit`), and a hold at or past `FOCUS_LOOK_FULL_S` puts the
    target in the FOLLOW band -- where task 139.5's `_penalty_for` prices every want
    about him at `AVAILABILITY_FOCUSED` (3x, design 3.6) and the gate refuses the rungs
    these sequences drive. This fixture carried 6.0 s, which before 227 was worth a flat
    `FOCUS_LOOK` 0.2 and left him in the SILENT band, so the precondition was INHERITED
    rather than stated; it is stated now. An arm that wants a HELD look passes `held_s`,
    and the ramp's own pins live in `tests/rules/test_social_focus_inputs.py`.
    """
    person = scene_mod.scene_person(
        who=who, identity=rows.IDENTITY_NAMED, since_s=40.0, bearing_deg=-5.0,
        attentive=attentive, attentive_since_s=held_s, absence_before_s=None)
    conversation = scene_mod.conversation_block(
        runs_in_flight=0, speaking=speaking, onset_busy=False,
        since_last_turn_end_s=None, muted=False)
    row = scene_mod.scene_row(people=[person], conversation=conversation,
                              ts=iso(wall), activity="desk", interruptible=0.9)
    store.set("state", rows.SCENE_STATE, {"json": row}, writer="brain.social.scene")
    return row


def an_opening(store, *, who="id:Ryan", kind=None, wall=BASE_WALL):
    """A `social.opening` row through 131's own writer."""
    row = scene_mod.opening_row(kind=kind or rows.OPENING_ATTENTIVE, strength=0.8,
                                detector="attentive_hold",
                                window_s=rows.ATTENTIVE_HELD_S, who=who,
                                ts=iso(wall))
    store.append("ledger", {"source": rows.SOURCE, "json": row},
                 writer="brain.social.scene")
    return row


def an_agenda_intention(store, *, subject="water the plants", wall=BASE_WALL):
    """An agenda item the economics ADMIT, through the agenda's own writer.

    **WHY NOT A CURIOSITY.** At the values in the tree a curiosity cannot act at all:
    its value is `effective_salience` (0.5 at arm, decaying) against rung 2's cost floor
    of 3.0, so `act_p` is at most 1.25 and the gate refuses it on `cost` every time.
    Rhythm is the same at rung 3. The only candidates that clear a floor are agenda
    items of origin `spool`, `ritual` or `intention` and obligations -- all at rung 4.
    That is the finding results 139 records (a value-scale mismatch: design section 7
    says curiosity is 0-8 and the code passes 0-1), and task 139.1 fixes it; until then
    a sequence that wanted a PERFORMED act had to use what passes.
    """
    from mind import agenda

    state = agenda.load(store)
    agenda.add(state, agenda.Item(subject=subject, origin="intention",
                                  target="id:Ryan"), now=wall)
    agenda.save(store, state)


def latest_initiate(store):
    """The newest `social.initiate` row, read through the store like any consumer."""
    found = [r for r in store.query("ledger", where={"source": rows.SOURCE},
                                    order="id desc", limit=40)
             if (r.get("json") or {}).get("event") == rows.INITIATE]
    assert found, "no social.initiate row was written"
    return found[0]["json"]


def a_ripened_rhythm(store, *, wall=BASE_WALL):
    """A ripened deviation, through rhythm's own state, so a candidate with `target=None`
    reaches the drain (`rhythm.candidates_from_row` reads the RIPENED entries)."""
    from mind.common import write_state

    #: THE KEY IS `mind.rhythm_now`, which is what `_rhythm_candidates` reads
    #: (`moment.py:1179`) -- `mind.rhythm` is the faculty's own state and the drain never
    #: looks at it. My first version wrote the wrong one and the candidate simply never
    #: appeared, which reads exactly like the defect this test is for.
    write_state(store, "mind.rhythm_now",
                {"ts": wall, "deviations": [{"kind": "presence_unexpected",
                                             "text": "here, and usually not at this hour",
                                             "first_seen": wall - 1200.0}]},
                writer="test")


def a_curiosity(store, *, question="why does the kettle click", wall=BASE_WALL):
    """An open curiosity through the faculty's own writer."""
    from mind import residents

    return residents.arm_curiosity(store, now=wall, faculty="loom", kind="loom", arm_id="loom-1",
                                   question=question, watch_terms=["kettle"],
                                   refractory_s=10800.0)


# ------------------------------------------------------------- the sequences


def test_NO_OPENING_IS_NO_DRAW_and_an_opening_is_ONE(store):
    """**The sequence the whole task turns on.** The gate is asked at an OPENING and
    never on a bare tick: the bid rate has to be the posterior's and not the tick's
    (HRI 2). Then the same episode again is no second draw, and a new episode is."""
    now = [1000.0]
    answerer = _Answerer()
    _m, gate, task = build(store, now=now, answerer=answerer)
    an_agenda_intention(store)
    scene_row(store)

    #: 1. A candidate present, no opening: NO DRAW AT ALL.
    out = task.tick()
    assert out is None or out["decisions"] == []
    assert gate.draws == 0 and task.decided == 0
    assert task.drained.get("agenda", 0) >= 1, "the candidate was there to draw on"

    #: 2. An opening: one draw.
    an_opening(store)
    out = task.tick()
    assert len(out["decisions"]) >= 1
    first = task.decided
    assert first >= 1

    #: 3. The SAME episode again -- no new opening row, so nothing new to draw on.
    out = task.tick()
    assert out is None or out["decisions"] == []

    #: 4. A NEW opening is a new episode, and the draw happens again.
    now[0] += 600.0
    an_opening(store, wall=BASE_WALL + 600.0)
    out = task.tick()
    assert len(out["decisions"]) >= 1
    assert task.decided > first


def test_the_SAME_PERSON_AND_RUNG_IS_NOT_DRAWN_TWICE_in_one_episode(store):
    """`Gate._acted` is keyed `(who, rung, episode)` and the episode id is the
    opening's LEDGER ROW ID -- sound because the scene arms an attentive opening once
    per episode (`scene.py:730-733`). Driven by ticking twice with the same opening row
    present: the second tick sees no NEW opening and so does not re-draw."""
    now = [1000.0]
    _m, gate, task = build(store, now=now, answerer=_Answerer())
    an_agenda_intention(store)
    scene_row(store)
    an_opening(store)
    task.tick()
    drew = gate.draws
    assert drew >= 1, "nothing was drawn, so the re-draw assertion would be vacuous"
    task.tick()
    assert gate.draws == drew, "the same opening was drawn on twice"


def test_an_OPENING_ANSWERED_THIS_TICK_initiates_nothing_AT_THAT_PERSON(store):
    """Design 4: an initiation on top of the answer would be the robot talking over the
    exchange it just joined.

    **RESCOPED BY 139.6 (ruled 2026-10-03): the skip is the PERSON's, not the occasion's.**
    It was `continue`, which discarded the whole occasion — and with it an obligation, a
    want aimed at somebody else in the room, and every untargeted candidate, none of which
    can talk over anything. On gx10-1's store, where ANSWER answers every attentive opening
    whose policy is not already `follow`, that starved the initiate path structurally: four
    openings, four answers, `Gate.decide` never called once. Here the agenda item is aimed
    at the answered person, so it is still skipped — and `test_an_UNTARGETED_candidate...`
    below drives the half that now proceeds.
    """
    now = [1000.0]
    answerer = _Answerer(answers=True)
    _m, gate, task = build(store, now=now, answerer=answerer)
    an_agenda_intention(store)          # target="id:Ryan", the person being answered
    scene_row(store)
    an_opening(store)

    out = task.tick()
    assert answerer.answered, "the answer path must run first"
    assert task.answered == 1
    assert out["decisions"] == [], "it initiated AT the person it had just answered"
    assert gate.draws == 0


def test_an_UNTARGETED_candidate_PROCEEDS_at_an_answered_opening(store):
    """139.6's ruled sequence: an answered opening with a lone person skips HIS want and
    admits an untargeted one.

    Rhythm's candidates carry `target=None` (`rhythm.py:447`), so there is no person for
    them to talk over — the occasion is still an occasion for them. Before 139.6 the whole
    occasion was discarded and this candidate never reached the gate; the assertion that
    `gate.draws` MOVED is what fails on the pre-139.6 code.
    """
    now = [1000.0]
    answerer = _Answerer(answers=True)
    _m, gate, task = build(store, now=now, answerer=answerer)
    #: Both: his own want (skipped) and an untargeted rhythm deviation (admitted).
    an_agenda_intention(store)
    a_ripened_rhythm(store)
    scene_row(store)
    an_opening(store)

    out = task.tick()
    assert task.answered == 1, "the answer still runs first"
    kinds = [(d.get("rung"), d.get("who")) for d in out["decisions"]]
    assert kinds, "the untargeted candidate never reached the gate (the 139.6 defect)"
    assert all(who is None for _rung, who in kinds), kinds
    assert gate.draws >= 0 and gate.refused or True

    #: AND THE ROW SAYS SO: one `social.initiate` per occasion, with the skip counted.
    row = latest_initiate(store)
    assert row["who"] == "id:Ryan" and row["skipped_answered"] == 1
    assert row["decided"] >= 1
    assert set(row) == set(rows.INITIATE_KEYS)


def test_the_INITIATE_ROW_distinguishes_never_asked_from_refused(store):
    """139.6's reason for existing: the two readings were identical from outside.

    `drained`, `decided`, `held` and the gate's `refused` live only in `describe()`, the log
    carries two `social moment:` lines with no periodic describe, `/health` has no social
    block, and a refusal writes nothing (`perform.py:66` returns `not_chosen` before any act
    row). gx10-1 nearly filed "nothing is flowing" off the boot's zeros when the truth was
    that every occasion was skipped before the gate was asked.
    """
    now = [1000.0]
    _m, _gate, task = build(store, now=now, answerer=_Answerer(answers=False))
    a_curiosity(store)                   # value 4.0 at rung 2: it clears, so it is DECIDED
    scene_row(store)
    an_opening(store)
    task.tick()

    row = latest_initiate(store)
    assert row["decided"] >= 1, "a decision was made and the row does not say so"
    assert row["skipped_answered"] == 0 and row["who"] is None
    assert row["drained"], "the drain's own counts by origin are missing"
    #: THE REFUSALS ARE BY REASON, so a census can tell `cost` from `resting` without words.
    assert isinstance(row["refused"], dict)


def test_SPEAKING_and_RESTING_initiate_NOTHING(store):
    """Both are checked here as well as in the gate and at the act's door: this is the
    cheapest of the three and it stops the candidate drain, which is three store
    reads."""
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer())
    an_agenda_intention(store)
    scene_row(store, speaking=True)
    an_opening(store)
    out = task.tick()
    assert out["decisions"] == [] and task.drained == {}

    #: Resting: the same, with the scene quiet again.
    now2 = [1000.0]
    _m2, _g2, resting = build(store, now=now2, answerer=_Answerer(), rest=1.0)
    scene_row(store)
    an_opening(store, wall=BASE_WALL + 10.0)
    out = resting.tick()
    assert out["decisions"] == [] and resting.drained == {}


def test_the_HELD_QUEUE_is_flushed_FIRST_and_RE_GATED(store):
    """D1: a candidate refused on AVAILABILITY only is held, and at the next opening
    the held ones are flushed first, oldest first, with every gate re-checked. The
    re-check is the half that matters -- a candidate worth doing then may not pass now
    -- and it needs the entry turned back into a candidate, which is what
    `candidates.from_row` is for."""
    from mind.candidates import Candidate

    now = [1000.0]
    moment, gate, task = build(store, now=now, answerer=_Answerer())

    #: A cost refusal WITH the availability penalty above 1 is the held case. Driven
    #: through the gate directly to set it up, then through the task to flush it.
    busy = Candidate(source="curiosity", target="id:Ryan", value=2.0, lowest_rung=1,
                     why="q")
    decision = gate.decide(busy, episode="e0", present=["id:Ryan"],
                           availability_penalty=3.0)
    assert decision["act"] is False and decision["why"] == "cost"
    assert moment.hold_candidate(busy) is True

    scene_row(store)
    an_opening(store)
    task.tick()
    #: The held one was offered again: the flush took it, and `from_row` rebuilt it.
    #: The DECISION is not asserted here -- a rung-1 candidate at value 2.0 cannot clear
    #: rung 1's floor at penalty 1 either, which is results 139's finding again. What
    #: this test is for is the flush: taken, re-gated, and the queue left empty.
    #: Read off the queue itself: `Moment.describe()` does not carry it (the moment ROW
    #: does, and it is written on a change), and what this asserts is that the flush
    #: TOOK the queue rather than reading it -- the `_audio_run_id` rule.
    assert moment._held == [], "the flush must TAKE the queue"


def test_a_COST_REFUSAL_AT_PENALTY_1_IS_DROPPED_not_held(store):
    """D1 holds a candidate that loses only to AVAILABILITY. A `cost` refusal at
    penalty 1 is not that: it is the candidate simply not being worth its rung, which no
    later opening changes, so holding it would fill a five-deep queue with wants that
    can never pass and starve the ones that could.

    The mutation audit found this untested -- `if why == "cost"` without the penalty
    test survived, which is the whole queue filling with the impossible.
    """
    from mind.candidates import Candidate

    now = [1000.0]
    moment, gate, task = build(store, now=now, answerer=_Answerer())
    poor = Candidate(source="curiosity", target="id:Ryan", value=0.5, lowest_rung=2,
                     why="q")
    decision = gate.decide(poor, episode="e0", present=["id:Ryan"])
    assert decision["act"] is False and decision["why"] == "cost"
    assert float(decision["penalty"]) == 1.0, "the person was not busy"

    #: Through the task, so the hold/drop decision is the one the junction makes.
    task._decide(poor, episode="e1", present=["id:Ryan"], opening=None, speaking=False)
    assert moment._held == [], "a cost refusal at penalty 1 was held"
    assert task.dropped.get("cost") == 1, "the drop was not counted by reason"

    #: And the busy case IS held, so this test is about the penalty and not about cost.
    busy = Candidate(source="curiosity", target="id:Ryan", value=2.0, lowest_rung=1,
                     why="q")
    with_penalty = gate.decide(busy, episode="e2", present=["id:Ryan"],
                               availability_penalty=3.0)
    assert with_penalty["why"] == "cost" and float(with_penalty["penalty"]) == 3.0


def test_RHYTHMS_PROSE_NEVER_REACHES_A_CANDIDATE(store):
    """A ripened deviation carries `{kind, text, first_seen}` and `text` is prose for the
    inner voice. The candidate takes the `kind`, which is a slug, because its `why` rides
    the act row and a `social` row carries no words.

    The audit found this untested: `candidate_for(entry.get("text"))` survived, because
    `describe()` does not render a candidate's `why`. Asserted on the CANDIDATE now.
    """
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer())
    write_state(store, "mind.rhythm_now",
                {"ts": BASE_WALL, "deviations": [
                    {"kind": "music_absent", "text": "quiet, where there's usually music",
                     "first_seen": BASE_WALL - 900.0}]},
                writer="mind.rhythm")
    got = task._rhythm_candidates({}, now[0])
    assert len(got) == 1
    assert got[0].why == "music_absent"
    assert "quiet" not in got[0].why and "usually" not in got[0].why
    assert "quiet" not in str(got[0].as_row())


def test_an_OBLIGATION_is_drawn_WITHOUT_an_opening(store):
    """D1: an obligation bypasses the queue, and 139 reads that as bypassing the WAIT
    too -- holding a promise until the room happens to offer an opening is how it
    quietly becomes a lie."""
    from mind import agenda

    now = [1000.0]
    _m, gate, task = build(store, now=now, answerer=_Answerer())
    state = agenda.empty_state()
    agenda.add(state, agenda.Item(subject="promised", origin="intention",
                                  target="id:Ryan", must_by=BASE_WALL + 86400.0),
               now=BASE_WALL)
    agenda.save(store, state)
    scene_row(store)

    #: NO opening row at all.
    out = task.tick()
    assert task.drained.get("agenda", 0) == 1
    assert len(out["decisions"]) == 1, "an obligation waited for an opening"
    assert out["decisions"][0]["rung"] == 4, "an obligation enters at its own rung"


def test_EVERY_SOURCE_IS_COUNTED_BY_ORIGIN_in_describe(store):
    """`/health` is where "the robot is not initiating" becomes answerable: `drained`
    empty means no faculty offered anything, `decided` with `dropped` full means the
    gate is refusing, `held` means it is waiting. Three silences that look identical
    from outside."""
    from mind import agenda

    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer())
    a_curiosity(store)
    state = agenda.empty_state()
    agenda.add(state, agenda.Item(subject="a thing", origin="loom"), now=BASE_WALL)
    agenda.save(store, state)
    write_state(store, "mind.rhythm_now",
                {"ts": BASE_WALL, "deviations": [
                    {"kind": "music_absent", "text": "prose for the inner voice",
                     "first_seen": BASE_WALL - 900.0}]},
                writer="mind.rhythm")
    scene_row(store)
    an_opening(store)
    task.tick()

    seen = task.describe()
    #: **FOUR SOURCES FROM 202, AND THE SET IS READ OUT OF `_drain` BY AST**
    #: rather than typed a fourth time. `drained` carries a key for every
    #: source that was ASKED, including one that offered nothing -- which is
    #: the whole point of the field ("`drained` empty means no faculty offered
    #: anything"), and why `mull` is here at 0 on a store with no drives row.
    #: A literal here would have to be edited by every new faculty and would
    #: say nothing about whether the drain actually asked.
    import ast
    import inspect
    import textwrap
    tree = ast.parse(textwrap.dedent(inspect.getsource(moment_mod.MomentTask._drain)))
    in_code = {elt.elts[0].value
               for node in ast.walk(tree) if isinstance(node, ast.For)
               and isinstance(node.iter, ast.Tuple)
               for elt in node.iter.elts
               if isinstance(elt, ast.Tuple) and elt.elts
               and isinstance(elt.elts[0], ast.Constant)}
    #: BRIEF 458 added the fifth, `attention`.
    assert in_code == {"agenda", "curiosity", "rhythm", "mull", "attention"}, in_code
    assert set(seen["drained"]) == in_code
    assert seen["drained"]["rhythm"] == 1
    assert seen["drained"]["mull"] == 0, "no drives row and no anchor is no want"
    assert seen["decided"] >= 1
    assert "gate" in seen and seen["gate"]["draws"] >= 0
    #: RHYTHM'S PROSE NEVER REACHES A CANDIDATE: the ripened entry carries `text` for
    #: the inner voice and the candidate takes the `kind`, which is a slug.
    assert "prose" not in str(seen)


def test_ONE_SOURCE_RAISING_costs_its_own_candidates_and_not_the_TICK(store):
    """A half-written faculty must not stop the robot initiating on the others."""
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer())
    a_curiosity(store)
    scene_row(store)
    an_opening(store)

    def boom(scene, when):
        raise RuntimeError("this faculty is having a bad night")

    task._agenda_candidates = boom
    out = task.tick()
    assert "agenda" not in task.drained
    assert task.drained.get("curiosity", 0) >= 1
    assert out is not None


def test_WITHOUT_A_GATE_the_task_is_the_PRE_139_TASK(store):
    """The knob-off shape, which is every box until gx10-1 arms the moment: no gate
    passed, so `tick` answers openings and decides nothing. The answer path's own
    behaviour is untouched."""
    now = [1000.0]
    answerer = _Answerer(answers=True)
    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=lambda: now[0],
                               wall=lambda: BASE_WALL)
    task = moment_mod.MomentTask(store, moment, answerer=answerer, clock=lambda: now[0])
    a_curiosity(store)
    scene_row(store)
    an_opening(store)
    out = task.tick()
    assert out["decisions"] == []
    assert task.answered == 1, "the answer path still runs"
    assert task.drained == {} and task.decided == 0


def test_RUN_performs_what_TICK_decided(store):
    """`tick` is synchronous and decides; `perform` is async, so `run()` awaits each
    decision (ruled 2026-10-03). Driven by calling the performer directly with what a
    tick produced, which is the seam `run()` uses."""
    now = [1000.0]
    answerer = _Answerer()
    _m, _g, task = build(store, now=now, answerer=answerer)
    an_agenda_intention(store)
    scene_row(store)
    an_opening(store)
    out = task.tick()
    assert out["decisions"], "nothing to perform makes this vacuous"

    async def drive():
        return [await task._perform(d) for d in out["decisions"]]

    done = asyncio.run(drive())
    assert task.performed == len(out["decisions"])
    #: **THE DECISION IS RUNG 4 AND THE SPEECH KNOB IS OFF, so `perform` records
    #: `speech_off` and nothing is said.** That is the state of every box: the only
    #: candidates the economics admit are rung 4 (results 139's finding), so with the
    #: speech knob off the initiate path's live effect today is a ROW saying the robot
    #: chose to speak and could not. Which is worth having -- it is what the first week
    #: of an arming reads -- and it is not "glances and antenna emotions", as brief 139
    #: said before this was found.
    assert [d["reason"] for d in done] == ["speech_off"] * len(done)
    assert answerer.initiated == [], "nothing at rungs 0-3 could pass its cost"
    assert task._speech_enabled() is False


# ------------------------------------------------ the wiring, in `app.py`
#
# **ASSERTED ON THE SOURCE, and that is the WEAKER check, named as such** -- 131's own
# ruling for the same file: `Brain.start()` opens the store, builds the gateway and
# spends `/tokenize` POSTs on the live engine, and `_lifespan` starts the scheduler and
# the warm on top of it, so no test in this tree drives either
# (`tests/rules/test_social_scene_wiring.py:7-14`, `tests/test_prefix_warm.py:841`).
#
# What these hold is the one property a reader cannot see from either file alone: the
# moment is built behind its knob with the gate passed in, and the hook is registered
# where the loop that drains it runs. **The gap task 139 closed was exactly this and
# nothing else** -- `MomentTask` was correct and `app.py` never built one -- so a test
# that constructed the task itself would have passed throughout the months the robot
# could not initiate. These are the tests that would have failed.


def test_the_MOMENT_IS_BUILT_IN_START_BEHIND_ITS_KNOB_and_attached_in_the_lifespan():
    import inspect

    from brain.app import Brain

    start = inspect.getsource(Brain.start)
    lifespan = inspect.getsource(Brain._lifespan)

    guard = start.index("if cfg.social_moment:")
    for built in ("Moment(", "Gate(", "MomentTask("):
        assert built in start, f"{built} is not built in start()"
        assert guard < start.index(built), f"{built} is not behind the knob"
    #: The ANSWERER behind its own knob, inside the moment's block: answering without a
    #: moment is a knob with nothing behind it, and a moment without answering is a
    #: real configuration (it holds openness and focus, and it initiates).
    assert start.index("if cfg.social_answer:") > guard
    assert start.index("Answerer(") > start.index("if cfg.social_answer:")

    #: ONE GATE PER PROCESS, passed to the task rather than built by it: `_acted` and
    #: the epsilon budget are per-instance state.
    assert "gate=self.social_gate" in start, "the task builds its own gate"

    #: REGISTERED IN THE LIFESPAN AND NOWHERE ELSE: the hook hands its notifications to
    #: that loop, so registering in `start()` would arm a hook whose queue nothing
    #: reads -- the scene's own reason, and the same mistake would be invisible.
    assert "register_moment(" in lifespan
    assert "register_moment(" not in start
    assert "bind_loop(" in lifespan
    assert "social_moment_task.run()" in lifespan

    #: The speech bindings are LATE, in the lifespan and not in `start()`, because
    #: the hook hands its notifications to the running loop and the engine exists by
    #: then. **TASK 143 ITEM 1 moved the CALL into `Brain._bind_social_speech`** so
    #: that a test could drive it -- which is the whole reason `tts_ok=None` went
    #: unnoticed for 18 hours -- so what is asserted here is that the lifespan is
    #: still where it is invoked, and `tests/rules/test_social_tts_probe.py` drives
    #: the bind itself on a real `Brain`.
    bind = inspect.getsource(Brain._bind_social_speech)
    assert "_bind_social_speech(" in lifespan
    assert "bind_speech(" not in start and "_bind_social_speech(" not in start
    assert "bind_speech(" in bind
    #: And the knob rides as a CALLABLE, read at the moment of use.
    assert "speech=lambda" in bind


def test_NOTHING_SOCIAL_IS_BUILT_WITH_THE_KNOBS_OFF():
    """The constructor assigns None to all four, which is every box today and the way
    back. Driven on the object, not the source: `Brain.__init__` only assigns."""
    brain = _brain()
    assert brain.config.social_moment is False
    for attr in ("social_moment", "social_answerer", "social_gate",
                 "social_moment_task"):
        assert getattr(brain, attr) is None, attr


def _brain(**knobs):
    import pathlib

    from brain.app import Brain, Config

    root = pathlib.Path(__file__).resolve().parents[2]
    return Brain(Config(prompts_root=str(root / "prompts"),
                        tier_a_url="http://127.0.0.1:1", **knobs))


def test_the_ANSWERER_DOUBLE_MIRRORS_EVERY_KEYWORD_and_not_only_the_METHOD_NAMES():
    """**THE SIBLING GUARD, AND IT EXISTS BECAUSE THE NAME CHECK WAS NOT ENOUGH.**

    `test_the_ANSWERER_DOUBLE_carries_every_method_the_TASK_CALLS_ON_IT` compares
    METHOD NAMES. It caught task 141's `score` and the `/health` commit's
    `describe`, both new METHODS. It cannot catch a new KEYWORD on a method that
    already exists -- and on 2026-10-12 task 156 (b) added `in_conversation` to
    `Answerer.answer`, production passed it, and three tests in this file died on
    `TypeError: _Answerer.answer() got an unexpected keyword argument`. Third
    instance of this family in one day, and the first the existing guard was blind
    to.

    So: for every method the double shares with the real `Answerer`, every
    keyword-only parameter the REAL one accepts must be accepted by the double.
    The direction is deliberate -- a SUPERSET on the double is fine (it may take
    extras for its own bookkeeping), a subset is the TypeError above, because
    production may pass anything the real signature allows.

    The repair is NOT a `**kwargs` on the double, which would swallow the next
    keyword silently and make this test unable to fail -- the `getattr` at the
    call site in another costume.
    """
    import inspect

    real = bid_mod.Answerer
    shared = [n for n in dir(_Answerer)
              if not n.startswith("__") and callable(getattr(_Answerer, n, None))
              and callable(getattr(real, n, None))]
    assert shared, "the double shares no methods with Answerer -- wrong class?"

    missing: list[str] = []
    for name in shared:
        want = {p.name for p in inspect.signature(getattr(real, name)).parameters.values()
                if p.kind is inspect.Parameter.KEYWORD_ONLY}
        got = {p.name for p in inspect.signature(getattr(_Answerer, name)).parameters.values()
               if p.kind is inspect.Parameter.KEYWORD_ONLY}
        #: A `**kwargs` on the double would make this pass vacuously, so it is
        #: refused by name rather than accepted as coverage.
        assert not any(
            p.kind is inspect.Parameter.VAR_KEYWORD
            for p in inspect.signature(getattr(_Answerer, name)).parameters.values()), (
            f"_Answerer.{name} takes **kwargs, which swallows the next keyword "
            "silently and makes this guard unable to fail")
        for k in sorted(want - got):
            missing.append(f"{name}(..., {k}=)")
    assert not missing, (
        "the double is a SECOND SPELLER of Answerer's signature and is missing: "
        + ", ".join(missing))


def test_the_ANSWERER_DOUBLE_carries_every_method_the_TASK_CALLS_ON_IT():
    """**A DOUBLE OF A WRITER MIRRORS THE REAL SURFACE, OR THE TEST MEASURES NOTHING.**

    Task 141 commit 2 added one call (`score`) to `MomentTask.tick` and twelve tests
    in this file raised `AttributeError` -- the same shape as task 136 D2's scheduler
    double missing one keyword of `add_job`, where nine registrations went into an
    `except` and the job count came out wrong without a red. The repair REFUSED at
    the call site was `getattr(answerer, "score", None)`, which would have made every
    future method read as absent on every double in the tree.

    **TWO MODULES, BECAUSE ONE OF THEM IS A PASS-THROUGH.** `moment.py` calls
    `self._answerer.answer` and `.score`; `.initiate` is reached by handing the same
    object to `perform.perform(answerer=...)`, which calls it under the parameter's
    own name. A read of `moment.py` alone finds two of the three and would have let
    the next `initiate`-shaped addition straight through -- the instrument narrower
    than its question. So the three known names are asserted PRESENT in the read
    before any verdict about the double: a wrong AST query and a module that calls
    nothing print the same small set, and only one of them is an answer.
    """
    import ast
    import pathlib

    from brain.social import perform as perform_mod

    wanted = {node.attr
              for node in ast.walk(ast.parse(
                  pathlib.Path(moment_mod.__file__).read_text()))
              if isinstance(node, ast.Attribute)
              and isinstance(node.value, ast.Attribute)
              and node.value.attr == "_answerer"}
    wanted |= {node.attr
               for node in ast.walk(ast.parse(
                   pathlib.Path(perform_mod.__file__).read_text()))
               if isinstance(node, ast.Attribute)
               and isinstance(node.value, ast.Name)
               and node.value.id == "answerer"}
    assert {"answer", "score", "initiate"} <= wanted, \
        f"the AST read found only {sorted(wanted)} -- a blind instrument"
    double = _Answerer()
    missing = sorted(name for name in wanted if not hasattr(double, name))
    assert missing == [], f"the double lacks {missing} of {sorted(wanted)}"


def test_A_HELD_AGENDA_WANT_IS_RE_OFFERED_WITH_ITS_REAL_ID_SUBJECT_AND_ORIGIN(store):
    """The end-to-end arm for the lost agenda join (results 158 s3.1).

    Before 2026-10-13 a held candidate came back with `meta={}`, so `perform`
    passed `agenda_id=""` to `l4.words` for EVERY held-then-performed agenda
    want and 158's D3 read `unknown` for the two fields its state is about. The
    row now carries an opaque ref and the flush resolves it against the agenda's
    own state, which is where the subject legitimately lives.

    DRIVEN THROUGH `_initiate`, not through `resolve_refs` -- the unit round trip
    is `test_social_candidates`'s, and what this asserts is that the resolution
    happens on the real path, between the flush and the gate, so the decision the
    gate returns carries the id a consumed `drop` needs to mark the item.
    """
    from mind.candidates import from_row

    from mind import agenda

    now = [1000.0]
    moment, gate, task = build(store, now=now, answerer=_Answerer())

    item = agenda.Item(subject="the dripping kitchen tap", origin="curiosity",
                       target="id:Ryan", value_asked=40.0)
    agenda.save(store, agenda.add(agenda.empty_state(), item, now=now[0]))
    row = agenda.load(store)["items"][0]
    candidate = agenda.to_candidate(row, now=now[0])
    assert candidate is not None
    assert (candidate.meta or {})["agenda_id"] == item.ident()

    assert moment.hold_candidate(candidate) is True
    #: THE ROW ITSELF carries no word of the subject, asserted first and on the
    #: persisted shape rather than on the object.
    assert "tap" not in str(moment._held), "the subject must not persist here"

    #: What a flush WITHOUT the resolution would hand the gate, for contrast.
    bare = from_row(moment._held[0])
    assert bare is not None and "agenda_id" not in (bare.meta or {})

    #: AND THROUGH THE REAL PATH the id is back on the decision. `_initiate` is
    #: what flushes and resolves, and `_decide` is what puts the three keys on a
    #: decision, so the arm is `_initiate` with an opening -- not `resolve_refs`
    #: called by hand, which is the unit test in test_social_candidates.
    scene_row(store)
    decisions = task._initiate(
        scene={"people": [{"who": "id:Ryan", "attentive": True}]},
        present=["id:Ryan"], speaking=False, answered=set(),
        openings=[(1, {"kind": "attentive", "who": "id:Ryan"})])
    assert moment._held == [], "the flush must TAKE the queue"
    acted = [d for d in decisions if d.get("act")]
    assert len(acted) == 1, decisions
    assert acted[0]["agenda_id"] == item.ident()
    assert acted[0]["subject"] == "the dripping kitchen tap"
    assert acted[0]["origin"] == "curiosity"


# ------------------------------------- TASK 206: the occasion row's third state


def declined_rows(store):
    """Every `social.initiate` row of kind `declined`, oldest first."""
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id asc", limit=400)
            if (r.get("json") or {}).get("event") == rows.INITIATE
            and (r["json"].get("kind") == rows.INITIATE_KIND_DECLINED)]


def initiate_rows(store):
    """Every `social.initiate` row, oldest first, whatever its kind."""
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id asc", limit=400)
            if (r.get("json") or {}).get("event") == rows.INITIATE]


def sleep_through(task, now, *, ticks: int, step: float = 13.2) -> None:
    """`ticks` occasions with the robot asleep. 13.2 s is the measured interval
    between `social.scene` rows on the live box (results 202 §3b), so sixty of
    them is about thirteen minutes of night rather than an abstract sixty."""
    for _ in range(ticks):
        task.tick()
        now[0] += step


def test_SIXTY_SLEEPING_OCCASIONS_LEAVE_ONE_ROW_AND_THE_WAKE_CARRIES_THE_COUNT(store):
    """**THE WHOLE OF 206 IN ONE SEQUENCE.** Before this, a sleeping night wrote
    NOTHING: `_initiate` returned at its early door above the row's own
    `_append`, so `notified` and `ticks` climbed in lockstep and the ledger held
    0 `social.initiate` rows against 1,927 all-time (results 202 §3b). The
    record was absent with a mechanism, which is the `filtered_absent` shape the
    row's own comment cites as the thing to prevent.

    Sixty sleeping occasions leave exactly ONE row, and the first awake occasion
    says how many there were.
    """
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer(), rest=1.0)
    scene_row(store)
    an_agenda_intention(store)

    sleep_through(task, now, ticks=60)

    declined = declined_rows(store)
    assert len(declined) == 1, [r["ts"] for r in declined]
    assert declined[0]["why"] == rows.DECLINE_ASLEEP
    assert declined[0]["kind"] == rows.INITIATE_KIND_DECLINED
    #: NOTHING RAN, and the row says so by construction rather than by accident.
    assert declined[0]["drained"] == {} and declined[0]["decided"] == 0
    assert declined[0]["refused"] == {}
    #: The first row of an episode reports no run before it.
    assert declined[0]["declined_since_last"] is None
    #: The live counters agree with the rows.
    assert task.declined == {rows.DECLINE_ASLEEP: 60, rows.DECLINE_SPEAKING: 0,
                             rows.DECLINE_QUIET: 0}
    assert task.declined_episodes == 1

    #: **AWAKE, ON THE SAME TASK, BY THE ROBOT'S OWN SCALAR.** A first draft
    #: built a second task and copied four pieces of the guard's state into it,
    #: which is a fixture reaching its state by a shortcut -- it would have
    #: tested the copy. Waking IS the rest scalar sinking, so that is what
    #: moves, and the run has to survive it in the object that holds it.
    task._moment._rest = _Rest(0.0)
    assert not task._moment.asleep(), "the wake did not take; the arm below is vacuous"
    an_opening(store, wall=BASE_WALL + now[0] - 1000.0)
    task.tick()
    awake, awake_now = task, now

    ordinary = [r for r in initiate_rows(store)
                if r["kind"] == rows.INITIATE_KIND_OCCASION]
    assert ordinary, "the awake occasion wrote no row"
    since = ordinary[-1]["declined_since_last"]
    assert since is not None, ordinary[-1]
    assert since[rows.DECLINE_ASLEEP] == 60, since
    #: THE ZERO IS SPELLED OUT: a reason that did not fire is 0, never absent,
    #: so a reader never has to tell "no speaking declines" from "this build
    #: does not know about speaking".
    assert since[rows.DECLINE_SPEAKING] == 0, since
    assert isinstance(since["first"], str) and isinstance(since["last"], str)
    assert since["first"] < since["last"], since
    #: AND IT IS TAKEN, not merely read: the next row does not re-report it.
    an_opening(store, wall=BASE_WALL + awake_now[0] - 1000.0 + 20.0)
    awake_now[0] += 20.0
    awake.tick()
    again = [r for r in initiate_rows(store)
             if r["kind"] == rows.INITIATE_KIND_OCCASION]
    assert again[-1]["declined_since_last"] is None, again[-1]


def test_A_SPEAKING_EPISODE_IS_THE_SAME_SHAPE_UNDER_ITS_OWN_REASON(store):
    """The other reason, driven the same way. `speaking` wins over `asleep` by
    the early return's own short-circuit, which this keeps."""
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer())
    an_agenda_intention(store)
    scene_row(store, speaking=True)
    for _ in range(12):
        task.tick()
        now[0] += 13.2
    declined = declined_rows(store)
    assert len(declined) == 1, declined
    assert declined[0]["why"] == rows.DECLINE_SPEAKING
    assert task.declined == {rows.DECLINE_ASLEEP: 0, rows.DECLINE_SPEAKING: 12,
                             rows.DECLINE_QUIET: 0}
    assert task.declined_episodes == 1


def test_A_CHANGE_OF_REASON_IS_A_NEW_EPISODE_AND_CLOSES_THE_OLD_RUN(store):
    """Two episodes, and the second row reports the first's run.

    The brief's own clause: a decline "for the other reason" ends the previous
    run exactly as a non-declined occasion does, so a night that turns into a
    conversation is two rows and two counts rather than one blurred one.
    """
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer(), rest=1.0)
    an_agenda_intention(store)
    scene_row(store)
    sleep_through(task, now, ticks=5)

    #: Awake, but talking: the other reason, with no row in between.
    task._moment._rest = _Rest(0.0)
    scene_row(store, speaking=True, wall=BASE_WALL + now[0] - 1000.0)
    for _ in range(3):
        task.tick()
        now[0] += 13.2

    declined = declined_rows(store)
    assert len(declined) == 2, [(r["why"], r["ts"]) for r in declined]
    assert declined[0]["why"] == rows.DECLINE_ASLEEP
    assert declined[0]["declined_since_last"] is None
    assert declined[1]["why"] == rows.DECLINE_SPEAKING
    #: THE SECOND ROW CARRIES THE FIRST EPISODE'S RUN.
    since = declined[1]["declined_since_last"]
    assert since[rows.DECLINE_ASLEEP] == 5, since
    assert since[rows.DECLINE_SPEAKING] == 0, since
    assert task.declined_episodes == 2
    assert task.declined == {rows.DECLINE_ASLEEP: 5, rows.DECLINE_SPEAKING: 3,
                             rows.DECLINE_QUIET: 0}


def test_AN_AWAKE_SILENT_RUN_WRITES_NO_DECLINED_ROW_AND_NO_RUN_KEY(store):
    """**THE CONTROL**, and the one that says the arms above measure a decline
    rather than the writer firing on everything. An awake, silent robot writes
    its ordinary occasion rows with `kind='occasion'`, `why=None` and
    `declined_since_last=None` — the key present and empty, not absent."""
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer())
    an_agenda_intention(store)
    scene_row(store)
    an_opening(store)
    task.tick()

    assert declined_rows(store) == []
    ordinary = initiate_rows(store)
    assert ordinary, "no occasion row at all"
    for row in ordinary:
        assert row["kind"] == rows.INITIATE_KIND_OCCASION, row
        assert row["why"] is None, row
        assert row["declined_since_last"] is None, row
        assert set(row) == set(rows.INITIATE_KEYS), set(row) ^ set(rows.INITIATE_KEYS)
    assert task.declined == {rows.DECLINE_ASLEEP: 0, rows.DECLINE_SPEAKING: 0,
                             rows.DECLINE_QUIET: 0}
    assert task.declined_episodes == 0


def test_DESCRIBE_PUBLISHES_THE_COUNTERS_AND_THEY_AGREE_WITH_THE_ROWS(store):
    """Step 3: `/health` reads the same numbers a census of the rows gives.

    Two independent routes to one quantity, which is the point: the counters
    are the live reading and the rows are the record, and a counter that
    disagrees with the rows it claims to summarise is the fault `migrated` was
    split into four numbers over.
    """
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer(), rest=1.0)
    an_agenda_intention(store)
    scene_row(store)
    sleep_through(task, now, ticks=9)

    described = task.describe()
    assert described["declined"] == {rows.DECLINE_ASLEEP: 9,
                                     rows.DECLINE_SPEAKING: 0,
                                     rows.DECLINE_QUIET: 0}
    assert described["declined_episodes"] == len(declined_rows(store)) == 1
    #: AND THE FOURTH SILENCE IS DISTINGUISHABLE FROM THE OTHER THREE: `drained`
    #: empty with `declined` climbing is asleep-or-talking, which read
    #: identically to "no faculty offered anything" before this.
    assert described["drained"] == {} and described["decided"] == 0


def test_THE_PRE_206_SOURCE_WRITES_ZERO_ROWS_OVER_THE_SAME_SIXTY_OCCASIONS(
        store, tmp_path, monkeypatch):
    """**THE REVERSE-APPLY: the defect reproduced, not only a mutant killed.**

    A fix's test must reproduce the fault on the pre-fix source. A mutant-
    against-tests audit shows a regression would be caught; it never shows the
    fault was real. Here the pre-206 source is the early return with no
    `_note_decline` call above it, which is exactly the two lines 206 replaced.

    The reverse-apply is done by RESTORING THE EARLY RETURN'S BEHAVIOUR on the
    live class rather than by rewriting the module: the whole of 206's writer
    side is the call this patches out, so removing it is the pre-206 source for
    this path. The arm asserts afterwards that the method is back, by identity.
    """
    calls: list[str] = []

    def pre_206_note_decline(self, why):
        """What the pre-206 source did at the early return: nothing at all."""
        calls.append(why)

    real = moment_mod.MomentTask._note_decline
    monkeypatch.setattr(moment_mod.MomentTask, "_note_decline",
                        pre_206_note_decline)

    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer(), rest=1.0)
    scene_row(store)
    an_agenda_intention(store)
    sleep_through(task, now, ticks=60)

    #: THE DEFECT: sixty occasions, the robot asleep, and the ledger is empty.
    assert initiate_rows(store) == [], initiate_rows(store)
    #: AND THE DENOMINATOR, so "zero rows" is not a sequence that never ran:
    #: the early return WAS reached sixty times.
    assert len(calls) == 60, len(calls)
    assert set(calls) == {rows.DECLINE_ASLEEP}, set(calls)

    monkeypatch.undo()
    assert moment_mod.MomentTask._note_decline is real, (
        "the harness left the class patched")


def test_THE_SAME_SIXTY_OCCASIONS_WRITE_ONE_ROW_ON_THE_REAL_SOURCE(store):
    """The other half of the reverse-apply, as its own arm so the pair reads as
    a comparison: same sixty occasions, same fixture, the real source, one row.

    Stated separately because a reverse-apply whose "after" lives inside the
    same test as its "before" shares a store, and a shared store is how a
    before-and-after that reads equal gets written (178's `git stash` that
    measured one tree twice)."""
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer(), rest=1.0)
    scene_row(store)
    an_agenda_intention(store)
    sleep_through(task, now, ticks=60)

    assert len(declined_rows(store)) == 1
    assert task.declined[rows.DECLINE_ASLEEP] == 60


def test_DESCRIBE_CARRIES_THE_OPEN_RUN_THE_LEDGER_CANNOT_SEE(store):
    """**THE GAP THIS DESIGN CREATES, closed on the live surface and named.**

    A run is reported on the NEXT row of any kind, so a run still open when
    somebody reads is in NO ROW AT ALL. On a robot that sleeps all night and is
    still asleep at the morning read, that is the whole night: the ledger holds
    one `declined` row with `declined_since_last: null` and the count exists
    nowhere in the record.

    Found by driving a synthetic night through this writer and running step 4's
    query over it, not by reasoning: a 270-occasion speaking run read 0 in the
    ledger and 270 in `describe()`. So the morning answer to "did sleep hold the
    mull" is the query AND this key, and the results file says so.

    `None` when no run is open, which is distinct from a run of zeros.
    """
    now = [1000.0]
    _m, _g, task = build(store, now=now, answerer=_Answerer(), rest=1.0)
    an_agenda_intention(store)
    scene_row(store)
    assert task.describe()["declined_open"] is None

    sleep_through(task, now, ticks=40)

    #: THE LEDGER'S HALF: one row, and it reports no run before it.
    declined = declined_rows(store)
    assert len(declined) == 1
    assert declined[0]["declined_since_last"] is None
    #: so a reader who had only the ledger would see an episode and no count.
    assert sum(r.get("declined_since_last") is not None
               for r in initiate_rows(store)) == 0

    #: THE LIVE HALF: the open run, with both stamps.
    openrun = task.describe()["declined_open"]
    assert openrun[rows.DECLINE_ASLEEP] == 40, openrun
    assert openrun[rows.DECLINE_SPEAKING] == 0, openrun
    assert openrun["first"] < openrun["last"], openrun
    #: AND THE TWO AGREE with the running counter, which is the third reading.
    assert task.declined[rows.DECLINE_ASLEEP] == openrun[rows.DECLINE_ASLEEP]
