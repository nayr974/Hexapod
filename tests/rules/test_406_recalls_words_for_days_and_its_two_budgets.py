"""BRIEF 406: recall's words for days, and its two budgets.

`docs/architecture/personality.md` 3.6 (the tool loop) and 7.2 (the
autobiography), `docs/rules/turn-latency-invariants.md`. 403's two questions,
ruled by the planning session 2026-11-08 05:38Z:

* TWO BUDGETS, ONE RULE. A whole-day answer is Tier A prefill on the turn that
  asked. His conversation (`turns.source` voice or web) gets 6,000 tokens,
  every other turn -- the inner life on `reachy-iv`, which made 402 of the 410
  calls of the last 7 days, a bench, a caller that never said -- gets 2,500.
* THE ROBOT'S WORDS FOR DAYS. `today`, `yesterday`, `the day before
  yesterday`, `N days ago`, `this week`, `last week` are direct lookups like a
  date, resolved on the ROBOT's day (04:00 to 04:00 in its zone).

NO DATE LITERAL: the seeded days come from the box's clock and every expected
day is read back off the seeded rows, so `make test-clock`'s shifted runs
exercise the same arms. The hour is set through `memory._wall_clock`, the
tool's one clock seam.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.app import Brain, Config
from brain.context.blocks import approx_tokens
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, Turn
from mind.common import DEFAULT_TZ

from mind import episodic
from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_tool_loop import ScriptedGateway, call, make_engine, text, tool

aio = pytest.mark.asyncio
ZONE = ZoneInfo(DEFAULT_TZ)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def calendar_today() -> _dt.date:
    return _dt.datetime.now(ZONE).date()


def tools() -> dict[str, Any]:
    cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=())
    return {t.name: t for t in memory_tool.build(cfg)}


async def recall(store, *, session: str = "reachy", turn_source: str | None = "voice",
                 **args) -> dict[str, Any]:
    #: The field is 406's; on the pre-406 tree the words arms run without it,
    #: so they are seen to fail on the lookup itself, not on the constructor.
    known = "turn_source" in ToolContext.__dataclass_fields__
    ctx = ToolContext(store=store, session_id=session, run_id="run-406",
                      **({"turn_source": turn_source} if known else {}))
    return await tools()["recall_memory"].executor(args, ctx)


def seed(store, *episodes: dict[str, Any]) -> list[str]:
    """Seed the days and answer their dates, oldest first, as stored."""
    state = episodic.empty_state()
    state["episodes"] = [{"beats": [], "salience": 0.4, **e} for e in episodes]
    episodic.save(store, state)
    return sorted(str(e["date"]) for e in episodic.load(store)["episodes"])


def at(monkeypatch, day: _dt.date, hour: int, minute: int = 0) -> None:
    """The robot's wall clock reads `hour:minute` on `day`, in its own zone."""
    moment = _dt.datetime.combine(day, _dt.time(hour, minute), tzinfo=ZONE)
    monkeypatch.setattr(memory_tool, "_wall_clock", lambda: moment, raising=False)


def dates(got: dict[str, Any]) -> list[str]:
    return [m.split(" · ")[0].split("\n")[0] for m in got["memories"]]


def recall_rows(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", {"source": "memory"}, order="id asc")
            if r["json"].get("event") == "recall_memory"]


# --------------------------------------------------------------------------
# (1) two budgets, one rule
# --------------------------------------------------------------------------


def heavy_days(store, n: int = 12) -> list[str]:
    """`n` days of about 1,000 tokens each, a month back."""
    from brain.context.blocks import WORDS_PER_TOKEN

    words = int(1000 * WORDS_PER_TOKEN)
    base = calendar_today() - _dt.timedelta(days=40)
    return seed(store, *({"date": (base + _dt.timedelta(days=i)).isoformat(),
                          "summary": " ".join([f"w{i}"] * words)} for i in range(n)))


def kept_under(store, days: list[str], budget: int) -> int:
    """How many of `days`, newest first, fit `budget` -- the first always."""
    state = {str(e["date"]): e for e in episodic.load(store)["episodes"]}
    used, kept = 0, 0
    for d in reversed(days):
        cost = approx_tokens(memory_tool._render_day(d, state[d]))
        if kept and used + cost > budget:
            break
        used, kept = used + cost, kept + 1
    return kept


