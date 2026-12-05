"""The social layer reaches `/health`, and its four arming reads are readable.

**THE COMMENT ASSERTED THE SURFACE AND THE SURFACE DID NOT EXIST.**
`MomentTask.describe()`'s task 139 comment reads "`/health` is where 'the robot
is not initiating' becomes answerable", and `/health` carried no social key at
all -- twenty-nine top-level blocks, not one of them this layer -- so
`describe()` reached exactly one `log.info` at attach and nothing else in the
repo ever called it. That is task 145's `leased_ticks` again (written, carried,
accepted, rendered nowhere), except a comment here answered "is this readable"
with a yes, which is why it went unnoticed through two tasks that depended on it.

**AND IT BROKE AN ARMING PROCEDURE.** Results 141 §0 and 142 §11.10 both open
by reading `scored`, `plainer`, `looks_raised` and `thoughts_raised` once,
before anything happens, all 0 by construction. None of the four could be read:
`plainer` was not even in `describe()`, which carried the gate and the moment
and not the answerer. `scored` 0 beside `answered` above zero is 141's stated
discriminator for the posteriors going unfed, and a discriminator needs both of
its numbers in one place.

The named-set assertions are deliberate, the `test_health_ambient_dropped.py`
idiom: dropping a counter from the block is then a failing test rather than a
gap somebody finds during an outage.
"""

from __future__ import annotations

import datetime as dt
import pathlib

import pytest
from brain.app import Brain, Config
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[1]

#: An address nothing answers on: this test starts no engine and no brain.
OFFLINE = "http://127.0.0.1:1/v1"
BASE_WALL = 1_760_000_000.0

#: The four reads results 141 §0 and 142 §11.10 take BEFORE anything happens.
#: Named as a closed set with its own denominator, the "enumerate the class, then
#: say zero" rule: a count of four that cannot say which four is not a census.
ARMING_READS = ("scored", "plainer", "looks_raised", "thoughts_raised")


def iso(wall: float) -> str:
    return (dt.datetime.fromtimestamp(wall, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Relay:
    """`GazeRelay`'s seam: `set_policy(policy, now=)` -> bool."""

    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        if self.policies and self.policies[-1] == policy:
            return False
        self.policies.append(policy)
        return True


class _Hub:
    """`Hub.broadcast_robot` -> (queued, dropped)."""

    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, frame, **_kw):
        self.frames.append(frame)
        return (self.clients, 0)


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _brain() -> Brain:
    return Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url=OFFLINE))


def _moment(store, *, clock, relay=None, rest=None):
    return moment_mod.Moment(
        store, relay=relay or _Relay(), rest=rest or _Rest(), clock=clock,
        wall=lambda: BASE_WALL + clock() - 1000.0)


