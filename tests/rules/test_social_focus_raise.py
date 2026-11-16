"""TASK 142 PART 0: nothing raised focus at all, so Follow was never rendered.

**THE FAULT, IN RYAN'S WORDS (2026-10-05):** "the robot is in active conversation
with me and still looking around all over the place."

**AND IN THE STORE.** `Moment.note` is the ONLY writer of the focus map and had
no production caller anywhere in `brain/src` or `mind/src`. Live, with him
identified and present:

    state.room_now     -> n_present 1, identity_states {"Ryan": "present"}
    state.social.moment-> openness 'available', policy 'explore', focus []

so `best_focus(present)` returned `(None, 0.0)`, `openness_for`'s `present and
best_f >= FOCUS_FOLLOW_F` was never true, and all 40 `social.gaze_policy` rows of
a fifteen-minute stretch read `explore`, none `follow`.

**THREE KEY SPACES DISAGREE, AND THAT IS WHY A NAIVE FIX WRITES A ROW AND CHANGES
NOTHING:**

    turns.speaker               speaker_1 / speaker_2   (diarizer tags)
    room_now.identity_states    {"Ryan": "present"}     (bare NAME)
    the social layer's present   id:Ryan, anon:450ed9   (PERSON KEYS)

`best_focus` matches the third. So the discriminating fixtures in this file put a
bare name and a diarizer tag beside the person key and assert the level lands on
the key -- which is where a right implementation and three wrong ones part.

Fixtures are built by calling the writers: `room_now` through the store as
perception's room writer publishes it (the helpers below are
`tests/rules/test_social_scene_task.py`'s, which carries that file's own note on
why), the scene by the real `SceneTask.compute`, the robot's speaking by the
real process-wide `speaking_state` writer, and the `runs` rows in the shape
`RunEngine._append_run_row` writes (one row per state TRANSITION, which is what
`console.api._runs_in_flight` reads the latest of).
"""

from __future__ import annotations

import math
import time

import pytest
from brain.body.gaze_policy import Explore, Follow
from brain.row_keys import (
    HIS_TURN_SOURCES,
    PERSON_KEY_MIGRATED,
    ROOM_STATE_KEY,
    TURN_ROLE_HIS,
)
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

from brain import speaking_state, speech_onset

