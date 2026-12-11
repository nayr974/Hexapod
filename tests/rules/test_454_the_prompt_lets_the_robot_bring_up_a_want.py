"""Brief 454: the prompt lets the robot bring up a want.

`prompts/AGENTS.md` lets the robot raise a goal or a question ONLY when its
Self line shows " — a good moment to share/ask if it fits", and that suffix had
never rendered: it was gated on a `proactivity.reach_out` budget nothing wrote
(`self_block._goal`, `goals.render_goal_line`). The budget gets its writer
(`mind.reach_out`, counted by a spoken raise; brief 477: no cap, the fifth
condition is the gate's decayed pressure of what it said), the suffix renders
under five conditions, and the prompt's two contradictions go.

No date literal: every instant is today's local afternoon (or small hours) off
the clock, and each budget row's day is `reach_out.robot_day` of the instant
the test seeds it at.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import pathlib
import time

import pytest
from brain.context import self_block
from brain.context.blocks import ON_MY_MIND_INSTRUCTION, SELF_EXTRA_KEYS, SELF_LINES
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import perform
from brain.store import Store
from mind.common import DEFAULT_TZ, iso

from brain import row_keys as bk
from mind import agenda, cooling, goals, reach_out

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"
TITLE = "Learn his kettle"
STEP = "listen for the second click tonight"
HINT = "a good moment to share/ask if it fits"


def _zone():
    from zoneinfo import ZoneInfo

    return ZoneInfo(DEFAULT_TZ)


#: "Today" is read off the clock ONCE, at import, and every `_local()` derives
#: from it. Reading `time.time()` again per call let a run that crossed local
#: midnight see "today" move under `AFTERNOON` (computed at import): a real gate
#: went red at 23:57 to 00:00 MST. Still no date literal.
TODAY = _dt.datetime.fromtimestamp(time.time(), _zone()).date()


def _local(hour: int, minute: int = 0, *, days: int = 0) -> float:
    """`TODAY`'s local `hour:minute` (plus `days`): one today for every call."""
    day = TODAY + _dt.timedelta(days=days)
    return _dt.datetime.combine(day, _dt.time(hour, minute), _zone()).timestamp()


AFTERNOON = _local(14)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _goal(store, *, at: float) -> dict:
    state = goals.empty_state()
    goal = goals.mint(state, title=TITLE, now=at - 3600.0, next_step=STEP)
    assert goal is not None
    goals.save(store, state, now=at - 3600.0)
    return goal


def _rows(store, now: float, *, budget=None, **override) -> dict:
    """The Self block's rows with all five conditions holding at `now`."""
    rows = {
        #: BRIEF 943 (d): the Self block reads the goals' standing row.
        goals.STANDING_STATE: goals.load_standing(store),
        "mind.mood": {"valence": 0.3, "valence_baseline": 0.1},
        "mind.route": {},
        "room_now": {"ts": iso(now - 5.0), "identity_states": {"Ryan": "present"}},
        reach_out.STATE: budget if budget is not None else
        {"day": reach_out.robot_day(now), "used": 0},
    }
    rows.update(override)
    return rows


def _goal_line(rows: dict, now: float) -> str:
    lines = [ln for ln in self_block.compose(rows, now=now, tz=DEFAULT_TZ)
             if ln.startswith("Working toward:")]
    assert len(lines) == 1, lines
    return lines[0]


# ------------------------------------------------ (2) the five conditions


def test_THE_SUFFIX_RENDERS_WHEN_ALL_FIVE_HOLD(store):
    _goal(store, at=AFTERNOON)
    line = _goal_line(_rows(store, AFTERNOON), AFTERNOON)
    assert line == f"Working toward: {TITLE} (next: {STEP}) — {HINT}", line
    assert reach_out.SUFFIX == f" — {HINT}"