def _scene_row(store, *, who="id:Ryan", attentive=True, interruptible=0.9,
               speaking=False, ts=None, held_s=0.5):
    """`state.social.scene` as B1's own builders write it.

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
                              ts=ts or iso(BASE_WALL),
                              activity="desk", interruptible=interruptible)
    store.set("state", rows.SCENE_STATE, {"json": row}, writer="brain.social.scene")
    return row


def _task(store, *, now, with_answerer=True):
    m = _moment(store, clock=lambda: now[0])
    answerer = None
    if with_answerer:
        answerer = bid_mod.Answerer(store, m, hub=_Hub(1), relay=_Relay(),
                                    session_id="reachy", clock=lambda: now[0],
                                    wall=lambda: BASE_WALL)
    return moment_mod.MomentTask(store, m, answerer=answerer,
                                 clock=lambda: now[0])


# ------------------------------------------------------- the key exists at all

def test_health_carries_a_social_key_and_names_the_disabled_case():
    """**THE REGRESSION THIS FILE EXISTS FOR IS THE KEY'S ABSENCE.** A brain
    built with `BRAIN_SOCIAL_MOMENT` unset has no task, and the block says which
    silence that is -- `enabled: false` with a reason, the `mind` and `nightly`
    shape -- rather than being missing, which is what a reader got before and is
    indistinguishable from a brain too old to have the layer.
    """
    health = _brain().health()
    assert "social" in health, "the block task 139's comment already promised"
    assert health["social"]["enabled"] is False
    assert health["social"]["reason"] == "BRAIN_SOCIAL_MOMENT=0 or unavailable"
    #: TASK 228: `addressing` IS PUBLISHED ON THE DISABLED BLOCK TOO, which is
    #: the point of it sitting outside the early return: the moment task is
    #: behind `BRAIN_SOCIAL_MOMENT` and the addressing gate is not, so "is the
    #: robot listening to me" is answerable on a box where the moment is off.
    #: TASK 255 STEP 4: and so is `decision`, for the same reason read one
    #: layer down. The floors are enforced by the turn gate and the deciders,
    #: not by the moment task, so "has this floor ever cleared" must be
    #: answerable on a box where the moment is off. `worth` carried an
    #: uncleared floor for nine days with nothing saying so; a block that
    #: appeared only when the moment was up would leave that unanswerable on
    #: exactly the boxes where it mattered.
    #: TASK 335: and so is `addressed_shadow`, for the third instance of the
    #: same reason. The shadow ask is the turn GATE's and not the moment
    #: task's, so "is a question still being asked on every turn of his, and
    #: is anything being written" has to be answerable on a box where the
    #: moment is off -- which is this box's live value.
    #: TASK 355: and so is `last_bid`, a durable row (`state.social.last_bid`)
    #: whose reader must not depend on this process's moment.
    #: BRIEF 367: and `last_bid_cause` (the cause beside 355's five) and
    #: `bid_economy` (the three knobs), for the same reason.
    #: BRIEF 385: and `windows` (opened by opener, none by why), the gate's.
    assert set(health["social"]) == {"enabled", "reason", "addressing",
                                     "decision", "addressed_shadow", "last_bid",
                                     "last_bid_cause", "bid_economy", "windows"}
    assert health["social"]["windows"]["opened"] is None, "no gate stack: not zeros"
    assert health["social"]["addressing"]["mode"] is None, (
        "no gate stack before start(), and the block says so rather than lying"
    )


def test_the_disabled_block_is_reached_before_start_and_never_raises():
    """`health()` runs under both of `deploy/brain.service`'s `ExecStartPre`
    barriers, which are a bare `curl -sf`, so this path is exercised on every
    start before any social object exists."""
    brain = _brain()
    assert brain.social_moment_task is None, "precondition: nothing built"
    assert brain.health()["social"]["enabled"] is False


# ------------------------------------------------------- the four arming reads

def test_the_block_carries_every_one_of_the_four_arming_reads(store):
    """Named one at a time AND counted, so neither a rename nor a deletion is
    silent. Before this part each of the four was 0 and unreadable, which is the
    same reading as 0 and readable -- the fault an arming read cannot survive."""
    now = [1000.0]
    brain = _brain()
    brain.social_moment_task = _task(store, now=now)

    social = brain.health()["social"]
    assert social["enabled"] is True

    #: THE DENOMINATOR FIRST, so a partial fix fails with the count and not with
    #: whichever KeyError happens to come first -- an instrument that cannot say
    #: WHICH of the four it lost is the `nvrm-zero-check` fault again.
    found = [n for n in ARMING_READS
             if n in social or n in (social.get("answerer") or {})]
    assert len(found) == 4, \
        f"only {len(found)} of 4 arming reads readable: {sorted(found)}; " \
        f"missing {sorted(set(ARMING_READS) - set(found))}"

    for name in ("scored", "looks_raised", "thoughts_raised"):
        assert social[name] == 0, f"{name} should be 0 on a fresh task"
    #: `plainer` lives one level down, on the answerer, because the answerer owns
    #: it; the arming read is still four numbers from one GET.
    assert social["answerer"]["plainer"] == 0


def test_the_enabled_block_names_its_whole_key_set(store):
    """Removing a counter is a failing test, not a gap found during an outage."""
    now = [1000.0]
    brain = _brain()
    brain.social_moment_task = _task(store, now=now)
    assert set(brain.health()["social"]) == {
        #: TASK 228: the addressing state, published whatever the moment is
        #: doing (see the disabled-block arm above).
        "addressing",
        #: TASK 255 STEP 4: every floor, whether it has ever cleared, and the
        #: highest `top_p` it has seen. Also outside the early return.
        "decision",
        #: TASK 335: the shadow ask's four counters -- `asked`, `written`,
        #: `failed`, `inflight` -- outside the early return for the same
        #: reason as the two above, and the place a leaked background task
        #: shows up as a number that does not come back down.
        "addressed_shadow",
        #: TASK 355: the bid's want for the conversation -- `at, rung, who,
        #: want_chars, taken_up` -- outside the early return too.
        "last_bid",
        #: BRIEF 367: the last kept act's cause, and the knobs of the two
        #: economies (curiosity habituation, the empty-bid cost).
        "last_bid_cause", "bid_economy",
        #: BRIEF 385: windows by what opened them, and acts that opened none.
        "windows",
        "enabled", "notified", "skipped", "ticks", "answered", "scored",
        "focus_raised", "migrated", "migration_rows", "migrations_empty",
        "migrations_stale",
        "looks_raised", "thoughts_raised",
        #: TASK 227 STEP 1: the conversation states the robot produced by talking to
        #: itself, refused rather than setting `F` to 1.0 on him. Read BESIDE
        #: `focus_raised`: this climbing with that flat is the fix working, and both
        #: flat while he talks is the raise gone -- which `focus_raised` alone
        #: cannot distinguish.
        "focus_not_his",
        "hold_ticks", "hold_releases", "hold_episodes", "detached", "queued",
        "drained", "decided", "held", "performed", "dropped",
        #: TASK 206: THE FOURTH SILENCE. `drained` empty with `declined`
        #: climbing is a robot asleep or talking, which read identically to
        #: "no faculty offered anything" until these three. `declined_open` is
        #: here because the LEDGER CANNOT SEE an open run: a run is reported on
        #: the next row of any kind, so a night still in progress sits in no
        #: row at all and this key is the only live reading of it.
        #:
        #: THIS PIN IS WHAT CAUGHT 206, and it caught it in the whole-tree gate
        #: rather than in the three files 206 touched: `INITIATE_KEYS` and
        #: `HEALTH_WRITES` were both read before the change and neither covers
        #: this block, because `HEALTH_WRITES` is an equality over TOP-LEVEL
        #: keys and `social` is one of them whatever is nested inside it.
        "declined", "declined_episodes", "declined_open",
        #: BRIEF 467 (3): the robot-day's declines, kept in the store.
        "declined_today",
        "answerer", "gate", "moment",
        #: TASK 158: the two deciders, each under its own name. Both classes'
        #: `describe()` carried a docstring naming this block and NEITHER had
        #: a caller, so the counters existed, were correct and were readable
        #: nowhere -- `MomentTask.describe()`'s own task 139 fault, one level
        #: down.
        "worth", "response",
        #: BRIEF 805: the tick's read-ahead -- rows stepped and bytes read per
        #: prefetch, and how each held call was answered (None on a plain store).
        "read_ahead"}


def test_the_answerer_is_None_without_one_and_that_differs_from_plainer_zero(store):
    """`BRAIN_SOCIAL_ANSWER=0` builds no answerer. `None` and `{"plainer": 0}`
    are different readings: nothing can answer, against nothing has been made
    plainer yet. An absent key would have collapsed them."""
    now = [1000.0]
    brain = _brain()
    brain.social_moment_task = _task(store, now=now, with_answerer=False)
    social = brain.health()["social"]
    assert social["answerer"] is None
    assert "plainer" not in social, "plainer belongs to the answerer, not the task"


# ------------------------------------------------- the two deciders' counters

#: The counters each decider's own `describe()` publishes, named as closed sets
#: with their own denominators: a block that lost one must fail saying WHICH,
#: not with whichever KeyError comes first.
WORTH_COUNTS = ("asked", "consumed", "held", "dropped", "unhonoured", "rows",
                "fallbacks")
RESPONSE_COUNTS = ("asked", "consumed", "no_utterance", "blind_reads", "rows",
                   "fallbacks")


def _bound(store, *, now):
    """A task with the REAL deciders bound, built as `test_social_decide_*.py`
    build them.

    NOT DOUBLES. A stand-in with a `describe()` of its own would agree with
    whatever this file invented for it, and the thing under test is precisely
    whether `MomentTask.describe()` reaches the counters the real classes
    publish -- the test-double-is-a-second-speller fault, in the exact place it
    would hide. `client=None` is the shipped state on a box with no decision
    engine configured; it changes no counter this test reads.
    """
    from brain.social import decide as decide_mod

    task = _task(store, now=now)
    knobs = {decide_mod.KNOB_WORTH: "1", decide_mod.KNOB_RESPONSE: "1"}

    def get(name, default=""):
        return knobs.get(name, default)

    task.bind_deciders(
        worth=decide_mod.WorthDecider(client=None, get=get, store=store,
                                      moment=task._moment),
        response=decide_mod.ResponseDecider(client=None, get=get, store=store))
    return task


def test_the_block_carries_both_deciders_under_their_own_names(store):
    """**THE COUNTERS WERE READABLE NOWHERE AND THEIR DOCSTRINGS SAID
    OTHERWISE.** `WorthDecider.describe()` promises "the counts, for
    `/health`'s social block" and had no caller in the tree;
    `ResponseDecider.describe()` had no caller either. This is the same shape
    as this file's own reason for existing, one level down: a comment that
    answers "is this readable" with a yes.

    Each under its OWN name because the two questions have their own knob,
    their own floor and their own counters, and one block for both would make
    a fallback on D3 read as a fallback on D2.
    """
    now = [1000.0]
    brain = _brain()
    brain.social_moment_task = _bound(store, now=now)

    social = brain.health()["social"]
    for name, counts in (("worth", WORTH_COUNTS), ("response", RESPONSE_COUNTS)):
        block = social.get(name)
        assert isinstance(block, dict), \
            f"the social block carries no {name!r} decider: {sorted(social)}"
        #: THE DENOMINATOR FIRST, so a partial wiring fails with the count.
        missing = sorted(set(counts) - set(block))
        assert not missing, \
            f"{name}: {len(counts) - len(missing)} of {len(counts)} counters " \
            f"readable, missing {missing}"
        assert block["asked"] == 0, f"{name}.asked should be 0 on a fresh decider"
        assert block["fallbacks"] == {}, f"{name}.fallbacks should be empty"


def test_a_decider_that_was_never_bound_reads_None_rather_than_vanishing(store):
    """`None` and `{"asked": 0, ...}` are different readings: nothing was wired,
    against nothing has been asked yet. A key added only when the decider
    exists collapses them, which is `gaze_policy.py`'s conditional `who` --
    a reader's `.get()` then cannot tell "off" from "not published"."""
    now = [1000.0]
    brain = _brain()
    brain.social_moment_task = _task(store, now=now)
    social = brain.health()["social"]
    assert social["worth"] is None, "the key must be present and null"
    assert social["response"] is None, "the key must be present and null"


