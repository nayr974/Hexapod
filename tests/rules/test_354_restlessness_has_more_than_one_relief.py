"""BRIEF 354: restlessness has more than one relief. `personality.md` 4.4.

**HIS WORDS ARE THE DESIGN** (RYAN-DECISIONS 135, 2026-10-31): "Music should
be one option to resolve its restlessness - what other options are it prompted
with? In my mind, it could research a random topic, go further in depth on a
curiosity, reflect on memories, play music, start a conversation, or perform
any other random enrichment activity like writing a poem or doing something
else."

**THE DEFECT, MEASURED LIVE AND DRIVEN HERE.** 344 asked `mind_relief` only
when `choose` picked MUSIC, and music's availability opens on the music knob:
with the knob off the robot never deliberated at all -- gx10-2's 18:30Z read
was `relief {asked: 0}`. `test_RESTLESS_WITH_THE_MUSIC_KNOB_OFF_...` is that
read, on a store.

**THE MODEL IS REACHED THROUGH THE REAL CLIENT, AND ONLY THE SOCKET IS
SCRIPTED** (`relief_bench`, 344's). The research pass runs through the REAL
`InnerLife.mull` and the REAL `RunEngine`, whose model transport is a scripted
`stream_turn` that counts every request; nothing reaches Tier B, Roon, the web
or the Pi. WHAT THE FIXTURES LEAVE UNPROVEN: whether the live model, given the
widened prompt and the per-tick schema, returns a schema-valid object and
picks something other than `watch` and `doze`. Only the first live pass after
gx10-1's restart settles that.

**NO DATE LITERAL.** Every instant is 344's `in_window`: the day off a row the
store stamped, the hour off his rule's own constant.

**BRIEF 370 SUPERSEDES THE ONE-SHOT DOERS** (decision 143): make, research,
go deeper and reflect now set out a GOAL with a plan, so this file's arms for
those four were rewritten to that behaviour (each renamed for what it now
pins) and reported in 370's DONE; the music, watch, doze, converse and
refusal arms are unedited.

**343's, 344's and 351's ARMS ARE UNEDITED AND GREEN**: the music path is
theirs. Every arm here was SEEN TO FAIL on the pre-354 tree (origin/main
`dd9ecb07f`'s `brain/src` and `mind/src`).
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from brain.mind_loop import activities as act
from brain.mind_loop import inner_life, reflective, route_effects
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import read_state, write_state

from mind import agenda, goals, relief
from mind import replay as replay_engine
from mind import residents as mind_residents
from tests.rules import relief_bench
from tests.rules.test_318_the_robot_has_its_own_business import quiet_scene
from tests.rules.test_343_music_he_stopped_stays_stopped import (
    Config,
    FakeMind,
    FakeRelay,
    RealTools,
    seed_last_played,
    seed_restless,
    seed_room,
)
from tests.rules.test_344_music_is_reached_for_not_executed import in_window
from tests.rules.test_inner_life_research import ScriptedGateway

TICK_S = 10.0
RESTLESS = 0.9


@dataclasses.dataclass
class Config354(Config):
    """343's config, plus the one field replay's prepare reads off the loop's
    real `MindConfig` (`session_id`), at that config's own default."""

    session_id: str = MindConfig.session_id


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 never has a brain store."""
    with Store.open(tmp_path / "bench-354.db") as handle:
        yield handle


def answer(choice: str, *, topic: str = "", text: str = "",
           why: str = "it would settle me",
           thought: str = "Restless. Something of my own, then.",
           plan: list[str] | None = None) -> dict[str, Any]:
    """An answer in the widened schema's own shape (370: and its plan)."""
    return {"thought": thought, "choice": choice, "music_type": "none",
            "music_query": "", "topic": topic, "text": text, "why": why,
            "plan": list(plan or [])}


#: BRIEF 370: a goal's plan, two to four steps.
PLAN = ["the question", "the looking", "what I conclude"]