PERCEPTION = "perception.room"
SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture(autouse=True)
def _singletons(tmp_path):
    """Swap and restore BOTH process-wide readers the scene consults.

    `tests/rules/test_social_scene_task.py`'s fixture, verbatim and for its
    reason: a state left behind outlives this file and fails an unrelated test in
    another order (task 110 B.5), and the two modules do not share a swap API.
    """
    speaking_before = speaking_state.WRITER
    speaking_state.WRITER = speaking_state.SpeakingWriter()
    onset_before = speech_onset.set_writer(
        speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json")))
    yield
    speaking_state.WRITER = speaking_before
    speech_onset.set_writer(onset_before)


# ------------------------------------------------------------------- fixtures


def roster_entry(*, key="id:Ryan", identity="Ryan", pid=None, attentive=False,
                 present_s=30.0, bearing_deg=-5.9):
    return {"key": key, "identity": identity, "pid": pid, "status": "known",
            "attentive": attentive, "last_seen": "2026-10-05T06:00:00.000Z",
            "last_seen_age_s": 0.2, "present_s": present_s, "in_view": True,
            "entered": True, "confidence": 0.7, "persistence": 1.0,
            "bearing_rad": -0.103, "bearing_deg": bearing_deg,
            "frame": "head_camera"}


def write_room(store, *, roster=(), ts="2026-10-05T06:00:00.000Z"):
    """`state.room_now` as perception's room writer publishes it.

    **`identity_states` IS KEYED BY BARE NAME AND `roster` BY PERSON KEY, and
    that disagreement is the fixture's whole job** -- it is what the live row
    carries, and a reader that took the wrong one writes a level nothing matches.
    """
    named = [r["identity"] for r in roster if r.get("identity")]
    store.set("state", ROOM_STATE_KEY, {"json": {
        "ts": ts, "camera_ok": True, "camera": "ok",
        "people": len(named),
        "unknowns": sum(1 for r in roster if not r.get("identity")),
        "n_present": len(roster), "names": named,
        "identity_states": {name: "present" for name in named},
        "roster": list(roster), "events": [], "gist": None,
        "roster_frame": "head_camera", "writer": PERCEPTION,
    }}, writer=PERCEPTION)


def run_row(store, *, run_id="r1", state="STREAMING", his=True):
    """One `runs` row, in the shape `RunEngine._append_run_row` writes.

    ONE ROW PER STATE TRANSITION, which is why `console.api._runs_in_flight` --
    the reading the scene takes -- asks for the LATEST state per `run_id` and
    never a count (task 71: every finished run leaves PENDING and STREAMING
    behind for ever).

    **AND THE `turns` ROW BESIDE IT, SINCE TASK 227 STEP 1.** `_drive` appends
    `PENDING` and then calls `_persist_user_turn` nineteen lines later
    (`turn/engine.py:2412` and `:2431`), so a run in flight for a person's turn has
    BOTH rows, and the scene's `since_last_turn_end_s` reads the second one
    (`role='user'` AND `source IN HIS_TURN_SOURCES`, task 220). A bare `runs` row
    with no turn behind it is what the robot's OWN remark looks like -- it submits
    on this same `reachy` session -- so `his=False` is how a test drives that, and
    the default writes his turn because that is what these fixtures have always
    MEANT by "a run in flight". Written once per `run_id`: `run_row` is called again
    per transition and a turn row per transition would be a conversation of four.
    """
    store.append("runs", {"run_id": run_id, "session_id": SESSION, "state": state},
                 writer="brain.turn.engine")
    if his and not store.query("turns", where={"run_id": run_id}, limit=1):
        turn_row(store, run_id=run_id, source=HIS_TURN_SOURCES[0])


def turn_row(store, *, run_id="r1", source="voice", session=SESSION, role=None):
    """One `turns` row in `_persist_user_turn`'s own shape. Returns its id.

    `source` is the column migration 0021 added so the robot's own words stay out
    of his mouth: `voice`/`web` are HIS two channels (`row_keys.HIS_TURN_SOURCES`,
    the one spelling), and `social`, `presence` and `iv_proposal*` are the robot's
    own paths written with `role='user'` because they stand where a person's turn
    goes. The CHECK on the column is what refuses a typo here.
    """
    return store.append("turns", {
        "run_id": run_id, "session_id": session,
        "role": TURN_ROLE_HIS if role is None else role,
        "source": source, "text": "x"}, writer="brain.turn.engine")


def turn_epoch(store, row_id):
    """The epoch of one `turns` row's stamp, READ THROUGH THE SCENE'S OWN PARSER.

    **WHOSE CLOCK: `Store.append` stamps `ts` itself** (`store.py:284`, `utcnow()`
    overwrites any `ts` in the payload), so the row's instant is the STORE'S and a
    test cannot type it. The scene then ages that stamp against ITS OWN `wall`
    (`SceneTask._since_last_turn_end` -> `_age_s(ts, self._wall())`), so an arm that
    wants "his turn was `d` seconds ago" sets the scene's wall to this epoch plus
    `d` and asserts the round trip on the published row.

    Derived through `scene_mod._age_s` rather than by parsing the stamp here, so
    there is no second spelling of the format to drift: `_age_s` clamps at zero, so
    it is asked from far in the future and the answer subtracted back.
    """
    row, = [r for r in store.query("turns", order="id asc")
            if int(r["id"]) == int(row_id)]
    far = time.time() + 1_000_000.0
    age = scene_mod._age_s(row["ts"], far)
    assert age is not None, f"the scene could not read its own stamp: {row['ts']!r}"
    return far - age


def arm_migrations(task, store):
    """Land the drain's cursor past the present, as the first live tick does.

    The drain ADOPTS THE PRESENT on its first read (`presence.newest_id`'s
    reason), so a test that wants the next row applied has to get past that read.
    Done by writing a row and adopting it rather than by assigning a literal id:
    `ledger.id` starts at 1, and a hand-set cursor of 1 silently excludes the
    first row -- which is the off-by-one this helper exists to not make.
    """
    migration_row(store, key="anon:nobody", retired_from="anon:gone")
    assert task._apply_migrations() == 0
    assert task._seen_migration_id > 0


def migration_row(store, *, key, retired_from=None, was_key=None,
                  at="2026-10-05T06:00:01.000Z"):
    """A `person.key_migrated` row in perception's own shape.

    The live keys, read from the store on 2026-10-05: `event, at, key, identity,
    pid, was_key, retired_from`. BOTH superseded names appear because perception
    writes both and they mean different things -- `was_key` is the event's own
    field (`perception/people.py:823`, the key the track migrated FROM) and
    `retired_from` is written by `perception/room.py:_ledger_event` when the
    room's redirect table rewrote this row's `key`.
    """
    payload = {"event": PERSON_KEY_MIGRATED, "at": at, "key": key,
               "identity": "Ryan", "pid": "450ed9"}
    if retired_from is not None:
        payload["retired_from"] = retired_from
    if was_key is not None:
        payload["was_key"] = was_key
    store.append("ledger", {"source": rows.PERCEPTION_SOURCE, "json": payload},
                 writer=PERCEPTION)


class _Relay:
    """`GazeRelay.set_policy(policy, now=)` -> bool (`gaze_relay.py:636`)."""

    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        if self.policies and self.policies[-1] == policy:
            return False
        self.policies.append(policy)
        return True


def _wired(store, *, clock=None, wall=None):
    """The scene task and the moment task, wired as `app.py` wires them.

    **TWO CLOCKS, AND THEY ARE DIFFERENT QUESTIONS.** `clock` is the monotonic one
    the focus decay and the attentive hold are measured in; `wall` is the one the
    scene ages ISO STAMPS against (`_since_last_turn_end`, the gist's freshness,
    the row's own `ts`). An arm about a `turns` row's age must move `wall` and an
    arm about decay must move `clock`, and passing the monotonic one to both -- the
    tempting shortcut -- would make a 1000.0 "epoch" of 1970 and age every stamp at
    minus fifty-six years, which `_age_s` clamps to 0.0 and reads as "his turn just
    ended". `wall` left None keeps `SceneTask`'s own default (`time.time`).
    """
    now = clock or (lambda: 1000.0)
    feed = scene_mod.SceneFeed()
    scene_task = (scene_mod.SceneTask(store, feed, clock=now) if wall is None
                  else scene_mod.SceneTask(store, feed, clock=now, wall=wall))
    relay = _Relay()
    moment = moment_mod.Moment(store, relay=relay, clock=now)
    task = moment_mod.MomentTask(store, moment, clock=now)
    return scene_task, task, moment, relay


def _publish(scene_task, store):
    """Compute the scene and put it where `MomentTask` reads it."""
    scene = scene_task.compute()
    assert scene is not None
    store.set("state", rows.SCENE_STATE, {"json": scene}, writer=scene_mod.WRITER)
    return scene


# ---------------------------------------- the one spelling of perception's source


def test_THE_TWO_SPELLINGS_OF_PERCEPTIONS_LEDGER_SOURCE_AGREE():
    """`social/rows.py`'s `PERCEPTION_SOURCE` is a DELIBERATE duplicate of
    `mind_loop/presence.py`'s `SOURCE`, and this is the test that keeps them
    equal -- the arrangement `turn/states.py`'s `SOCIAL_SOURCE` already has with
    `social/rows.py`'s `SOURCE`, and for the same reason: importing the wake
    consumer from `social/` to read one string would pull the whole module in
    behind it. One of the two carries the word; this is what stops a drift.

    A drift here is silent in the worst way: the drain's query would return zero
    rows for ever and `focus_raised` would keep climbing while no level ever
    followed a re-key -- a convincing zero from a `where` nobody can see is wrong.
    """
    from brain.mind_loop import presence as presence_mod

    assert rows.PERCEPTION_SOURCE == presence_mod.SOURCE == "perception"
    #: And it is a source the ledger's own CHECK admits, so a row written under it
    #: is a row this query can find.
    assert rows.PERCEPTION_SOURCE != rows.SOURCE


# ------------------------------- THE TEST THAT WOULD HAVE CAUGHT THE CLASS


def test_A_TURN_RAISES_FOCUS_ON_A_KEY_best_focus_MATCHES_AND_RENDERS_FOLLOW(store):
    """**THE WHOLE CLASS, in one sequence through the production path.**

    Red on the pre-fix tree, where `MomentTask.tick` raised nothing: the level is
    `[]`, `best_focus` answers `(None, 0.0)`, and the policy is Explore.

    The three assertions are deliberately separate, because a wrong fix passes
    some of them: a level written under a bare name passes "a level exists" and
    fails "`best_focus` matches it"; a level written on the right key but after
    the tick passes both and renders Explore for one more tick.
    """
    write_room(store, roster=[roster_entry(attentive=True)])
    scene_task, task, moment, relay = _wired(store)

    #: BEFORE: the room is seen and nobody has spoken. **THIS ASSERTION CHANGED
    #: TWICE AND BOTH CHANGES ARE THE POINT.** 142 Part 2 made the fixture's
    #: `attentive=True` worth `FOCUS_LOOK` 0.2 on the episode EDGE, so "nothing is
    #: in focus" stopped being true; TASK 227 made a look worth `look_credit(held)`
    #: on the HELD duration, and the scene's first attentive tick publishes
    #: `attentive_since` 0.0 -- a look that has been held no time at all -- so it is
    #: worth EXACTLY NOTHING again and the level is back to 0.0. Reading either
    #: number as a regression would be the instrument-arriving fault: the writer
    #: changed, so the pre-change number is a different measurement under one name.
    #:
    #: What this test is about -- a TURN raising the level to follow -- is unchanged,
    #: and the property that keeps it honest is asserted instead: the look has
    #: earned nothing, so the rendered policy is Explore and the turn below is still
    #: what crosses the edge. The ramp's own pins are in
    #: `tests/rules/test_social_focus_inputs.py`, driven over a GROWING hold.
    _publish(scene_task, store)
    task.tick()
    who_before, level_before = moment.best_focus(["id:Ryan"])
    assert (who_before, level_before) == (None, 0.0)
    assert moment.focus_of("id:Ryan") == 0.0
    assert level_before < rows.FOCUS_FOLLOW_F
    assert isinstance(relay.policies[-1], Explore)
    assert task.focus_raised == 0 and task.looks_raised == 0

    #: HIS TURN. A run in flight on his session is what the scene reads as a turn
    #: to the robot, and the row is written in the engine's own shape.
    run_row(store, state="STREAMING")
    scene = _publish(scene_task, store)
    assert scene["conversation"]["state"] == rows.CONVERSATION_TO_ROBOT

    task.tick()

    #: 1. A LEVEL EXISTS, raised to 1.0 and attributed to his turn. `focus_raised` is
    #: 1 because the look above earned nothing (227: a hold of 0.0 s is not a look);
    #: `FOCUS_RAISED_ADDRESSED` SETS 1.0, so a turn overwrites a look rather than
    #: adding to it, which is the asymmetry design 3.1 states and 142 Part 2 kept.
    assert task.focus_raised == 1 and task.looks_raised == 0
    assert moment.focus_of("id:Ryan") == 1.0
    #: 2. ON A KEY `best_focus(present)` MATCHES -- the one the pre-fix tree could
    #: not do, and the one a bare name or a diarizer tag would fail.
    who, level = moment.best_focus(["id:Ryan"])
    assert (who, level) == ("id:Ryan", 1.0)
    assert level >= rows.FOCUS_FOLLOW_F
    #: 3. AND THE RENDERED POLICY IS FOLLOW, in the SAME tick. This is what Ryan
    #: sees: the head on him instead of sweeping the room.
    assert moment.openness == rows.OPENNESS_ENGAGED
    assert isinstance(relay.policies[-1], Follow)
    assert relay.policies[-1].who == "id:Ryan"
    #: And the row the moment published says so, so a census can read it.
    stored = store.get("state", rows.MOMENT_STATE)["json"]
    assert [entry["who"] for entry in stored["focus"]] == ["id:Ryan"]
    assert stored["policy"] == "follow"


def test_THE_ROBOTS_OWN_REPLY_RAISES_IT_TOO_and_the_reason_says_which(store):
    """"a turn by EITHER party" -- **AND THE PARTY HAS TO BE HIM SINCE 227 STEP 1.**

    The reply arm is kept and its reason is kept, because the robot answering him IS
    his exchange; what it is admitted BY changed. `speaking` is a bare boolean about
    the robot's own audio with no source on it, so the reply is let through by HIS
    TURN being inside the scene's own conversation window and not by the speech. The
    test below this one drives the same `speaking` state with no turn of his and
    asserts the level does not move.

    Driven through the REAL process-wide `speaking_state` writer, which is what
    the scene reads (`speaking_state.writer().describe()["busy"]`) and what the
    voice gateway notes on every reply.
    """
    write_room(store, roster=[roster_entry()])
    #: HIS TURN, and the clock it is stamped in is the STORE'S: `turn_epoch` reads
    #: it back through the scene's own parser and the scene's `wall` is then set to
    #: that instant plus `d`, so the age on the row is asserted and not assumed.
    his = turn_row(store, source=HIS_TURN_SOURCES[0])
    base = turn_epoch(store, his)
    wall = [base + 2.0]
    scene_task, task, moment, relay = _wired(store, wall=lambda: wall[0])
    scene = _publish(scene_task, store)
    assert scene["conversation"]["since_last_turn_end_s"] == pytest.approx(
        2.0, abs=0.002), "the round trip: the scene's wall is his turn + 2 s"
    task.tick()
    assert moment.focus_of("id:Ryan") == 0.0, "idle: nothing is in flight yet"

    #: BOUND FIRST: `SpeakingWriter.note` returns early with no store, so an
    #: unbound writer would leave the scene reading `idle` and this test green for
    #: the wrong reason. `app.py` binds it where the voice gateway is mounted.
    speaking_state.writer().bind(store)
    speaking_state.writer().note(True, "tts_first_chunk", session_id=SESSION)
    assert speaking_state.writer().describe()["busy"] is True
    scene = _publish(scene_task, store)
    assert scene["conversation"]["state"] == rows.CONVERSATION_SPEAKING

    task.tick()
    assert moment.focus_of("id:Ryan") == 1.0
    #: THE REASON IS THE DESIGN'S CLOSED VOCABULARY, so a census can tell a level
    #: raised by his voice from one raised by the robot's reply.
    stored = store.get("state", rows.MOMENT_STATE)["json"]
    assert stored["focus"][0]["raised_by"] == rows.FOCUS_RAISED_REPLY
    assert rows.FOCUS_RAISED_REPLY in rows.FOCUS_RAISED_REASONS
    assert isinstance(relay.policies[-1], Follow)
    assert task.focus_not_his == 0


def test_ONLY_HIS_TURN_RESETS_FOCUS_a_greeting_and_a_remark_of_its_own_do_not(store):
    """**TASK 227 STEP 1, RYAN-DECISIONS 93, and it is a sequence of four states.**

    Ryan, 2026-10-18 22:2xZ, verbatim: "then the tuning is wrong, I've barely looked
    directly at it and it's done nothing at all except stare directly at me for 45
    minutes". Ruled: "only your turn resets focus (the robot's own greetings and
    remarks no longer do)".

    **WHAT MAKES THIS FAIL, read before what makes it pass.** On the pre-change tree
    both of the middle arms raise the level to 1.0: the greeting because a presence
    wake is submitted on `rows.SCENE_SESSION` (`mind_loop/loop.py:1155` passes
    `config.session_id`, which is `reachy`) so its run makes `runs_in_flight`
    non-zero and the scene reads `to_robot`; the remark because `speaking` is a bare
    boolean about the robot's own audio and the scene reads `speaking`. Each arm
    asserts the level is UNMOVED and the refusal is COUNTED, so a fix that simply
    stopped raising altogether fails the last arm instead.

    **WHOSE CLOCK.** His turn's `ts` is the STORE'S stamp (`Store.append` overwrites
    it) and the scene ages it against its own `wall`, so the arms set `wall` to that
    stamp plus `d` and assert the published `since_last_turn_end_s` is `d`. Nothing
    here is measured in the test process's wall clock, and the monotonic `clock` the
    decay uses is a different parameter.
    """
    write_room(store, roster=[roster_entry()])
    #: The robot's own paths write `role='user'` rows too (migration 0021), so the
    #: fixture carries them: neither is in `HIS_TURN_SOURCES` and that is the point.
    greeting = turn_row(store, run_id="greet", source="presence")
    base = turn_epoch(store, greeting)
    wall = [base + 1.0]
    scene_task, task, moment, relay = _wired(store, wall=lambda: wall[0])

    #: 1. THE PRESENCE GREETING: a run in flight on `reachy` with no turn of HIS.
    run_row(store, run_id="greet", state="STREAMING", his=False)
    scene = _publish(scene_task, store)
    assert scene["conversation"]["state"] == rows.CONVERSATION_TO_ROBOT, (
        "precondition: the greeting's own run reads as a turn to the robot")
    assert scene["conversation"]["since_last_turn_end_s"] is None, (
        "precondition: no turn of HIS exists, which is NOT zero seconds ago")
    task.tick()
    assert moment.focus_of("id:Ryan") == 0.0, "the robot's greeting reset the level"
    assert task.focus_raised == 0 and task.focus_not_his == 1
    assert isinstance(relay.policies[-1], Explore)

    #: 2. A SOCIAL REMARK: its own audio going out, still no turn of his.
    run_row(store, run_id="greet", state="FINAL", his=False)
    turn_row(store, run_id="remark", source="social")
    speaking_state.writer().bind(store)
    speaking_state.writer().note(True, "tts_first_chunk", session_id=SESSION)
    scene = _publish(scene_task, store)
    assert scene["conversation"]["state"] == rows.CONVERSATION_SPEAKING
    assert scene["conversation"]["since_last_turn_end_s"] is None
    task.tick()
    assert moment.focus_of("id:Ryan") == 0.0, "the robot's own remark reset the level"
    assert task.focus_raised == 0 and task.focus_not_his == 2

    #: 3. AN OLD TURN OF HIS IS NOT A LIVE ONE EITHER, which is the arm that says the
    #: window is read and not merely the existence of a row: `ENDED_QUIET_S` is the
    #: scene's own definition of the conversation being over.
    stale = turn_row(store, run_id="old", source=HIS_TURN_SOURCES[0])
    wall[0] = turn_epoch(store, stale) + rows.ENDED_QUIET_S * 2.0
    scene = _publish(scene_task, store)
    assert scene["conversation"]["since_last_turn_end_s"] == pytest.approx(
        rows.ENDED_QUIET_S * 2.0, abs=0.002), "the round trip on the stale arm"
    task.tick()
    assert moment.focus_of("id:Ryan") == 0.0
    assert task.focus_raised == 0 and task.focus_not_his == 3

    #: 4. HIS VOICE TURN: the one thing that still sets 1.0, and the arm that stops
    #: "it raises nothing any more" from passing as a fix.
    fresh = turn_row(store, run_id="his", source=HIS_TURN_SOURCES[0])
    wall[0] = turn_epoch(store, fresh) + 0.5
    scene = _publish(scene_task, store)
    assert scene["conversation"]["since_last_turn_end_s"] == pytest.approx(
        0.5, abs=0.002)
    task.tick()
    assert moment.focus_of("id:Ryan") == 1.0
    stored = store.get("state", rows.MOMENT_STATE)["json"]
    assert stored["focus"][0]["raised_by"] == rows.FOCUS_RAISED_REPLY, (
        "the robot is still speaking, so the reason is its reply TO HIS TURN")
    assert task.focus_raised == 1 and task.focus_not_his == 3
    assert isinstance(relay.policies[-1], Follow)


def test_HIS_TURN_LIVE_IS_A_CLAUSE_OVER_THE_SCENES_OWN_TWO_READINGS():
    """`his_turn_live`, arm by arm, with no store: the whole discriminator.

    **`None` ANSWERS FALSE, AND THAT IS THE ONE THAT MATTERS.** A missing key and
    "no turn of his has ever been seen" are the same answer here on purpose and it
    is the fail-closed one -- the opposite direction from a `.get(..., 0.0)`, which
    would read every absence as a turn that had just ended and re-open the defect
    with a default instead of a branch.
    """
    live = moment_mod.his_turn_live
    #: The microphone's onset: only a person drives it, so it carries the turn on
    #: its own even before the admission has written a row.
    assert live({"onset_busy": True}) is True
    assert live({"onset_busy": True, "since_last_turn_end_s": None}) is True
    #: His turn inside the scene's own conversation window.
    assert live({"onset_busy": False, "since_last_turn_end_s": 0.0}) is True
    assert live({"onset_busy": False,
                 "since_last_turn_end_s": rows.ENDED_QUIET_S}) is True
    #: And outside it.
    assert live({"onset_busy": False,
                 "since_last_turn_end_s": rows.ENDED_QUIET_S + 0.001}) is False
    #: ABSENT, in both of its spellings.
    assert live({"onset_busy": False, "since_last_turn_end_s": None}) is False
    assert live({}) is False
    assert live({"onset_busy": False}) is False
    #: Not a mapping at all -- a reader handed the whole scene instead of its
    #: conversation half answers False rather than raising into the tick.
    assert live(None) is False
    #: `True` is not a number of seconds. `bool` is an `int` in Python and a
    #: truthy flag arriving in this field would otherwise read as 1 second ago.
    assert live({"onset_busy": False, "since_last_turn_end_s": True}) is False


def _seconds_to_fall_below(target_f: float) -> float:
    """How long a level raised to 1.0 takes to decay below `target_f`.

    **DERIVED, NEVER TYPED.** `1.0 * 0.5 ** (t / HL) = target` gives
    `t = HL * log2(1 / target)`, so a test that wants "past the silent edge"
    asks for it in the constants' own terms and survives the next change to
    them. Task 142 Part 1 moved `FOCUS_HALF_LIFE_S` from 20.0 to 407.07 s (it
    is now derived from Ryan's 300 s), and the two waits here were typed as
    41.0 and 60.0 against the old value -- so they stopped reaching the band
    they were written to reach and both tests went red in gx10-2's union, with
    `assert 'high' == 'silent'`. The code was right; these numbers were
    yesterday's. gx10-2's own brief said it: "every test that seeds a focus
    decay or an explore period reads the constants."

    The 1.05 margin the callers apply is a hair past the edge, not a round
    number: the edge itself is the band boundary and a test that sits exactly
    on it asserts a tie.
    """
    return rows.FOCUS_HALF_LIFE_S * math.log2(1.0 / target_f)


def test_AN_IDLE_ROOM_RAISES_NOTHING_and_the_focus_still_decays(store):
    """The negative arm, and it is the one that says the raise is a TURN and not a
    presence: a person in the room with nobody talking is `explore`, which is the
    behaviour Ryan asked for everywhere except in conversation.

    Driven as a sequence over a moving clock, because the claim is about time:
    raised while talking, decayed to Explore after it stops.
    """
    write_room(store, roster=[roster_entry()])
    now = [1000.0]
    scene_task, task, moment, relay = _wired(store, clock=lambda: now[0])

    run_row(store, state="STREAMING")
    _publish(scene_task, store)
    task.tick()
    assert isinstance(relay.policies[-1], Follow)

    #: THE TURN ENDS: the run reaches its terminal, so the scene reads idle.
    run_row(store, state="FINAL")
    scene = _publish(scene_task, store)
    assert scene["conversation"]["state"] == rows.CONVERSATION_IDLE

    before = task.focus_raised
    now[0] += _seconds_to_fall_below(rows.FOCUS_TRAILING_F) * 1.05
    _publish(scene_task, store)
    task.tick()
    assert task.focus_raised == before, "an idle room raised focus"
    assert moment_mod.band(moment.focus_of("id:Ryan")) == rows.FOCUS_BAND_SILENT
    assert isinstance(relay.policies[-1], Explore)


# --------------------------------------------- the key choice, arm by arm


def test_THE_KEY_IS_A_PERSON_KEY_AND_NOT_A_NAME_OR_A_DIARIZER_TAG(store):
    """The discriminating fixture for the three key spaces.

    `room_now` carries `identity_states {"Ryan": "present"}` and the roster
    carries `id:Ryan`; a turn carries `speaker_1`. All three name the same man and
    only one of them is a key `best_focus` can match, so the level is asserted
    PRESENT on the key and ABSENT on the other two -- the second half being what a
    wrong implementation passes the first half with.
    """
    write_room(store, roster=[roster_entry()])
    stored_room = store.get("state", ROOM_STATE_KEY)["json"]
    assert stored_room["identity_states"] == {"Ryan": "present"}
    assert [r["key"] for r in stored_room["roster"]] == ["id:Ryan"]

    scene_task, task, moment, _relay = _wired(store)
    run_row(store, state="PENDING")
    _publish(scene_task, store)
    task.tick()

    assert moment.focus_of("id:Ryan") == 1.0
    for not_a_key in ("Ryan", "speaker_1", "speaker_2", "anon:450ed9"):
        assert moment.focus_of(not_a_key) == 0.0, not_a_key
    #: And `best_focus` finds nothing when asked in the wrong space, which is what
    #: the live row was: a level somewhere and `(None, 0.0)` at the door.
    assert moment.best_focus(["Ryan"]) == (None, 0.0)
    assert moment.best_focus(["id:Ryan"])[0] == "id:Ryan"


def test_THE_THREE_ARMS_OF_THE_KEY_CHOICE():
    """`focus_keys`, driven arm by arm. The rule is the brief's, verbatim."""
    keys = moment_mod.focus_keys
    #: ARM 2 FIRST, because it is the common case in this room and the one
    #: production takes: exactly one person present, that key, no join invented.
    assert keys(resolved=(), present=["id:Ryan"]) == ["id:Ryan"]
    #: ARM 3: a conversation in a room. Every present key, because guessing which
    #: of three people spoke is the invented join arm 2 exists to refuse.
    #:
    #: **RE-POINTED BY TASK 242 AT A ROOM WITH NO NAMED PERSON IN IT, which is
    #: now the only room arm 3 answers for.** This read `["id:Ryan", "anon:ab",
    #: "tr:7"]`, and that was the live defect: a bare `tr:`/`anon:` key beside a
    #: named one is, in this house, a duplicate HANDLE for the one man far more
    #: often than a second person, so raising all three put a level on Ryan's own
    #: unembedded face track and the head followed it for a quarter of an
    #: exchange. The new arm 2a is pinned in
    #: `tests/rules/test_social_one_focus.py`, which carries the measurement and
    #: the cost of the other direction; this assertion is NOT relaxed, it is
    #: moved to the input arm 3 still owns.
    assert keys(resolved=(), present=["anon:ab", "tr:7"]) == ["anon:ab", "tr:7"]
    #: ARM 1: the roster resolved the speaker to EXACTLY ONE present key. Still
    #: BEFORE 2a, so a resolution to a bare key beats the rung: the roster
    #: knowing who spoke outranks a preference that exists for want of one.
    assert keys(resolved=["anon:ab"], present=["id:Ryan", "anon:ab"]) == ["anon:ab"]
    #: TWO is not a resolution, so arm 1 does not fire -- and since 242 arm 2a
    #: catches it, not arm 3.
    assert keys(resolved=["id:Ryan", "anon:ab"],
                present=["id:Ryan", "anon:ab"]) == ["id:Ryan"]
    #: A resolution to somebody NOT PRESENT is not a resolution either: the level
    #: must land on a key `best_focus(present)` can match, which is the whole
    #: point of this function.
    assert keys(resolved=["anon:gone"], present=["id:Ryan"]) == ["id:Ryan"]
    #: AN EMPTY ROOM RAISES NOTHING rather than raising on a remembered key.
    assert keys(resolved=["id:Ryan"], present=[]) == []
    assert keys(resolved=(), present=[]) == []
    #: Duplicates and blanks in the roster cannot produce two notes for one person.
    assert keys(resolved=(), present=["id:Ryan", "id:Ryan", ""]) == ["id:Ryan"]


def test_PRODUCTION_PASSES_NO_RESOLVED_SPEAKER_and_the_tree_has_none_to_pass(store):
    """Arm 1 is dormant TODAY, and that is a fact about the tree, not an omission.

    `room_now`'s roster carries `key`, `identity` and `pid` and NO speaker field,
    so the roster resolves no diarizer tag to a person key at all; the only
    speaker-to-person resolution in the repo is `turn/binder.py`'s
    FaceSpeakerBinder, which is per-turn state inside the engine and reaches the
    social layer nowhere. The brief's rule says what to do when the roster gives
    nothing, so arms 2 and 3 carry every turn.

    Pinned so that whoever publishes such a resolution finds the arm waiting and
    this test telling them which call site to change, rather than re-deriving it.
    """
    import inspect

    from brain import row_keys

    roster_fields = {name: getattr(row_keys, name) for name in dir(row_keys)
                     if name.startswith("ROSTER_")}
    assert "speaker" not in {str(v) for v in roster_fields.values()}
    #: And the one production call site passes the empty resolution explicitly.
    body = inspect.getsource(moment_mod.MomentTask._raise_focus)
    assert "focus_keys(resolved=()" in body


# -------------------------------------------- focus follows a key migration


def test_A_LEVEL_UNDER_A_RETIRED_KEY_MOVES_TO_THE_SURVIVING_ONE(store):
    """The brief's second half, and it is the same fault one step later.

    Perception re-keys him many times an hour -- FOURTEEN `person.key_migrated`
    rows in one evening, every one toward `id:Ryan` -- so a level raised on
    `anon:450ed9` and left there is a level `best_focus(present)` can never match,
    and Follow stops for the reason Part 0 exists.

    Driven as a sequence: raised under the anon key while that is who he is, then
    re-keyed, then `best_focus` asked in the NEW space.
    """
    write_room(store, roster=[roster_entry(key="anon:450ed9", identity=None,
                                           pid="450ed9")])
    scene_task, task, moment, relay = _wired(store)
    run_row(store, state="STREAMING")
    _publish(scene_task, store)
    task.tick()
    assert moment.focus_of("anon:450ed9") == 1.0
    assert isinstance(relay.policies[-1], Follow)

    #: PERCEPTION RESOLVES HIM. The roster re-keys and the migration row lands.
    write_room(store, roster=[roster_entry(key="id:Ryan", identity="Ryan",
                                           pid="450ed9")])
    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    #: The cursor adopts the present on its first read, so the row is applied on
    #: the tick after it lands -- which is the `_answer_new_openings` shape and is
    #: why this is driven as two ticks and not one.
    #: BRIEF 503: this line was `task._seen_migration_id = 0`, which made the
    #: next read ADOPT the present. A drain now starts once (a store with no
    #: migration row yet starts at 0 and applies its first row), so the cursor
    #: is put past the row just written, by the store's own newest id.
    task._seen_migration_id = max(int(r["id"]) for r in store.query("ledger"))
    _publish(scene_task, store)
    task.tick()
    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    _publish(scene_task, store)
    task.tick()

    #: WHAT THIS TICK ACTUALLY DOES, named since 2026-10-13: the roster re-keys
    #: first, so the tick RAISES `id:Ryan` before the migration row is drained,
    #: and by the time `migrate` runs the survivor already holds the fresher
    #: level. The retired key is cleared and nothing follows, because nothing
    #: needs to -- the `migrations_stale` outcome, not the `migrated` one. The
    #: assertion here was `task.migrated >= 1` and passed on a counter that
    #: incremented on the ATTEMPT; under a counter that means the verb it names
    #: it reads 0, which is correct and is why the drain is asserted through
    #: all three outcomes rather than through one number.
    assert task.migration_rows >= 1, "the drain read the row"
    assert task.migrations_stale >= 1
    assert task.migrated == 0
    assert moment.focus_of("anon:450ed9") == 0.0, "the level stayed on the dead key"
    who, level = moment.best_focus(["id:Ryan"])
    assert who == "id:Ryan" and level >= rows.FOCUS_FOLLOW_F
    assert isinstance(relay.policies[-1], Follow)
    assert relay.policies[-1].who == "id:Ryan"


def test_THE_MIGRATION_MOVES_A_LEVEL_UNDER_EITHER_SUPERSEDED_NAME(store):
    """`retired_from` AND `was_key`. Perception writes both and they differ.

    The brief names `retired_from`; `was_key` is the event's own field and is the
    `tr: -> anon:` rung's only trace (task 111). Either can be the key a level
    sits under, so applying only one would strand the other's -- the
    one-path-guarded fault, which this repo has paid for with a guard bypassed
    eighty lines away in the same file.
    """
    write_room(store, roster=[roster_entry(key="id:Ryan")])
    _scene_task, task, moment, _relay = _wired(store)
    arm_migrations(task, store)

    moment.note("tr:7", rows.FOCUS_RAISED_ADDRESSED)
    migration_row(store, key="anon:450ed9", was_key="tr:7")
    assert task._apply_migrations() == 1
    assert moment.focus_of("tr:7") == 0.0
    assert moment.focus_of("anon:450ed9") == 1.0

    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    assert task._apply_migrations() == 1
    assert moment.focus_of("id:Ryan") == 1.0
    #: THE CHAIN COMPOSES, which is why the rows are applied id-ASCENDING: applied
    #: backwards the level would have been left on `tr:7`.
    assert moment.focus_of("anon:450ed9") == 0.0


def test_THE_INVERTED_DEMOTION_ROW_MOVES_NOTHING_AND_THE_COUNTER_SAYS_SO(store):
    """gx10-1's measurement of 2026-10-13 as a fixture: 0 of 7 moved.

    `room.py:_ledger_event` canonicalises `key` through the redirect table and
    stamps the event's own key as `retired_from`, so a DEMOTION of `id:Ryan`
    down to `anon:450ed9` is written as the row below, which reads like a
    promotion and is the opposite. Both calls the drain then makes are no-ops:
    `migrate("id:Ryan", "anon:450ed9")` finds nothing under a key the level was
    never on, and `was_key` equals `key` so the second is never attempted.

    **THE ASSERTION THAT MATTERS IS THE COUNTER'S, NOT THE FOCUS MAP'S.** The
    no-op was not the dangerous half; `migrated` incrementing THROUGH it was,
    because a reader asking "is the migration follower working?" got a non-zero
    from a mechanism that has never once worked on this shape, and no state of
    the system would have made that number different. The repair to the row is
    perception's (RYAN-DECISIONS 60, the root and not a workaround); the repair
    to the instrument is this file's, and it is what this test pins.

    Driven red on the pre-change code: `_apply_migrations` returned 1 and
    `migrated` read 1 for a tick in which no level moved.
    """
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    arm_migrations(task, store)
    #: The level is under the name perception had for him when he was raised.
    moment.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)

    migration_row(store, key="id:Ryan", retired_from="anon:450ed9",
                  was_key="id:Ryan")

    assert task._apply_migrations() == 0, "nothing moved, so nothing is returned"
    assert task.migrated == 0, "the attempt is not the move"
    #: AND THE DENOMINATOR IS THERE, so the zero above is a follower that read a
    #: row and could not use it, never a follower nothing has reached yet. The
    #: two are the same `migrated` 0 without this pair.
    assert task.migration_rows == 1
    assert task.migrations_empty == 1
    #: Nothing was lost either: the level is still where `best_focus` will find
    #: it under the key the roster currently carries.
    assert moment.focus_of("id:Ryan") == 1.0

    published = task.describe()
    assert published["migrated"] == 0
    assert published["migration_rows"] == 1
    assert published["migrations_empty"] == 1