def _knocked(store, which: str) -> tuple[dict, float]:
    now = AFTERNOON
    if which == "present":
        return _rows(store, now, room_now={"ts": iso(now - 5.0),
                                           "identity_states": {"Ryan": "uncertain"}}), now
    if which == "stale_room":
        return _rows(store, now, room_now={"ts": iso(now - 3600.0),
                                           "identity_states": {"Ryan": "present"}}), now
    if which == "bright":
        return _rows(store, now, **{"mind.mood": {"valence": 0.1,
                                                   "valence_baseline": 0.1}}), now
    if which == "told_silent":
        return _rows(store, now, **{"mind.route": {"told_silent_at": now - 60.0}}), now
    if which == "quiet":
        small_hours = _local(2)
        return _rows(store, small_hours), small_hours
    if which == "pressed":
        #: BRIEF 477: lines just said, weighing past `HINT_PRESSURE`; the
        #: count is irrelevant (0 here).
        lines = [{"at": now - 30.0 - k, "ref": f"r{k}", "caller": "becoming"}
                 for k in range(3)]
        return _rows(store, now, budget={"day": reach_out.robot_day(now), "used": 0,
                                         "lines": lines}), now
    if which == "corrupt_budget":
        return _rows(store, now, budget={"day": reach_out.robot_day(now), "used": "x"}), now
    raise AssertionError(which)


@pytest.mark.parametrize("which", ["present", "stale_room", "bright", "told_silent",
                                   "quiet", "pressed", "corrupt_budget"])
def test_THE_SUFFIX_IS_ABSENT_WHEN_ANY_ONE_FAILS(store, which):
    _goal(store, at=AFTERNOON)
    rows, now = _knocked(store, which)
    line = _goal_line(rows, now)
    assert line == f"Working toward: {TITLE} (next: {STEP})", line
    assert HINT not in line


def test_A_TOLD_SILENT_DAMPER_PAST_ITS_FLOOR_NO_LONGER_HIDES_IT(store):
    _goal(store, at=AFTERNOON)
    rows = _rows(store, AFTERNOON, **{"mind.route": {"told_silent_at": AFTERNOON - 3 * 3600.0}})
    assert _goal_line(rows, AFTERNOON).endswith(HINT)


def test_THE_HINT_SITS_ON_THE_SELF_LINE_EVEN_WHEN_THE_PRELUDE_CARRIES_THE_GOAL(store):
    """404's one owner yields to the hint; without it the line is still dropped."""
    _goal(store, at=AFTERNOON)
    carried = "## On my mind\n" + goals.load(store)["goal_line"]
    rows = _rows(store, AFTERNOON, **{self_block.PRELUDE_TEXT_KEY: carried})
    assert _goal_line(rows, AFTERNOON).endswith(HINT)
    rows = _rows(store, AFTERNOON, room_now={}, **{self_block.PRELUDE_TEXT_KEY: carried})
    assert not any(ln.startswith("Working toward:")
                   for ln in self_block.compose(rows, now=AFTERNOON, tz=DEFAULT_TZ))


def test_RENDER_GOAL_LINE_CARRIES_THE_SUFFIX_ON_HINT_AND_THE_STORED_LINE_IS_BARE(store):
    _goal(store, at=AFTERNOON)
    state = goals.load(store)
    assert goals.render_goal_line(state, hint=True).endswith(reach_out.SUFFIX)
    assert goals.render_goal_line(state) == state["goal_line"]
    assert HINT not in state["goal_line"]


def test_EVERY_ROW_THE_HINT_READS_IS_IN_THE_READ_SET():
    read_set = {key for key, _ in SELF_LINES} | set(SELF_EXTRA_KEYS)
    for key in (reach_out.STATE, reach_out.MOOD_KEY, reach_out.ROUTE_KEY, reach_out.ROOM_KEY):
        assert key in read_set, key


# ------------------------------------------- (1) the budget and its writers


async def _speaks(engine, store, **kw):
    """`l4.words` for a run that SPEAKS (brief 472: the spend is in `_words`)."""
    return {"admitted": True, "reason": "", "text": "Have you heard it click?",
            "run_id": "run-454"}


