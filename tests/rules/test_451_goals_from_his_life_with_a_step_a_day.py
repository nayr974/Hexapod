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
from mind.nightly import Faculty, NightlyPool, inline_runner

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


def _ctx(gateway, day: _date, *, session: str = SESSION, **digest) -> Context:
    """The pool's context, the live session HANDED IN on it (`Digest.session_id`)."""
    return Context(target_date=day, data=dict(digest), gateway=gateway,
                   session_id=session)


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
    """Brief 450's row in its writer's shape (`mind.interests.empty_state`,
    `touch`): `{interests: [{topic, charge, status, ...}]}`, as a state row."""
    store.set("state", goals.INTERESTS_STATE, {"json": {"interests": [
        {"topic": topic, "charge": 0.8, "status": "active", "last": None,
         "evidence": []}]}}, writer="test")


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
                        _day_of_turn(turn),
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
    #: Something citable, so the pass runs and the three rows reach the check.
    _seed_interest(store, "the birds at his feeder")
    gateway = Gateway(_reply(_new("From the bench", f"t{bench['id']}"),
                             _new("From an impulse", f"t{social['id']}"),
                             _new("From its own reply", f"t{robot['id']}")))
    day = _day_of_turn(bench)
    out = goals.nightly(store, _ctx(gateway, day, events=["something happened"]), day,
                        his_sources=HIS_TURN_SOURCES)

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
    out = goals.nightly(store, _ctx(gateway, day), day)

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
        events=["he mentioned the feeder"]), day)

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
        #: BRIEF 497 (2): its own step, not the feeder-bird one: a newcomer
        #: whose purpose is a live goal's step is now refused.
        _reply(_new("Get steadier at answering briefly", token, about="self",
                    step="Draft three one-line answers to try when he next asks")),
        _reply(_new("Understand my own voice better", token, about="him"),
               _new("Notice more about how I feel", token, about="self"),
               _new(TITLE, token, about="him")))
    first = goals.nightly(store, _ctx(gateway, day, events=["a day"]), day)
    assert first["minted"] == 1 and first["meta_refused"] == 0, first

    second = goals.nightly(store, _ctx(gateway, day, events=["a day"]), day)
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
    #: BRIEF 497 (1): no step is taken on the question; the faculty is asked
    #: for an own-hand step to hold beside it instead.
    own = goals.prepare_daily_step(store, at)
    assert own is not None and own.writes_own and "The step to take now" not in own.user
    #: BRIEF 480 (2): a goal born with no step is not stepped: it is asked
    #: for its first step instead.
    _goal(store, at=at, title="A goal born with no step", step="")
    pass_ = goals.prepare_daily_step(store, at)
    assert pass_ is not None and pass_.writes_step and "The step to take now" not in pass_.user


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
    #: The same answer is not a second day's input (BRIEF 497 (1): the
    #: question goal is asked for an own-hand step instead).
    again = goals.prepare_daily_step(store, at + DAY_S)
    assert again is None or (again.writes_own and "FROM HIS ANSWER" not in again.user)


# ------------------------------------------------- (5) NEW_MAX


def test_NEW_MAX_IS_2_WITH_HIS_TURNS_PRESENT_and_1_without(store):
    """Three cited rows offered each night. MUTATION: make `new_max` return
    `NEW_MAX` always (1 and 1), or `NEW_MAX_WITH_HIS_TURNS` always (2 and 2)."""
    _seed_interest(store, "the birds at his feeder")
    day = _day_of(time.time())
    three = [_new("First thing", "i1"), _new("Second thing", "i1"),
             _new("Third thing", "i1")]
    without = goals.nightly(store, _ctx(Gateway(_reply(*three)), day), day)
    assert without["his_turns"] == 0 and without["minted"] == 1, without

    turn = _turn(store)
    day = _day_of_turn(turn)
    token = f"t{turn['id']}"
    three = [_new("Fourth thing", token), _new("Fifth thing", token),
             _new("Sixth thing", token)]
    gateway = Gateway(_reply(*three))
    with_turns = goals.nightly(store, _ctx(gateway, day), day)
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


# ------------------------------------------- the live session is handed in


def test_THE_SESSION_IS_HANDED_IN_and_the_environment_is_never_read(store, monkeypatch):
    """A pass handed no session reads no turns -- even with `BRAIN_SESSION_ID`
    naming the session his turn is on -- and says why on its outcome.
    MUTATION: read the session from the environment, or default it here."""
    monkeypatch.setenv("BRAIN_SESSION_ID", SESSION)
    turn = _turn(store)
    day = _day_of_turn(turn)
    gateway = Gateway(_reply(_new(TITLE, f"t{turn['id']}")))
    out = goals.nightly(store, _ctx(gateway, day, session="", events=["birds"]), day)
    assert out["his_turns"] == 0 and out["his_turns_why"] == goals.NO_SESSION, out
    assert out["skipped"].startswith("no goals and nothing to mint from"), out
    assert gateway.calls == []


_SEEN: list[str] = []


def _probe(store, digest, day) -> dict:
    """A faculty that records the session its context carries."""
    _SEEN.append(digest.session_id)
    return {"ok": True}


def test_THE_POOL_HANDS_THE_SESSION_TO_EVERY_FACULTY(store):
    """`NightlyPool(session_id=)` reaches `Digest.session_id` by the inline
    runner and by the spawned child's own constructor (`_child`). MUTATION:
    drop the pool's `session_id` from the context it builds."""
    from mind import nightly as nightly_mod

    _SEEN.clear()
    probe = Faculty(name="probe451", run=_probe, timeout_s=10.0, order=1)
    pool = NightlyPool(faculties=[probe], runner=inline_runner(), session_id="live-451")
    pool.run(store, target_date=_day_of(time.time()), resume=False)
    assert _SEEN == ["live-451"]

    class Conn:
        def __init__(self) -> None:
            self.sent: list = []

        def send(self, item) -> None:
            self.sent.append(item)

    conn = Conn()
    nightly_mod._child(conn, lambda: store, probe, {}, {}, {}, _day_of(time.time()),
                       "live-451")
    assert _SEEN == ["live-451", "live-451"] and conn.sent[0][1] is True, conn.sent