def test_A_CLEAN_UP_MIGRATION_STILL_MOVES_AND_IS_STILL_COUNTED(store):
    """The control for the test above, on the row the redirect did NOT rewrite.

    466 of gx10-1's 1,311 migration rows are `tr: -> anon:` and they carry no
    `retired_from`, so the drain is correct on them and must go on being so: a
    counter change that made every row read as a no-op would be the same fault
    with the sign flipped, and the two tests only discriminate together.
    """
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    arm_migrations(task, store)
    moment.note("tr:7", rows.FOCUS_RAISED_ADDRESSED)

    migration_row(store, key="anon:450ed9", was_key="tr:7")

    assert task._apply_migrations() == 1
    assert task.migrated == 1
    assert task.migration_rows == 1
    assert task.migrations_empty == 0, "it had something to move and moved it"
    assert moment.focus_of("anon:450ed9") == 1.0
    assert moment.focus_of("tr:7") == 0.0


def test_A_MIGRATION_NEVER_LOWERS_THE_SURVIVORS_OWN_LEVEL(store):
    """Both keys can hold a level, and the higher DECAYED one survives.

    He was seen as a stranger and as himself inside one episode, so the retired
    key can carry a minutes-old 1.0 while the survivor carries a fresh one.
    Carrying the retired value unconditionally would walk a fresh level backwards;
    carrying the survivor's would throw away the raise the migration exists to
    rescue. Driven both ways round on a moving clock, which is the only fixture
    that tells the two rules apart.
    """
    now = [1000.0]
    moment = moment_mod.Moment(store, clock=lambda: now[0])
    task = moment_mod.MomentTask(store, moment, clock=lambda: now[0])
    arm_migrations(task, store)

    #: STALE ON THE RETIRED KEY, FRESH ON THE SURVIVOR: the survivor wins.
    moment.note("anon:450ed9", rows.FOCUS_RAISED_ADDRESSED)
    #: THREE HALF-LIVES, which is what the typed 60.0 was against the old 20.0.
    now[0] += 3.0 * rows.FOCUS_HALF_LIFE_S
    moment.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    task._apply_migrations()
    assert moment.focus_of("id:Ryan") == 1.0
    assert moment.focus_of("anon:450ed9") == 0.0

    #: THE OTHER WAY ROUND: fresh on the retired key, stale on the survivor. The
    #: retired key's level is the one that must travel.
    now[0] += 3.0 * rows.FOCUS_HALF_LIFE_S
    moment.note("anon:ab", rows.FOCUS_RAISED_ADDRESSED)
    now[0] += 3.0 * rows.FOCUS_HALF_LIFE_S
    #: THE DISCRIMINATING QUANTITY is the comparison, not a threshold: the
    #: survivor's level is six half-lives old and the retired key's is three, so a
    #: rule that keeps the survivor's and a rule that keeps the higher one give
    #: different answers here, which is the whole fixture.
    assert moment.focus_of("id:Ryan") < moment.focus_of("anon:ab")
    assert moment_mod.band(moment.focus_of("id:Ryan")) == rows.FOCUS_BAND_SILENT
    stale, travelling = moment.focus_of("id:Ryan"), moment.focus_of("anon:ab")
    migration_row(store, key="id:Ryan", retired_from="anon:ab")
    task._apply_migrations()
    #: THE LEVEL THAT TRAVELS IS THE DECAYED ONE, because what moves is the
    #: stored triple (value at the last raise, reason, instant) and not a number
    #: re-stamped as if the raise had just happened: a migration is bookkeeping
    #: about a key, never a reason for `F` to go up. 135's three restart faults
    #: were each a level aged against the wrong clock, and this is the same claim.
    assert moment.focus_of("id:Ryan") == travelling > stale
    assert moment.focus_of("anon:ab") == 0.0