def build(store: Any, now: float, *replies: dict[str, Any] | None,
          music: bool = False, reading: Any = None, refuse: bool = False,
          config: reflective.ReflectiveConfig | None = None,
          ) -> tuple[act.Activities, RealTools, list[dict[str, Any]]]:
    """One robot: the activity layer, the REAL reflective faculty and client
    (socket scripted), 343's real Roon executors. `music` is the knob."""
    mind = FakeMind(store=store, clock=now, config=Config354(activities_music=music),
                    asleep=lambda: False, rest_depth=lambda: 0.0,
                    inner_life=reading)
    transport, sent = relief_bench.engine(*replies, refuse=refuse)
    relief_bench.wire(mind, transport, config=config)
    tools = RealTools()
    relay = FakeRelay()
    task = act.Activities(mind, gaze_set=relay.set, gaze_read=relay.read, tool=tools)
    return task, tools, sent


def seed(store: Any, now: float) -> None:
    seed_last_played(store, now)
    seed_room(store, now)
    seed_restless(store, now, level=RESTLESS)


def damp_reading(store: Any, now: float) -> None:
    """Reading just ran, so the arithmetic does not choose it on its own and
    the restless term reaches past watching (344's read arm, the same row)."""
    write_state(store, act.STATE, {"activity": None, "last": {act.READ: now - 60.0}},
                writer="test.354")


async def tick(task: act.Activities, store: Any, when: float) -> dict[str, Any]:
    task.mind.clock = when
    seed_room(store, when)
    out = await task.tick()
    await relief_bench.settle(task)
    return out


def rows(store: Any, event: str) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", where={"source": act.LEDGER_SOURCE},
                           order="id asc", limit=500):
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


def turns(store: Any) -> int:
    return len(store.query("turns", limit=1000))


def relief_items(store: Any) -> list[dict[str, Any]]:
    return [i for i in (agenda.load(store).get("items") or ())
            if i.get("origin") == relief.ORIGIN]


class Reader:
    """The REAL inner life over a real `MindLoop` and `RunEngine`; the model's
    transport is `ScriptedGateway`, which counts every request it is sent."""

    def __init__(self, store: Any, now: float, reply: str = "NOTE looked it up") -> None:
        self.gateway = ScriptedGateway(reply)
        engine = RunEngine(store=store, gateway=self.gateway,
                           broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                           merge_window_s=0.0)
        loop = MindLoop(store=store, gateway=None, engine=engine,
                        config=MindConfig(enabled=True, inner_life=True),
                        clock=lambda: now)
        self.faculty = inner_life.InnerLife(loop)

    def wire(self) -> Any:
        return self.faculty

    def wire_text(self) -> str:
        sent = self.gateway.requests
        return "\n".join(str(getattr(m, "content", m)) for r in sent for m in r.messages)


def pass_rows(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query(
        "ledger", where={"source": inner_life.LEDGER_SOURCE}, order="id asc", limit=200)
        if isinstance(r.get("json"), dict)
        and r["json"].get("event") == inner_life.LEDGER_EVENT and r["json"].get("run_id")]


# ---------------------------------------- 1. the ask is about restlessness


@pytest.mark.asyncio
async def test_RESTLESS_WITH_THE_MUSIC_KNOB_OFF_ASKS_ONCE_AND_OFFERS_NO_MUSIC(store):
    """Build step (1), the 18:30Z read. MUTATION (pre-354): music's
    availability opens on the knob, so `choose` never picks MUSIC and nothing
    is asked -- `sent == []`."""
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, answer("nothing"))
    r = await task.readings(now)
    assert act.music_refusal(r) == "the music knob is off"
    first = await tick(task, store, now)
    assert first["status"] == "deliberating" and first.get("asked") is True
    assert len(sent) == 1 and task.relief["asked"] == 1
    body = sent[0]
    prompt = body["messages"][1]["content"]
    assert "Music is not available now: the music knob is off" in prompt, (
        "the clause's OWN text, one line")
    assert "Music you could put on" not in prompt, (
        "no candidates are offered with music closed")
    enum = body["response_format"]["json_schema"]["schema"]["properties"]["choice"]["enum"]
    assert act.MUSIC not in enum, "a closed door is not a word it can answer with"
    #: and the other answers are all there, research and making among them
    assert {"research", "make", "converse", "watch", "doze", "nothing"} <= set(enum)
    #: asked ONCE: the next tick consumes it, and inside the refractory nothing more
    for step in (1, 2, 3):
        await tick(task, store, now + step * TICK_S)
    assert len(sent) == 1 and roon_calls(tools) == []