@aio
async def test_A_VOICE_TURN_IS_CUT_AT_6000_AND_AN_INNER_TURN_AT_2500_ON_ONE_STORE(store):
    days = heavy_days(store)

    voice = await recall(store, kind="day", since=days[0], until=days[-1])
    inner = await recall(store, session="reachy-iv", turn_source=None,
                         kind="day", since=days[0], until=days[-1])

    assert voice["found"] == kept_under(store, days, 6000), voice["found"]
    assert inner["found"] == kept_under(store, days, 2500), inner["found"]
    assert inner["found"] < voice["found"] < len(days)
    assert voice["cut_days"] == len(days) - voice["found"]
    assert inner["cut_days"] == len(days) - inner["found"]
    assert "6000-token budget" in voice["note"]
    assert "2500-token budget" in inner["note"]
    #: the call's own row says which budget it was given
    assert [r["budget"] for r in recall_rows(store)] == [6000, 2500]


@aio
async def test_A_WEB_TURN_IS_HIS_AND_A_ROBOT_STARTED_ONE_IS_NOT(store):
    days = heavy_days(store)
    web = await recall(store, turn_source="web", kind="day", since=days[0], until=days[-1])
    social = await recall(store, turn_source="social", kind="day",
                          since=days[0], until=days[-1])

    assert web["found"] == kept_under(store, days, 6000)
    assert social["found"] == kept_under(store, days, 2500)


def test_THE_TWO_NUMBERS_ARE_NAMED_ONCE():
    assert memory_tool.RECALL_STORY_BUDGET_TURN_TOKENS == 6_000
    assert memory_tool.RECALL_STORY_BUDGET_INNER_TOKENS == 2_500
    assert not hasattr(memory_tool, "RECALL_STORY_BUDGET_TOKENS"), "403's single 10k is gone"
    assert memory_tool.story_budget("voice") == 6_000
    assert memory_tool.story_budget(None) == 2_500


def test_HEALTH_READS_BOTH_BUDGETS_FROM_THE_RUNNING_CHILD():
    brain = Brain(Config(prompts_root="prompts", tier_a_url=OFFLINE_TIER_A))

    budgets = brain.health()["tools"]["recall_budgets"]

    assert budgets == {"turn": 6000, "inner": 2500, "turn_sources": ["voice", "web"]}


@aio
async def test_THE_ENGINE_HANDS_THE_TOOL_THE_TURN_S_SOURCE(store):
    """`ToolContext.turn_source` is `engine._turn_source(run.turn)`: his voice
    turn reads `voice`, the inner voice's (no channel) reads None."""
    seen: list[Any] = []

    async def peek(args, ctx):
        seen.append(ctx.turn_source)
        return "ok"

    registry = ToolRegistry([tool("peek", peek, read_only=True)])
    gateway = ScriptedGateway([[call("peek")], text("done"), [call("peek")], text("done")])
    engine, _ = make_engine(store, gateway, ManualClock(1_000.0), registry)
    await engine.submit(Turn(text="what did we do", session_id="reachy", via="voice"))
    await engine.settle()
    await engine.submit(Turn(text="(thinking)", session_id="reachy-iv", via=None,
                             trigger="inner", read_only=True))
    await engine.settle()

    assert seen == ["voice", None]


# --------------------------------------------------------------------------
# (2) the robot's words for days
# --------------------------------------------------------------------------


@aio
async def test_YESTERDAY_AT_0330_IS_THE_DAY_BEFORE_THE_ROBOT_S_DAY(store, monkeypatch):
    """At 03:30 the robot is still in the calendar's yesterday, so ITS
    yesterday is two calendar days back -- not the calendar's."""
    anchor = calendar_today() - _dt.timedelta(days=5)
    robot_day, before = seed(
        store,
        {"date": (anchor - _dt.timedelta(days=2)).isoformat(), "summary": "the one he means"},
        {"date": (anchor - _dt.timedelta(days=1)).isoformat(), "summary": "still today"},
    )[::-1]
    calendar_day = _dt.date.fromisoformat(robot_day) + _dt.timedelta(days=1)

    at(monkeypatch, calendar_day, 3, 30)
    got = await recall(store, query="yesterday", kind="day")
    assert dates(got) == [before], got["memories"]
    assert recall_rows(store)[-1]["direct"] is True

    #: the control: past 04:00 the robot's day has turned
    at(monkeypatch, calendar_day, 4, 30)
    assert dates(await recall(store, query="Yesterday?", kind="day")) == [robot_day]


@aio
async def test_LAST_WEEK_IS_THE_PREVIOUS_ISO_WEEK(store, monkeypatch):
    today = calendar_today() - _dt.timedelta(days=21)
    monday = today - _dt.timedelta(days=today.weekday() + 7)
    seeded = seed(store, *({"date": (monday + _dt.timedelta(days=k)).isoformat(),
                            "summary": f"offset {k}"} for k in (-1, 0, 6, 7)))
    week_before, first, last, this_monday = seeded

    at(monkeypatch, today, 12)
    got = await recall(store, query="last week", kind="day")

    assert dates(got) == [last, first], got["memories"]
    assert episodic._iso_week(first) == episodic._iso_week(last)
    assert episodic._iso_week(week_before) != episodic._iso_week(first)
    assert this_monday not in dates(got)