def test_THE_MIGRATION_DRAIN_ADOPTS_THE_PRESENT_and_never_replays_history(store):
    """A cursor of zero would replay every migration the store has ever held.

    Fourteen in an evening and 426 `was_key` rows all-time on this box, so a
    replay would move levels around for people who left hours ago -- which is
    `presence.newest_id`'s own reason, in a second consumer.
    """
    #: AN INJECTED CLOCK, so a level is exactly 1.0: `Moment`'s default is
    #: `time.monotonic` and the half-life decays it between two statements, which
    #: would make every assertion here an approximation of the thing being tested.
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    moment.note("anon:old", rows.FOCUS_RAISED_ADDRESSED)
    for _ in range(3):
        migration_row(store, key="id:Ryan", retired_from="anon:old")

    #: THE FIRST READ APPLIES NOTHING and lands the cursor on the newest row.
    assert task._apply_migrations() == 0
    assert task._seen_migration_id > 0
    assert moment.focus_of("anon:old") == 1.0, "history was replayed"
    #: A SECOND READ WITH NOTHING NEW is also a no-op, so the adopt is not a
    #: one-tick window that re-opens.
    assert task._apply_migrations() == 0

    #: AND A ROW LANDING AFTER THE ADOPT IS APPLIED.
    migration_row(store, key="id:Ryan", retired_from="anon:old")
    assert task._apply_migrations() == 1
    assert moment.focus_of("id:Ryan") == 1.0