def roon_calls(tools: RealTools) -> list[str]:
    return [n for n in tools.order() if n.startswith("roon_")]


def test_THE_ENUM_PER_TICK_IS_PINNED_TO_THE_SET():
    """Build step (3): the schema's `choice` enum is HIS set, and per tick it
    is that set less music when music is closed -- and `SCHEMA` itself while
    it is open (344's request arm holds that equality, unedited). MUTATION
    (pre-354): the set is 344's five and there is no `schema_for`."""
    assert relief.SCHEMA["properties"]["choice"]["enum"] == list(relief.CHOICES) == [
        "music", "read", "watch", "doze", "nothing",
        "research", "curiosity", "remember", "converse", "make",
        #: BRIEF 928: exploring, last.
        "explore"]
    assert relief.schema_for(relief.CHOICES) == relief.SCHEMA
    closed = relief.schema_for([c for c in relief.CHOICES if c != relief.MUSIC])
    assert closed["properties"]["choice"]["enum"] == [
        c for c in relief.CHOICES if c != relief.MUSIC]
    assert relief.SCHEMA["properties"]["choice"]["enum"][0] == "music", (
        "schema_for returned a copy; the constant is untouched")
    for field in ("topic", "text"):
        assert field in relief.SCHEMA["required"]


@pytest.mark.asyncio
async def test_A_CHOICE_THE_TICK_DID_NOT_OFFER_IS_REFUSED_AND_COUNTED(store):
    """The enum keeps a closed music out of the model's mouth; the socket here
    answers music anyway, and the answer is refused as `not_offered`, counted,
    and never followed: no `roon_` call, the tick falls through."""
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, relief_bench.music("Neil Young"))
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "started" and out["activity"] == act.WATCH
    assert out["relief"]["choice"] is None and out["relief"]["not_offered"] == act.MUSIC
    assert roon_calls(tools) == []
    assert task.relief["refused"] == 1 and task.relief["chose_music"] == 0
    assert task.health()["relief_choices"]["not_offered"] == 1


# --------------------------------------------------- 2. the doers, one each


@pytest.mark.asyncio
async def test_RESEARCH_SETS_OUT_A_GOAL_ON_ITS_TOPIC(store):
    """**BRIEF 370 SUPERSEDES THIS ARM'S ONE-SHOT DOER** (decision 143): a
    `research` answer no longer starts a reading pass at once -- it mints ONE
    enrichment goal with the plan it named, and its steps come later. The
    doer is named on the row; no reading request, no `roon_` call."""
    now = in_window(store)
    seed(store, now)
    quiet_scene(store, now)
    damp_reading(store, now)
    reader = Reader(store, now)
    topic = "why kettles hum before they boil"
    #: BRIEF 372 (reported conflict, the one edit to this arm): a research
    #: plan must mark a step that READS or it is refused, so the answer marks
    #: "the looking"; the mark comes off the stored plan, which is still PLAN.
    marked = [PLAN[0], f"{relief.READ_MARK} {PLAN[1]}", PLAN[2]]
    task, tools, sent = build(store, now, answer("research", topic=topic, plan=marked),
                              reading=reader.wire())
    r = await task.readings(now)
    assert act.AVAILABLE[act.READ](r), "the research budget is free"
    assert (await tick(task, store, now))["status"] == "deliberating"
    assert "research" in sent[0]["messages"][1]["content"]
    out = await tick(task, store, now + TICK_S)
    assert out["relief"]["choice"] == "research" and out["relief"]["declined"] is None
    (goal,) = goals.load(store)["goals"]
    #: BRIEF 916 (b): research mints a PROJECT of its own (its stages come
    #: from the plan call), no longer an enrichment goal with this plan.
    assert goal["title"] == topic and goal["kind"] == "project"
    assert not goals.is_enrichment(goal) and not goal.get("plan")
    assert reader.gateway.requests == [] and pass_rows(store) == []
    assert roon_calls(tools) == [] and len(sent) == 1
    note = rows(store, act.EVENT_RELIEF)[-1]
    assert note["choice"] == "research" and note["topic"] == topic
    assert note["doer"] == act.RELIEF_DOERS["research"] and note["declined"] is None
    assert task.health()["relief_choices"]["by_choice"]["research"] == {
        "chose": 1, "acted": 1, "declined": 0}