# ------------------------------------------------------- the discriminator moves

def test_scored_beside_answered_is_readable_once_an_answer_is_scored(store):
    """**THE WHOLE POINT OF 141's DISCRIMINATOR, DRIVEN.** `scored` 0 with
    `answered` above zero means the posteriors are not being fed. This drives a
    real answer through the real writers, closes the outcome window on the clock,
    and reads BOTH numbers off `/health` -- not off the objects. A test that read
    the attributes would pass on a `describe()` that dropped them, and a test that
    read only the block would pass on counters that never moved.
    """
    now = [1000.0]
    brain = _brain()
    task = _task(store, now=now)
    brain.social_moment_task = task

    _scene_row(store)
    task.tick()
    assert brain.health()["social"]["answered"] == 0, "precondition"

    store.append("ledger", {"source": rows.SOURCE, "json": scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="d", window_s=5.0,
        who="id:Ryan", ts=iso(BASE_WALL))}, writer="brain.social.scene")
    task.tick()

    answered = brain.health()["social"]["answered"]
    assert answered > 0, "the fixture did not produce an answer to score"
    assert brain.health()["social"]["scored"] == 0, \
        "an act is never scored in the tick that made it (plan C2's mutant)"

    #: The window closes on the CLOCK, which is the level-not-edge rule: the
    #: verdict is the roster's reading now, taken when the window is up.
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    _scene_row(store)
    task.tick()

    social = brain.health()["social"]
    assert social["scored"] > 0, "the window closed and nothing was scored"
    assert social["answered"] == answered
    assert social["answerer"]["outcomes"] == social["scored"], \
        "the task's count and the answerer's own disagree"


def test_a_describe_that_raises_becomes_a_field_rather_than_a_start_failure():
    """A guarded path that writes a READABLE field, not a swallowed exception.

    The fail-open rule in its own house: a degradation whose only symptom is an
    absence is the one thing a log-level count cannot find, so the failure gets a
    field. And it must not propagate, because `health()` is what
    `deploy/brain.service`'s barriers poll -- an exception here turns a warm-up
    into a start failure.
    """
    class Exploding:
        def describe(self):
            raise RuntimeError("boom")

    brain = _brain()
    brain.social_moment_task = Exploding()
    social = brain.health()["social"]
    assert social["enabled"] is True, "the task exists; it is its reading that failed"
    assert "boom" in social["error"]
    assert not any(k in social for k in ARMING_READS), \
        "a half-built block would read as zeros"