@pytest.mark.parametrize("word, back", [
    ("today", 0), ("the day before yesterday", 2), ("3 days ago", 3),
    ("four days ago", 4), ("a day ago", 1), ("on yesterday", 1),
])
@aio
async def test_EACH_WORD_IS_A_DIRECT_LOOKUP_OF_ITS_DAY(store, monkeypatch, word, back):
    today = calendar_today() - _dt.timedelta(days=30)
    seeded = seed(store, *({"date": (today - _dt.timedelta(days=k)).isoformat(),
                            "summary": f"back {k}"} for k in range(6)))
    want = seeded[::-1][back]

    at(monkeypatch, today, 12)
    got = await recall(store, query=word, kind="day")

    assert dates(got) == [want], (word, got["memories"])


@aio
async def test_THIS_WEEK_IS_MONDAY_TO_TODAY(store, monkeypatch):
    today = calendar_today() - _dt.timedelta(days=30)
    monday = today - _dt.timedelta(days=today.weekday())
    seeded = seed(store, *({"date": (monday + _dt.timedelta(days=k)).isoformat(),
                            "summary": f"from monday {k}"}
                           for k in range(-1, today.weekday() + 1)))

    at(monkeypatch, today, 12)
    got = await recall(store, query="this week", kind="day")

    assert dates(got) == seeded[1:][::-1]


@aio
async def test_A_WEEKDAY_COUNTS_FROM_THE_ROBOT_S_DAY_TOO(store, monkeypatch):
    """403's weekday rule on 406's clock: at 01:00 the robot's day is the
    calendar's yesterday, and that weekday names the one a week before it."""
    anchor = calendar_today() - _dt.timedelta(days=20)
    week_ago, robot_day = seed(
        store, {"date": (anchor - _dt.timedelta(days=7)).isoformat(), "summary": "a week back"},
        {"date": anchor.isoformat(), "summary": "the robot's today"})

    at(monkeypatch, _dt.date.fromisoformat(robot_day) + _dt.timedelta(days=1), 1)
    name = _dt.date.fromisoformat(robot_day).strftime("%A")
    assert dates(await recall(store, query=name, kind="day")) == [week_ago]


def test_THE_DESCRIPTION_NAMES_YESTERDAY_AND_NOTHING_ELSE_MOVES():
    built = tools()["recall_memory"]
    assert "a date, a weekday or a word like yesterday is a direct lookup." in built.description
    assert built.description == memory_tool.RECALL_DESCRIPTION_NO_STORY.replace(
        " Not on every turn:", f" {memory_tool.RECALL_NOTES_CLAUSE} Not on every turn:")


# --------------------------------------------------------------------------
# (3) the On-my-mind re-seal floor is 15 minutes, not two hours
# --------------------------------------------------------------------------


@aio
async def test_TWO_CHANGES_TEN_MINUTES_APART_RESEAL_ONCE_AND_A_THIRD_AT_16_RESEALS_AGAIN(store):
    """His question, "why at most every two hours?": the floor is 900 s now.
    The minutes are the brief's own figures, not the constant, so the arm
    fails on the 7200 s floor it replaces."""
    import time

    from brain.context.mind_reseal import ON_MY_MIND_RESEAL_MIN_S

    from mind import curiosity
    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
        _clocked,
        converse,
        sealed_brain,
    )

    brain = sealed_brain(store)
    converse(store, brain, run="r406")
    clock = _clocked(brain)
    now = time.time()

    curiosity.add(store, "Why is the hallway light on at noon?", now=now)
    first = await brain.mind_reseal.tick()
    assert first and first["ok"], first

    clock.t += 10 * 60
    curiosity.add(store, "Who left the umbrella by the door?", now=now + 600)
    assert await brain.mind_reseal.tick() is None, "ten minutes is inside the floor"
    assert brain.mind_reseal.reseals == 1

    clock.t += 6 * 60
    curiosity.add(store, "What is the bird on the fence called?", now=now + 960)
    again = await brain.mind_reseal.tick()
    assert again and again["ok"], again
    assert brain.mind_reseal.reseals == 2
    assert ON_MY_MIND_RESEAL_MIN_S == 900.0
    assert brain.health()["prelude"]["on_my_mind"]["reseal_min_s"] == 900.0
