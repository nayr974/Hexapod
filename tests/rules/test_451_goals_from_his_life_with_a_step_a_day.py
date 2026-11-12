"""Brief 451: goals from his life, with a step a day.

Decision 170 and the initiative read's map item 3: a goal was minted from the
robot's own day summary, events, themes and intentions and never from his
words; the digest echoed the goals back as "## Working toward" so the next pass
read its own output; a goal was only raised, once per three days, with no step
between raises.

EVERY DAY HERE IS DERIVED FROM THE ROW THE TEST SEEDED. `turns.ts` is stamped
by the store, so the pass's target date is the robot-day of the seeded turn's
own stamp, read back; a test with no turn takes the robot-day of a clock
reading made in the same call. No date literal.

Every goal is `goals.mint`'s or the pass's own, and a store double is not used:
the store is the real one, as in 441's file.
"""

from __future__ import annotations

import time
from datetime import date as _date
from typing import Any

import pytest
from brain.row_keys import HIS_TURN_SOURCES
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch
from mind.nightly import Digest as Context

from mind import goals, reach_out

SESSION = "reachy"
BENCH_SESSION = "bench-451"
HIS_WORDS = "I keep meaning to learn the names of the birds at the feeder."
TITLE = "Learn the birds that come to his feeder"
STEP = "Read about the five most common feeder birds in his region tonight"
DAY_S = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    """The pool's gateway handle, stubbed. `mind/nightly.py`'s signature."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"messages": messages, "schema": schema, "consumer": consumer})
        return self.replies.pop(0)


def _turn(store, text: str = HIS_WORDS, *, session: str = SESSION, role: str = "user",
          source: str = "voice") -> dict:
    turn_id = store.append("turns", {"session_id": session, "role": role,
                                     "source": source, "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _day_of(at: float) -> _date:
    """The robot-day (04:00 to 04:00 local) this instant falls in."""
    return _date.fromisoformat(reach_out.robot_day(at, DEFAULT_TZ))


def _day_of_turn(row: dict) -> _date:
    return _day_of(epoch(row["ts"]))


def _ctx(gateway, day: _date, **digest) -> Context:
    return Context(target_date=day, data=dict(digest), gateway=gateway)


def _new(title: str, *cites: str, about: str = "him", step: str = STEP) -> dict:
    return {"title": title, "kind": "practice", "horizon": "near",
            "motivation": "he said it and it stayed", "next_step": step,
            "cites": list(cites), "about": about}


def _reply(*new: dict) -> dict:
    return {"update": [], "new": list(new), "focus": ""}


def _refused_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": goals.LEDGER_SOURCE}, limit=50)
    return [r["json"] for r in rows if r["json"].get("event") == goals.REFUSED_EVENT]


def _user(gateway: Gateway) -> str:
    return next(m["content"] for m in gateway.calls[0]["messages"] if m["role"] == "user")


def _goal(store, *, at: float, title: str = TITLE, step: str = STEP) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=title, now=at, next_step=step)
    assert goal is not None
    goals.save(store, state, now=at)
    return goal


def _seed_interest(store, topic: str) -> None:
    """Brief 450's row, whose writer is not on main: the documented entry shape
    `{topic, charge, last, evidence[]}`, written as a state row."""
    store.set("state", goals.INTERESTS_STATE, {"json": {"interests": [
        {"topic": topic, "charge": 0.8, "last": None, "evidence": []}]}}, writer="test")


# ------------------------------------------------- (1) the citation


def test_A_GOAL_CITING_HIS_TURN_IS_MINTED_and_one_citing_nothing_is_REFUSED(store):
    """MUTATION IT REDS ON: drop the `cited` check in `nightly` (both rows mint
    and no `goals.refused` row is written)."""
    turn = _turn(store)
    token = f"t{turn['id']}"
    gateway = Gateway(_reply(_new("Something from my own day summary"),
                             _new(TITLE, token)))
    out = goals.nightly(store, _ctx(gateway, _day_of_turn(turn),
                                    day_summary="a day", events=["he talked about birds"]),
                        _day_of_turn(turn), session=SESSION,
                        his_sources=HIS_TURN_SOURCES)

    assert out["minted"] == 1 and out["refused"] == 1, out
    assert out["his_turns"] == 1, out
    state = goals.load(store)
    assert [g["title"] for g in state["goals"]] == [TITLE]
    goal = state["goals"][0]
    assert goal[goals.CITES_FIELD] == [token]
    assert goal[goals.FROM_FIELD] == [{"kind": goals.CITE_TURN, "ref": turn["id"]}]
    refused = _refused_rows(store)
    assert len(refused) == 1 and refused[0]["count"] == 1 and refused[0]["uncited"] == 1
    #: His words are the pass's FIRST input, with the turn's id beside them.
    user = _user(gateway)
    assert f"[{token}] {HIS_WORDS}" in user
    assert user.index(HIS_WORDS) < user.index("Day:")


def test_ONLY_HIS_TURNS_ON_THE_LIVE_SESSION_ARE_CITABLE(store):
    """A bench session's turn, the social layer's `role='user'` row and the
    robot's own turn are not his words: none is rendered and none is a
    citation. MUTATION: drop the session or the source filter in `his_turns`."""
    bench = _turn(store, "bench words", session=BENCH_SESSION)
    social = _turn(store, "an impulse of the robot's own", source="social")
    robot = _turn(store, "the robot's reply", role="assistant", source="voice")
    gateway = Gateway(_reply(_new("From the bench", f"t{bench['id']}"),
                             _new("From an impulse", f"t{social['id']}"),
                             _new("From its own reply", f"t{robot['id']}")))
    day = _day_of_turn(bench)
    out = goals.nightly(store, _ctx(gateway, day, events=["something happened"]), day,
                        session=SESSION, his_sources=HIS_TURN_SOURCES)

    assert out["minted"] == 0 and out["refused"] == 3 and out["his_turns"] == 0, out
    assert "bench words" not in _user(gateway)
    assert "an impulse" not in _user(gateway)
    assert _refused_rows(store)[0]["count"] == 3


def test_THE_PAIR_IS_THE_BRAINS_PAIR():
    """`mind/` cannot import `brain/`: the duplicate is held equal here."""
    assert tuple(goals.HIS_SOURCES) == tuple(HIS_TURN_SOURCES)


# --------------------------------------- (2) interests, and no echo


def test_AN_INTEREST_IS_A_MINT_SOURCE(store):
    """MUTATION: drop the interests leg of `mint_sources` (the row is refused)."""
    _seed_interest(store, "the birds at his feeder")
    day = _day_of(time.time())
    gateway = Gateway(_reply(_new(TITLE, "i1")))
    out = goals.nightly(store, _ctx(gateway, day), day, session=SESSION)

    assert out["minted"] == 1 and out["refused"] == 0, out
    assert "[i1] the birds at his feeder" in _user(gateway)
    goal = goals.load(store)["goals"][0]
    assert goal[goals.FROM_FIELD][0]["kind"] == goals.CITE_INTEREST


def test_THE_RENDERED_INPUTS_CARRY_NO_WORKING_TOWARD_TEXT(store):
    """The digest's echo of the goals does not reach the pass; the goal is
    passed once, under `My current goals`. MUTATION: render the day summary
    and the intentions unfiltered (`_without_working_toward`, `_echoes`)."""
    turn = _turn(store)
    day = _day_of_turn(turn)
    goal = _goal(store, at=epoch(turn["ts"]))
    gateway = Gateway(_reply())
    goals.nightly(store, _ctx(
        gateway, day,
        day_summary=f"A quiet day.\n## Working toward\n- {goal['title']}\n",
        intentions=[goal["title"], "ask him how the garden is doing"],
        events=["he mentioned the feeder"]), day, session=SESSION)

    user = _user(gateway)
    assert "## Working toward" not in user
    assert "working toward" not in user.lower()
    assert user.count(goal["title"]) == 1
    assert user.index(goal["title"]) > user.index("My current goals:")
    assert "ask him how the garden is doing" in user


# ------------------------------------------------- (3) the meta cap


def test_A_SECOND_SELF_REFERENTIAL_GOAL_IS_REFUSED(store):
    """One goal about the robot itself is allowed and a second is refused,
    whether the model says `self` or only the title does. MUTATION: raise
    `goals.META_CAP`, or drop the title backstop in `about_self`."""
    turn = _turn(store)
    token = f"t{turn['id']}"
    day = _day_of_turn(turn)
    gateway = Gateway(
        _reply(_new("Get steadier at answering briefly", token, about="self")),
        _reply(_new("Understand my own voice better", token, about="him"),
               _new("Notice more about how I feel", token, about="self"),
               _new(TITLE, token, about="him")))
    first = goals.nightly(store, _ctx(gateway, day, events=["a day"]), day,
                          session=SESSION)
    assert first["minted"] == 1 and first["meta_refused"] == 0, first

    second = goals.nightly(store, _ctx(gateway, day, events=["a day"]), day,
                           session=SESSION)
    assert second["meta_refused"] == 2 and second["minted"] == 1, second
    active = goals.active_goals(goals.load(store))
    assert sum(1 for g in active if goals.about_self(g)) == goals.META_CAP == 1
    assert TITLE in [g["title"] for g in active]
    assert [r["meta"] for r in _refused_rows(store)] == [2]


# ------------------------------------------------- (4) a step a day


def test_AN_ACTIVE_GOAL_MINTS_ONE_STEP_A_DAY_and_no_second(store):
    """MUTATION: drop the `stepped_today` test in `record_daily_step` (the
    second step lands) or in `daily_step_goal` (a second pass is prepared)."""
    turn = _turn(store)
    at = epoch(turn["ts"])
    goal = _goal(store, at=at)

    pass_ = goals.prepare_daily_step(store, at)
    assert pass_ is not None and pass_.goal_id == goal["id"]
    assert STEP in pass_.user
    got = goals.apply_daily_step(store, at, {"thought": "ok", "text": "Read about chickadees."},
                                 pass_)
    assert got["advanced"] is True, got

    row = goals.load(store)["goals"][0]
    entry = row["log"][-1]
    assert entry["note"] == goals.STEPPED_PREFIX + "Read about chickadees."
    assert set(entry) == {"at", "note", "turn"}
    assert row[goals.STEP_DAY_FIELD] == reach_out.robot_day(at, DEFAULT_TZ)
    #: The nightly pass reads the step beside its own notes.
    assert "took a step: Read about chickadees." in goals.current_goals_str(goals.load(store))

    #: No second step the same robot-day, by either door.
    assert goals.prepare_daily_step(store, at + 60.0) is None
    again = goals.record_daily_step(store, goal["id"], "A second step.", now=at + 60.0)
    assert again["advanced"] is False and "already" in again["refused"]
    assert len(goals.load(store)["goals"][0]["log"]) == 1

    #: The next robot-day, the goal is due again.
    assert goals.prepare_daily_step(store, at + DAY_S) is not None


def test_A_GOAL_WITH_NO_DOABLE_STEP_TAKES_NONE(store):
    """A step that is telling him something is the agenda's raise, not a step
    taken alone; the fallback step names nothing to do."""
    at = epoch(_turn(store)["ts"])
    _goal(store, at=at, step="Ask Ryan which birds he has seen, when he is in the room")
    assert goals.prepare_daily_step(store, at) is None
    _goal(store, at=at, title="A goal born with no step", step="")
    assert goals.prepare_daily_step(store, at) is None


def test_HIS_ANSWER_ON_THE_HEARD_LIST_IS_THE_STEPS_INPUT(store):
    """MUTATION: drop `unused_answer` from `prepare_daily_step` (his words are
    not in the prompt and the tell-him step is never doable)."""
    first = _turn(store)
    at = epoch(first["ts"])
    goal = _goal(store, at=at, step="Ask Ryan which birds he has seen, when he is in the room")
    answer = _turn(store, "Mostly chickadees and a pair of juncos.")
    assert goals.heard(store, goal["id"], answer["text"], turn=answer["id"],
                       at=epoch(answer["ts"])) is not None

    pass_ = goals.prepare_daily_step(store, at)
    assert pass_ is not None
    assert "he said: Mostly chickadees and a pair of juncos." in pass_.user
    got = goals.apply_daily_step(store, at, {"thought": "", "text": "Noted his two birds."},
                                 pass_)
    assert got["advanced"] is True and got["from_answer"] is True, got
    entry = goals.load(store)["goals"][0]["log"][-1]
    assert entry["turn"] == answer["id"]
    #: The same answer is not a second day's input.
    assert goals.prepare_daily_step(store, at + DAY_S) is None


# ------------------------------------------------- (5) NEW_MAX


def test_NEW_MAX_IS_2_WITH_HIS_TURNS_PRESENT_and_1_without(store):
    """Three cited rows offered each night. MUTATION: make `new_max` return
    `NEW_MAX` always (1 and 1), or `NEW_MAX_WITH_HIS_TURNS` always (2 and 2)."""
    _seed_interest(store, "the birds at his feeder")
    day = _day_of(time.time())
    three = [_new("First thing", "i1"), _new("Second thing", "i1"),
             _new("Third thing", "i1")]
    without = goals.nightly(store, _ctx(Gateway(_reply(*three)), day), day,
                            session=SESSION)
    assert without["his_turns"] == 0 and without["minted"] == 1, without

    turn = _turn(store)
    day = _day_of_turn(turn)
    token = f"t{turn['id']}"
    three = [_new("Fourth thing", token), _new("Fifth thing", token),
             _new("Sixth thing", token)]
    gateway = Gateway(_reply(*three))
    with_turns = goals.nightly(store, _ctx(gateway, day), day, session=SESSION)
    assert with_turns["his_turns"] == 1 and with_turns["minted"] == 2, with_turns
    system = gateway.calls[0]["messages"][0]["content"]
    assert f"at most {goals.NEW_MAX_WITH_HIS_TURNS}" in system
    assert goals.NEW_MAX == 1 and goals.NEW_MAX_WITH_HIS_TURNS == 2


# ------------------------------------------------- (6) the Self block's clause


def test_THE_GOAL_LINE_NAMES_THE_STEP_TAKEN_TODAY_and_not_tomorrow(store):
    """MUTATION: drop the `stepped_today` test in `step_today_clause` (the
    clause still says today a robot-day later)."""
    at = epoch(_turn(store)["ts"])
    goal = _goal(store, at=at)
    assert goals.step_today_clause(goals.load(store), now=at) == ""
    goals.record_daily_step(store, goal["id"], "Read about chickadees.", now=at)

    state = goals.load(store)
    assert goals.step_today_clause(state, now=at) == " (today: Read about chickadees.)"
    line = goals.render_goal_line(state, now=at)
    assert line == f"Working toward: {TITLE} (next: {STEP}) (today: Read about chickadees.)"
    #: The stored line is bare: "today" is rendered at read time.
    assert state["goal_line"] == f"Working toward: {TITLE} (next: {STEP})"
    assert goals.step_today_clause(state, now=at + DAY_S) == ""
