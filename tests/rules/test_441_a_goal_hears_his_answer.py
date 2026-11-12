"""Brief 441: a goal hears his answer.

438's finding 5: the Atlas Sound goal was raised twice and he answered the
first time, yet its nightly note read "No progress made on messaging Ryan.":
the raise left nothing on the goal's `log` and his reply was never attached,
so the nightly pass read a goal that had never been spoken.

Every instant here is derived from the row the test seeded: `turns.ts` is
stamped by the store, so a raise is placed before the clock and each turn's
own stamp is read back; no date literal.
"""

from __future__ import annotations

import time

import pytest
from brain.row_keys import HIS_TURN_SOURCES
from brain.social import perform
from brain.store import Store
from mind.common import epoch, iso

from mind import agenda, cooling, goals

SESSION = "reachy"
TITLE = "Find out whether he likes Atlas Sound"
STEP = "Message Ryan about Atlas Sound the next time he is in the room"
SPOKEN = "Have you ever listened to Atlas Sound?"
ANSWER = "Who's Atlas sound? I don't even know if I have them in the library."
RUN_ID = "run-441-raise"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _goal(store, *, at: float, step: str = STEP) -> dict:
    state = goals.empty_state()
    goal = goals.mint(state, title=TITLE, now=at, next_step=step)
    assert goal is not None
    goals.save(store, state, now=at)
    return goal


def _goal_row(store) -> dict:
    return goals.load(store)["goals"][0]


def _robot_turn(store) -> dict:
    """The robot's spoken turn, as the engine writes it: the run's own id."""
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "source": "social", "text": SPOKEN,
                                     "run_id": RUN_ID}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _his_turn(store, text: str = ANSWER) -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _raise(store, goal: dict, *, at: float) -> dict:
    """The goal's agenda item, raised IN WORDS through perform's two spoken-raise sites."""
    item = agenda.Item(subject=str(goal["id"]), origin=goals.ORIGIN, target=None,
                       best_moment=goals.BEST_MOMENT, why="goal",
                       topic_key=cooling.topic_key(str(goal["title"])))
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    decision = {"agenda_id": item.ident(), "origin": goals.ORIGIN,
                "subject": str(goal["id"]), "why": "goal"}
    assert perform._mark_raised(store, decision, at=at, session_id=SESSION)
    assert perform._stamp_goal_raise(store, decision, at=at, said=SPOKEN,
                                     run_id=RUN_ID) is not None
    return decision


def _collect(store, raised: float) -> None:
    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0,
                   his_sources=HIS_TURN_SOURCES)


def test_A_SPOKEN_GOAL_RAISE_APPENDS_ITS_LOG_ENTRY_with_the_spoken_turns_id(store):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    robot = _robot_turn(store)
    _raise(store, goal, at=raised)

    log = _goal_row(store)["heard"]
    assert log == [{"at": iso(raised), "note": f"raised with him: {SPOKEN}",
                    "turn": int(robot["id"])}], log


def test_HIS_REPLY_20_S_LATER_APPENDS_HIS_WORDS_through_the_same_join(store):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    _robot_turn(store)
    _raise(store, goal, at=raised)
    #: the wiring: the one response check the raise armed names the goal
    pending = agenda.load(store).get(cooling.PENDING_KEY) or []
    assert [p.get("goal") for p in pending] == [goal["id"]], pending
    his = _his_turn(store)
    gap = epoch(his["ts"]) - raised
    assert 15.0 <= gap <= 30.0, gap

    _collect(store, raised)

    log = _goal_row(store)["heard"]
    assert [e["note"] for e in log] == [f"raised with him: {SPOKEN}", f"he said: {ANSWER}"]
    assert log[-1] == {"at": iso(epoch(his["ts"])), "note": f"he said: {ANSWER}",
                       "turn": int(his["id"])}


def test_NO_REPLY_LEAVES_THE_RAISE_ALONE_on_the_log(store):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    _robot_turn(store)
    _raise(store, goal, at=raised)

    _collect(store, raised)

    log = _goal_row(store)["heard"]
    assert [e["note"] for e in log] == [f"raised with him: {SPOKEN}"], log


def test_A_REPLY_PAST_THE_MINUTE_IS_NOT_HIS_ANSWER_TO_THE_GOAL(store):
    raised = time.time() - 90.0
    goal = _goal(store, at=raised - 3600.0)
    _robot_turn(store)
    _raise(store, goal, at=raised)
    his = _his_turn(store, "mm, go on")
    assert epoch(his["ts"]) - raised > cooling.ASKED_WINDOW_S

    _collect(store, raised)

    assert [e["note"] for e in _goal_row(store)["heard"]] == [f"raised with him: {SPOKEN}"]


def test_THE_RENDERED_GOAL_SHOWS_BOTH_ENTRIES_and_answered_beside_a_tell_him_step(store):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    robot = _robot_turn(store)
    _raise(store, goal, at=raised)
    his = _his_turn(store)
    _collect(store, raised)

    text = goals.current_goals_str(goals.load(store))
    assert f"{iso(raised)} raised with him: {SPOKEN} (turn {robot['id']})" in text, text
    assert f"{iso(epoch(his['ts']))} he said: {ANSWER} (turn {his['id']})" in text, text
    assert f"next: {STEP} [answered]" in text, text
    #: and it is the nightly pass's own prompt that carries it
    user = goals.nightly_messages(goals.load(store), None)[1]["content"]
    assert f"he said: {ANSWER}" in user and "[answered]" in user


def test_ANSWERED_IS_NOT_WRITTEN_without_a_reply_or_beside_a_step_that_tells_him_nothing(store):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    _robot_turn(store)
    _raise(store, goal, at=raised)
    _collect(store, raised)
    assert "[answered]" not in goals.current_goals_str(goals.load(store))

    state = goals.load(store)
    state["goals"][0]["next_step"] = "Listen to one Atlas Sound album tonight"
    state["goals"][0]["log"].append({"at": iso(raised + 5.0), "note": f"he said: {ANSWER}",
                                     "turn": 7})
    text = goals.current_goals_str(state)
    assert f"he said: {ANSWER} (turn 7)" in text
    assert "[answered]" not in text


def test_PROGRESS_AND_LAST_PROGRESSED_ARE_UNCHANGED_by_a_raise_with_a_reply(store):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    before = _goal_row(store)
    _robot_turn(store)
    _raise(store, goal, at=raised)
    _his_turn(store)
    _collect(store, raised)

    after = _goal_row(store)
    #: 444 (4): the two entries live on `heard`, not on the nightly `log`.
    assert len(after["heard"]) == 2 and after["log"] == []
    assert after["progress"] == before["progress"]
    assert after["last_progressed"] == before["last_progressed"]
    assert after.get("progress_note", "") == before.get("progress_note", "")


@pytest.mark.parametrize(("turn", "text"), [
    (0, ANSWER), (-3, ANSWER), ("14476", ANSWER), (True, ANSWER), (14476, ""), (14476, "   "),
])
def test_HEARD_REFUSES_A_BAD_TURN_OR_NO_WORDS_at_its_boundary(store, turn, text):
    raised = time.time() - 20.0
    goal = _goal(store, at=raised - 3600.0)
    assert goals.heard(store, goal["id"], text, turn=turn, at=raised) is None
    assert _goal_row(store)["log"] == [] and not _goal_row(store).get("heard")