def test_THE_BRAIN_HANDS_ITS_OWN_SESSION_TO_THE_WINDOW(store, monkeypatch):
    """`build_nightly` passes `brain.config.session_id` to the pool, the value
    `Config.from_env` read once. MUTATION: build the window without it."""
    from types import SimpleNamespace

    from brain.scheduler import nightly as window_mod

    monkeypatch.setenv("BRAIN_NIGHTLY", "1")
    brain = SimpleNamespace(store=store, gateway=None,
                            config=SimpleNamespace(session_id="live-451"))
    window = window_mod.build_nightly(brain)
    assert window is not None and window.pool.session_id == "live-451"


# ------------------------------------------- 450's row, reconciled


def test_A_FADED_INTEREST_IS_NOT_A_SOURCE(store):
    """Only an ACTIVE entry with a positive charge is citable (450 fades an
    entry in place, never deleting it). MUTATION: drop the status test."""
    store.set("state", goals.INTERESTS_STATE, {"json": {"interests": [
        {"topic": "an old faded thing", "charge": 0.04, "status": "faded"},
        {"topic": "the birds at his feeder", "charge": 0.6, "status": "active"}]}},
        writer="test")
    sources = goals.mint_sources(store, _day_of(time.time()))
    assert [s["text"] for s in sources.values()] == ["the birds at his feeder"]


def test_THE_INTERESTS_ROW_IS_450S_ROW():
    """Held equal to brief 450's writer once it is in the tree."""
    interests = pytest.importorskip("mind.interests")
    assert goals.INTERESTS_STATE == interests.STATE
    assert goals.INTERESTS_MEMBER == interests.ITEMS_MEMBER
    assert goals.INTERESTS_ACTIVE == interests.ACTIVE


# ------------------------------------------- the brain's three edits


def test_THE_SELF_BLOCK_GOAL_LINE_NAMES_TODAYS_STEP_even_when_the_prelude_carries_it(store):
    """`self_block._goal` renders ` (today: ...)` from the row at read time,
    and a sealed prelude carrying the bare line does not swallow the news.
    MUTATION: drop the `step_today_clause` call in `_goal`."""
    from brain.context import self_block

    at = epoch(_turn(store)["ts"])
    goal = _goal(store, at=at)
    goals.record_daily_step(store, goal["id"], "Read about chickadees.", now=at)
    row = goals.load(store)
    bare = row["goal_line"]
    carried = f"## On my mind\n{bare}"
    ctx = self_block.Ctx(state={self_block.GOALS_KEY: row,
                                self_block.PRELUDE_TEXT_KEY: carried}, now=at)
    line = self_block._goal(ctx)
    assert line.startswith(bare + " (today: Read about chickadees.)"), line
    #: A robot-day later, the prelude's copy stands alone again.
    later = self_block.Ctx(state={self_block.GOALS_KEY: row,
                                  self_block.PRELUDE_TEXT_KEY: carried}, now=at + DAY_S)
    assert self_block._goal(later) == ""


def test_THE_IDLE_TICK_TAKES_THE_DAYS_ONE_STEP_through_the_reflective_harness(store):
    """`InnerLife._idle_goal_step` -> `_daily_goal_step` ->
    `ReflectiveJobs.run_goal_daily_step` -> `goals.apply_daily_step`, over the
    REAL client at the transport (`relief_bench`): with no enrichment goal
    open, the first idle tick of the robot-day steps the nightly goal, a tick
    past the refractory the same day does not, and the next day's does.
    MUTATION: drop the `_daily_goal_step` call (no tick steps the goal)."""
    import asyncio

    from brain.mind_loop import inner_life
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.turn import ManualClock, RunEngine

    from mind import daynotes
    from tests.rules import relief_bench
    from tests.rules.test_inner_life_research import ScriptedGateway

    anchor = epoch(_turn(store, "anchor", session=BENCH_SESSION)["ts"])
    start, _end = daynotes.note_day_bounds(_day_of(anchor), DEFAULT_TZ)
    goal = _goal(store, at=start + 3600.0)
    clock = {"t": start + 2 * 3600.0}
    engine = RunEngine(store=store, gateway=ScriptedGateway(*["DETAIL x | y | z"] * 4),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: clock["t"])
    transport, sent = relief_bench.engine(
        {"thought": "Birds, then.", "text": "Read about chickadees."},
        {"thought": "Again.", "text": "Read about juncos."})
    relief_bench.wire(loop, transport)
    faculty = inner_life.InnerLife(loop)

    first = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert first.get("goal_step", {}).get("advanced") is True, first
    assert len(sent) == 1 and STEP in json_text(sent[0])
    clock["t"] += 720.0   # past the 600 s refractory 483 removed: the day holds it
    second = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert not second.get("goal_step"), second
    assert len(sent) == 1
    clock["t"] += DAY_S
    third = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert third.get("goal_step", {}).get("advanced") is True, third
    notes = [e["note"] for e in goals.find(goals.load(store), goal["id"])["log"]]
    assert notes == [goals.STEPPED_PREFIX + "Read about chickadees.",
                     goals.STEPPED_PREFIX + "Read about juncos."]


def json_text(body: dict) -> str:
    import json

    return json.dumps(body)