@pytest.mark.asyncio
async def test_CURIOSITY_SETS_OUT_A_GOAL_ON_THE_ARMED_ONE_IT_NAMED(store):
    """`curiosity` names ONE of the armed curiosities the prompt offered, by
    its id; since 370 the goal it sets out on carries that topic's key."""
    now = in_window(store)
    seed(store, now)
    quiet_scene(store, now)
    damp_reading(store, now)
    question = "why does the skylight tick at dusk"
    key = route_effects.note_curiosity(store, question, now=now, why="test.354", rests_on="guess")
    assert key
    reader = Reader(store, now)
    task, tools, sent = build(store, now, answer("curiosity", topic="c1", plan=PLAN),
                              reading=reader.wire())
    await tick(task, store, now)
    prompt = sent[0]["messages"][1]["content"]
    assert f"c1: {question}" in prompt, "the armed curiosity is offered by its id"
    out = await tick(task, store, now + TICK_S)
    assert out["relief"]["choice"] == "curiosity" and out["relief"]["declined"] is None
    (goal,) = goals.load(store)["goals"]
    assert goal["topic_key"] == key and goal["title"] == question
    assert rows(store, act.EVENT_RELIEF)[-1]["topic"] == "c1"
    assert roon_calls(tools) == [] and reader.gateway.requests == []

@pytest.mark.asyncio
async def test_A_CURIOSITY_THAT_WAS_NOT_OFFERED_IS_REFUSED_AND_NEVER_FOLLOWED(store):
    """An answer naming a curiosity the prompt did not offer: refused,
    counted `not_offered`, and the read path is never entered."""
    now = in_window(store)
    seed(store, now)
    quiet_scene(store, now)
    damp_reading(store, now)
    route_effects.note_curiosity(store, "why does the skylight tick", now=now, rests_on="guess")
    reader = Reader(store, now)
    task, _tools, _sent = build(
        store, now, answer("curiosity", topic="what the neighbours are cooking"),
        reading=reader.wire())
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["relief"]["choice"] is None
    assert out["relief"]["not_offered"] == "curiosity"
    assert out.get("activity") != act.READ or task._reading is None
    assert reader.gateway.requests == [] and pass_rows(store) == []
    assert task.health()["relief_choices"]["not_offered"] == 1
    assert task.relief["refused"] == 1


@pytest.mark.asyncio
async def test_A_CURIOSITY_NO_LONGER_ARMED_IS_DECLINED_AND_NOT_DONE(store):
    """THE FOURTH STATE: it chose an armed curiosity, and by the landing it
    was resolved. The doer DECLINES -- the row says so, `declined` counts it,
    nothing is read, and the tick falls through as 344 built it."""
    now = in_window(store)
    seed(store, now)
    quiet_scene(store, now)
    damp_reading(store, now)
    key = route_effects.note_curiosity(store, "why does the skylight tick", now=now,
                                       rests_on="guess")
    reader = Reader(store, now)
    task, _tools, _sent = build(store, now, answer("curiosity", topic="c1", plan=PLAN),
                                reading=reader.wire())
    await tick(task, store, now)
    row = store.get("state", key)["json"]
    store.set("state", key, {"json": {**row, "status": "resolved"}}, writer="test.354")
    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "started" and out["activity"] == act.WATCH
    assert out["relief"]["choice"] == "curiosity"
    assert "no longer armed" in out["relief"]["declined"]
    assert reader.gateway.requests == []
    assert task.health()["relief_choices"]["by_choice"]["curiosity"] == {
        "chose": 1, "acted": 0, "declined": 1}