def test_A_MIGRATION_TO_ITSELF_OR_FROM_NOTHING_IS_A_NO_OP(store):
    """The rows perception really writes include ones with no superseded name.

    `retired_from` is written only when the redirect table rewrote the key, so a
    row can carry neither it nor a differing `was_key`; and `key == was_key` is
    possible on a row a redirect already normalised. Neither may drop the level.
    """
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    arm_migrations(task, store)
    moment.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)

    migration_row(store, key="id:Ryan")
    migration_row(store, key="id:Ryan", was_key="id:Ryan")
    assert task._apply_migrations() == 0
    assert moment.focus_of("id:Ryan") == 1.0
    assert moment.migrate("id:Ryan", "id:Ryan") == 1.0
    assert moment.migrate("id:Ryan", "") == 1.0
    #: A migration FROM a key holding nothing leaves the survivor alone.
    assert moment.migrate("id:Ryan", "anon:never") == 1.0


def test_AN_UNREADABLE_LEDGER_COSTS_THE_TICK_NOTHING(store):
    """A reading never costs a tick: the drain returns 0 and the tick goes on.

    The focus map is in memory and the levels are already there; a drain that
    raised would take the gaze policy down with it.
    """
    moment = moment_mod.Moment(store)

    class _Broken:
        class _Conn:
            def execute(self, *a, **k):
                raise RuntimeError("the ledger is gone")

        _conn = _Conn()

        def get(self, *a, **k):
            return None

    task = moment_mod.MomentTask(_Broken(), moment)
    assert task._apply_migrations() == 0
    #: And the tick still runs: an empty scene, no people, no raise, no crash.
    assert task.tick() is None or True