def _spoken_raise(store, decision: dict, *, at: float) -> dict:
    """BRIEF 472: a raise IN WORDS goes through `perform`, whose words path
    spends the budget before the words run (the post-speech sites spend none)."""
    from brain.social import l4, rows

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(l4, "words", _speaks)
        out = asyncio.run(perform.perform({**decision, "act": True,
                                           "rung": rows.RUNG_WORDS},
                                          store=store, speech_enabled=True, now=at))
    assert out["performed"] is True, out
    return out


def _agenda_raise(store, subject: str, *, at: float, origin: str = "becoming",
                  arm_check: bool = True) -> dict:
    item = agenda.Item(subject=subject, origin=origin, target=None, why=origin)
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    decision = {"agenda_id": item.ident(), "origin": origin, "subject": subject,
                "why": origin}
    if arm_check:
        _spoken_raise(store, decision, at=at)
    else:
        #: TASK 355's take-up: his turn, marked off the conversation, no spend.
        assert perform._mark_raised(store, decision, at=at, session_id=SESSION,
                                    arm_check=False)
    return decision


def _goal_raise(store, goal: dict, *, at: float) -> None:
    """A goal raised IN WORDS through perform's words path."""
    item = agenda.Item(subject=str(goal["id"]), origin=goals.ORIGIN, target=None,
                       best_moment=goals.BEST_MOMENT, why="goal",
                       topic_key=cooling.topic_key(str(goal["title"])))
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    decision = {"agenda_id": item.ident(), "origin": goals.ORIGIN,
                "subject": str(goal["id"]), "why": "goal"}
    _spoken_raise(store, decision, at=at)
    assert goals.find(goals.load(store), str(goal["id"]))["last_raised_at"]


def _stored(store):
    row = store.get("state", reach_out.STATE)
    return None if not row else row.get("json")


def _counted(store):
    held = _stored(store)
    return None if held is None else {k: held.get(k) for k in ("day", "used")}


def _hint(store, now: float) -> bool:
    return reach_out.hint(_rows(store, now, budget=_stored(store) or None), now=now,
                          room_fresh_s=360.0, tz=DEFAULT_TZ)


def test_A_SPOKEN_RAISE_INCREMENTS_USED_and_the_fourth_has_no_hint(store):
    goal = _goal(store, at=AFTERNOON)
    assert _stored(store) is None
    assert _hint(store, AFTERNOON), "no raise yet: the hint shows"

    _agenda_raise(store, "what he is turning into", at=AFTERNOON)
    assert _counted(store) == {"day": reach_out.robot_day(AFTERNOON), "used": 1}
    assert "cap" not in _stored(store)
    assert _hint(store, AFTERNOON + 1.0)

    _goal_raise(store, goal, at=AFTERNOON + 60.0)
    assert _stored(store)["used"] == 2, "a goal's raise through both sites counts once"
    assert _hint(store, AFTERNOON + 61.0)

    _agenda_raise(store, "the window thread", at=AFTERNOON + 120.0)
    assert _stored(store)["used"] == 3
    #: BRIEF 477: three lines just said weigh past `HINT_PRESSURE`: no licence
    #: for a fourth now (the pressure, not the count; it comes back by decay)
    assert not _hint(store, AFTERNOON + 121.0)
    assert HINT not in _goal_line(_rows(store, AFTERNOON + 121.0, budget=_stored(store)),
                                  AFTERNOON + 121.0)


def test_A_GOALS_RAISE_SPENDS_ONE_and_goals_raised_itself_spends_none(store):
    goal = _goal(store, at=AFTERNOON)
    #: BRIEF 472: `goals.raised` runs AFTER the words; the spend was before.
    assert goals.raised(store, str(goal["id"]), now=AFTERNOON, said="Heard it?") is not None
    assert _stored(store) is None
    _goal_raise(store, goal, at=AFTERNOON + 1.0)
    assert _stored(store)["used"] == 1


def test_A_TAKE_UP_OF_A_WORDLESS_BID_SPENDS_NOTHING(store):
    _agenda_raise(store, "a glance he answered", at=AFTERNOON, arm_check=False)
    assert _stored(store) is None