@pytest.mark.asyncio
async def test_REMEMBER_SETS_OUT_A_GOAL_AND_RUNS_NO_FACULTY(store):
    """**BRIEF 370 SUPERSEDES 354's REMEMBER ARMS**: reflecting is a goal now,
    so a `remember` answer mints one with its plan -- replay is not run on
    demand, whatever its refractory says -- and with no faculty due,
    `remember` is still not offered at all (354's offer rule, unchanged)."""
    now = in_window(store)
    seed(store, now)
    mind_residents.stamp(store, "replay", now - replay_engine.REFRACTORY_S - 1.0)
    off = reflective.ReflectiveConfig(reverie=False)
    task, _tools, sent = build(store, now, answer(
        "remember", topic="the rain last week", plan=PLAN), config=off)
    await tick(task, store, now)
    assert "remember -- turn over your memories" in sent[0]["messages"][1]["content"]
    out = await tick(task, store, now + TICK_S)
    assert out["relief"]["choice"] == "remember" and out["relief"]["declined"] is None
    (goal,) = goals.load(store)["goals"]
    assert goal["enrichment"] == "remember" and goal["title"] == "the rain last week"
    assert "replay" not in task.mind.reflective.counters and len(sent) == 1
    later = now + relief.REFRACTORY_S + 2 * TICK_S
    mind_residents.stamp(store, "replay", later - 1.0)
    task2, _t, sent2 = build(store, later, answer("nothing"), config=off)
    seed_restless(store, later, level=RESTLESS)
    await tick(task2, store, later)
    assert "remember --" not in sent2[0]["messages"][1]["content"]



@pytest.mark.asyncio
async def test_CONVERSE_IS_ONE_BID_WITH_NO_SPEECH_AND_NO_TURNS_ROW(store):
    """A BID ONLY: exactly one agenda item of origin `relief`, carrying the
    robot's own sentence, through the agenda's own writer -- and against the
    real write paths, no `turns` row, no tool call, no second model call."""
    now = in_window(store)
    seed(store, now)
    sentence = "the rain on the skylight last night, and whether he heard it"
    task, tools, sent = build(store, now, answer("converse", topic=sentence))
    turns_before = turns(store)
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["relief"]["choice"] == "converse" and out["relief"]["declined"] is None
    (item,) = relief_items(store)
    assert item["why"] == sentence and item["origin"] == "relief"
    created = [r for r in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                                      limit=500)
               if (r.get("json") or {}).get("event") == agenda.EVENT_CREATED]
    assert [c["json"]["origin"] for c in created] == ["relief"]
    assert turns(store) == turns_before, "no turns row: the inner voice never speaks"
    assert tools.order() == [] and len(sent) == 1
    assert task.health()["relief_choices"]["by_choice"]["converse"]["acted"] == 1


@pytest.mark.asyncio
async def test_MAKE_SETS_OUT_A_GOAL_AND_NOTHING_IS_SPOKEN(store):
    """**BRIEF 370 SUPERSEDES THIS ARM** (decision 143): `make` no longer
    writes a finished piece at once. It mints ONE goal with its plan -- no
    `mind.made` row, nothing offered yet -- and no `turns` row, no tool call."""
    now = in_window(store)
    seed(store, now)
    why = "making something would use the restlessness up"
    task, tools, sent = build(store, now, answer(
        "make", topic="the kettle at dusk", why=why, plan=PLAN))
    turns_before = turns(store)
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["relief"]["choice"] == "make" and out["relief"]["declined"] is None
    assert rows(store, act.EVENT_MADE) == []
    (goal,) = goals.load(store)["goals"]
    assert goal["title"] == "the kettle at dusk" and goal["motivation"] == why
    assert relief_items(store) == [], "nothing is offered for an unfinished goal"
    assert turns(store) == turns_before and tools.order() == [] and len(sent) == 1
    assert task.health()["relief_choices"]["by_choice"]["make"]["acted"] == 1


@pytest.mark.asyncio
async def test_THE_LAST_THING_IT_MADE_IS_IN_THE_NEXT_PROMPT(store):
    """Build step (3)'s context line: the prompt says what it made last --
    since 370, the finished goal's `mind.made` row."""
    now = in_window(store)
    seed(store, now)
    poem = "One note, held."
    made = goals.create_enrichment(store, choice="make", title="a note", why="",
                                   plan=PLAN, now=now)
    for i, text in enumerate(("a held note", "one note", poem)):
        goals.record_step(store, made["id"], text, now=now + i)
    later = now + relief.REFRACTORY_S + 2 * TICK_S
    task2, _t, sent2 = build(store, later, answer("nothing"))
    seed_restless(store, later, level=RESTLESS)
    await tick(task2, store, later)
    assert f"the last thing you made: {poem}" in sent2[0]["messages"][1]["content"]


# --------------------------------------------------------- 3. the surfaces


def test_THE_HEALTH_BLOCK_CARRIES_A_COUNTER_PER_CHOICE(store):
    """`/health.mind.activities.relief_choices`: every choice in the set, each
    with chose / acted / declined, beside `relief` (whose seven keys 344
    pins) -- and `not_offered`."""
    now = in_window(store)
    task, _tools, _sent = build(store, now)
    block = task.health()["relief_choices"]
    assert set(block["by_choice"]) == set(relief.CHOICES)
    for tally in block["by_choice"].values():
        assert tally == {"chose": 0, "acted": 0, "declined": 0}
    assert block["not_offered"] == 0


@pytest.mark.asyncio
async def test_THE_FOUR_STATES_STAY_FOUR_WITH_MUSIC_OFF(store):
    """Not asked, asked-and-unreachable, asked-and-chose, chose-and-declined:
    each its own word on the row and the counters, on one robot, knob off."""
    now = in_window(store)
    seed(store, now)
    mind_residents.stamp(store, "replay", now - replay_engine.REFRACTORY_S - 1.0)
    off = reflective.ReflectiveConfig(reverie=False)
    task, _tools, sent = build(store, now, None, refuse=True, config=off)

    #: (a) ASKED, UNREACHABLE
    await tick(task, store, now)
    a = await tick(task, store, now + TICK_S)
    assert a["relief"]["outcome"] == reflective.UNREACHABLE and a["relief"]["choice"] is None
    #: (b) NOT ASKED: inside the retry floor
    b = await tick(task, store, now + 2 * TICK_S)
    assert b["relief"]["declined"] == reflective.UNREACHABLE and len(sent) == 1

    #: (c) ASKED, CHOSE make -- and (d) its doer DECLINED. BRIEF 370: make
    #: is a goal; with one open whose step is inside its retry floor at the
    #: landing (483: the step has no refractory; an unreachable step's floor
    #: holds it), the doer declines (354's remember arm, superseded).
    made = goals.create_enrichment(store, choice="make", title="a poem", why="",
                                   plan=PLAN, now=now)
    assert made is not None
    transport, sent2 = relief_bench.engine(answer("make"), answer("converse",
                                                                  topic="the rain"))
    task.mind.reflective.gateway = relief_bench.gateway(transport)
    later = now + reflective.RETRY_S + 1.0
    await tick(task, store, later)
    mind_residents.stamp_attempt(store, goals.STEP_NAME, later + 1.0, error="test.354")
    d = await tick(task, store, later + TICK_S)
    assert d["relief"]["choice"] == "make" and d["relief"]["declined"]
    #: (e) ASKED, CHOSE converse, ACTED -- past the relief refractory
    past = later + TICK_S + relief.REFRACTORY_S + 1.0
    await tick(task, store, past)
    e = await tick(task, store, past + TICK_S)
    assert e["relief"]["choice"] == "converse" and e["relief"]["declined"] is None

    notes = [(x["outcome"], x["choice"], bool(x.get("declined")))
             for x in rows(store, act.EVENT_RELIEF)]
    assert notes == [(reflective.UNREACHABLE, None, False),
                     (reflective.RAN, "make", True),
                     (reflective.RAN, "converse", False)]
    by = task.health()["relief_choices"]["by_choice"]
    assert by["make"] == {"chose": 1, "acted": 0, "declined": 1}
    assert by["converse"] == {"chose": 1, "acted": 1, "declined": 0}
    assert task.relief["refused"] == 1 and task.counters["relief_declined"] >= 1
    assert read_state(store, act.STATE) is not None