def test_THE_NEXT_ROBOT_DAY_RESETS_THE_COUNT_and_the_hint_is_back_by_decay(store):
    for k in range(3):
        _agenda_raise(store, f"item {k}", at=AFTERNOON + k)
    assert not _hint(store, AFTERNOON + 10.0)
    #: 03:59 the next morning is still this robot-day; 04:00 is the next one
    assert reach_out.robot_day(_local(3, 59, days=1)) == reach_out.robot_day(AFTERNOON)
    assert reach_out.robot_day(_local(4, 0, days=1)) != reach_out.robot_day(AFTERNOON)

    tomorrow = _local(14, days=1)
    assert _hint(store, tomorrow), "yesterday's lines have decayed by today"
    _agenda_raise(store, "a new day's item", at=tomorrow)
    assert _counted(store) == {"day": reach_out.robot_day(tomorrow), "used": 1}


# ------------------------------------------------------------ (6) /health


def test_HEALTH_MIND_GOALS_CARRIES_THE_BUDGET_AND_THE_HINT(store):
    _goal(store, at=AFTERNOON)
    _agenda_raise(store, "what he is turning into", at=AFTERNOON)
    mind = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, prompts_root="prompts"),
                    clock=lambda: AFTERNOON + 1.0)
    block = mind.health()["goals"]
    assert set(block) == set(bk.HEALTH_MIND_GOALS_KEYS) == {"enabled", "reach_out"}
    out = block["reach_out"]
    assert out["budget"] == {"day": reach_out.robot_day(AFTERNOON), "used": 1}
    assert out["pressure"] > 0.0, out
    assert set(out["conditions"]) == set(reach_out.CONDITIONS)
    assert out["hint"] is False and out["conditions"]["present"] is False
    assert bk.HEALTH_MIND in bk.HEALTH_WRITES and "reach_out" not in bk.HEALTH_WRITES


# ---------------------------------------------------- (3)(4) the prompt text


def _read(name: str) -> str:
    return (REPO / "prompts" / name).read_text(encoding="utf-8")


def test_AGENTS_HAS_NO_NO_TOOL_FOR_ARMING_SENTENCE_and_names_intend():
    text = _read("AGENTS.md")
    assert "no tool for arming" not in text.lower()
    intentions = text.split("## Intentions", 1)[1].split("\n## ", 1)[0]
    assert "`intend`" in intentions


def test_TOOLS_CAMERA_SECTION_NAMES_THE_THIRD_REASON_and_AGENTS_agrees():
    tools = _read("TOOLS.md")
    camera = tools.split("**Three reasons to call it, and no others:**", 1)[1]
    camera = camera.split("**Do not call it to decorate an answer.**", 1)[0]
    third = camera.split("\n3. ", 1)[1]
    #: BRIEF 613: "At most once per turn" was a bound nothing keeps; gone.
    assert "open question or goal" in third and "once per turn" not in third
    assert "Two reasons to call it" not in tools
    curiosity = _read("AGENTS.md").split("## Curiosity", 1)[1].split("\n## ", 1)[0]
    assert "one look is one step on it" in curiosity and "`camera`" in curiosity
    assert "at most once a turn" not in curiosity


def test_THE_CAMERA_TOOL_DESCRIPTION_AGREES():
    from brain.tools import camera

    assert "Three reasons to call it" in camera.DESCRIPTION
    assert "open question or goal" in camera.DESCRIPTION


def test_EVERY_QUOTE_OF_THE_HINT_IN_AGENTS_IS_THE_RENDERED_SUFFIX():
    text = _read("AGENTS.md")
    assert "worth asking if it fits" not in text
    assert text.count(HINT) >= 2


def test_ON_MY_MIND_LETS_A_QUESTION_OR_GOAL_BE_RAISED_UNDER_THE_HINT():
    text = ON_MY_MIND_INSTRUCTION
    assert "it is not permission to do it now" in text
    assert "A question or goal here I may raise once, briefly" in text and HINT in text
    assert "otherwise it waits" in text
