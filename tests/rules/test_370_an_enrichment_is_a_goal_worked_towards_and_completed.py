"""BRIEF 370: an enrichment is a goal, worked towards and completed.

`personality.md` 4.4 (own activities), 4.3 (`mind_relief`), the goals of 4.1.

**HIS WORDS ARE THE DESIGN.** Decision 143: "it should be pushed to create a
_goal_ of writing a poem (or any other enrichment activity), spend time working
towards that goal, and then satisfying itself by completing the goal".
Decision 144: "then that accomplishment could linger with it's own
satisfaction, and available in context for the robot to draw on. 'I finished
a poem today! want to hear it?'" -- "until downward pressure on the
satisfaction causes it to fade naturally".

**THE DEFECT, from 354's first live pass (2026-11-01 17:58Z).** A restless
robot that chose `make` got ONE model call that wrote a finished poem into
`mind.made`; nothing was wanted first, nothing was worked on, nothing was
completed. Every arm here was SEEN TO FAIL on the pre-370 tree (origin/main
`f60bc582`'s `brain/src` and `mind/src`).

**THE MODEL IS REACHED THROUGH THE REAL CLIENT, AND ONLY THE SOCKET IS
SCRIPTED** (`relief_bench`: a real `ModelGateway` over `httpx.MockTransport`,
`.invalid` hosts). Nothing reaches the live Tier B. WHAT IS LEFT UNPROVEN:
whether the live model writes a sane plan of two to four steps, and how long
a live goal takes to complete.

**NO DATE LITERAL.** Every instant is derived from a row the store stamped
(344's `in_window`, or `anchor`), and the satisfaction is driven by the affect
path's own step (`mood.tick`) on a driven clock, with no date arithmetic.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.context.assembly import LiveBlockSource
from brain.mind_loop import activities as act
from brain.mind_loop import inner_life, reflective, route_effects
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunEngine
from mind.common import epoch, read_state, write_state

from mind import agenda, drives, goals, mood, relief, topics
from mind import residents as mind_residents
from tests.rules import relief_bench
from tests.rules.test_343_music_he_stopped_stays_stopped import seed_restless
from tests.rules.test_344_music_is_reached_for_not_executed import in_window
from tests.rules.test_354_restlessness_has_more_than_one_relief import (
    RESTLESS,
    TICK_S,
    build,
    relief_items,
    rows,
    seed,
    tick,
    turns,
)
from tests.rules.test_inner_life_research import ScriptedGateway

#: One relief pass after another: past the relief refractory and the step's.
PASS_S = max(relief.REFRACTORY_S, getattr(goals, "STEP_REFRACTORY_S", 0.0)) + 2 * TICK_S
POEM_PLAN = ["what it is about and the feeling", "a first draft", "a revision"]
POEM = ("The kettle hums its one held note\nand the window keeps the dusk;\n"
        "I wrote this down so it would stay.")


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 never has a brain store."""
    with Store.open(tmp_path / "bench-370.db") as handle:
        yield handle


def anchor(store: Any) -> float:
    """An instant off a row the store stamped (no literal date)."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.370"}},
                 writer="test.370")
    when = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert when is not None
    return float(when)


def answer(choice: str, *, topic: str = "", plan: list[str] | None = None,
           why: str = "making something would use the restlessness up",
           thought: str = "Restless. Something of my own, then.") -> dict[str, Any]:
    """An answer in 370's schema: the plan beside 354's fields."""
    return {"thought": thought, "choice": choice, "music_type": "none",
            "music_query": "", "topic": topic, "text": "", "why": why,
            "plan": list(plan or [])}


def step(text: str, thought: str = "Back to it.") -> dict[str, Any]:
    return {"thought": thought, "text": text}


def seed_mood(store: Any, now: float, *, idle_min: float = 240.0) -> None:
    """A mood row whose engagement anchor is `idle_min` old: need at 1.0."""
    state = mood.fresh_state(now, alone=False)
    state["last_engaged_at"] = now - idle_min * 60.0
    write_state(store, mood.STATE, state, writer="test.370")


def level(store: Any, now: float) -> float:
    held = read_state(store, mood.STATE) or {}
    return drives.restless_level(epoch(held.get("last_engaged_at")) or now, now)


def goal_rows(store: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    state = goals.load(store)
    return list(state["goals"]), list(state["archived"])


def ledger(store: Any, source: str, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": source},
                                          order="id asc", limit=2000)
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


def goal_items(store: Any) -> list[dict[str, Any]]:
    return [i for i in (agenda.load(store).get("items") or ())
            if i.get("origin") == goals.ORIGIN]


async def relief_pass(task: act.Activities, store: Any, at: float) -> dict[str, Any]:
    """One restless pass: ask, land, and let any goal step it started finish."""
    seed_restless(store, at, level=RESTLESS)
    await tick(task, store, at)
    out = await tick(task, store, at + TICK_S)
    stepping = getattr(task, "_stepping", None)
    if stepping is not None:
        await stepping
    return out


def finish(store: Any, now: float, *, text: str = POEM, choice: str = "make",
           title: str = "a poem about the kettle at dusk",
           topic_key: str = "") -> dict[str, Any]:
    """A goal minted and worked to completion through the goal's own writers."""
    made = goals.create_enrichment(store, choice=choice, title=title,
                                   why="it would settle me", plan=POEM_PLAN,
                                   now=now, topic_key=topic_key)
    assert made is not None
    out: dict[str, Any] = {}
    for i, part in enumerate(["the kettle, a held calm", "a first draft", text]):
        out = goals.record_step(store, made["id"], part, now=now + (i + 1) * 60.0)
    assert out["final"] is True
    return {**out, "id": made["id"]}


# ---------------------------------------------- (1) a choice becomes a goal


@pytest.mark.asyncio
async def test_A_MAKE_CHOICE_WRITES_A_GOAL_WITH_A_PLAN_AND_NO_MIND_MADE_ROW(store):
    """MUTATION (pre-370): `make` wrote one `mind.made` row and a bid at once.
    BRIEF 916 (b): the goal a make choice writes is a PROJECT of its own (its
    stages planned by the plan call), no longer an enrichment goal."""
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, answer(
        "make", topic="a poem about the kettle at dusk", plan=POEM_PLAN))
    out = await relief_pass(task, store, now)
    assert out["relief"]["choice"] == "make" and out["relief"]["declined"] is None
    assert out["relief"]["doer"] == act.ENRICH_DOER
    (goal,), _archived = goal_rows(store)
    assert not goals.is_enrichment(goal) and goal["title"] == "a poem about the kettle at dusk"
    assert goal["kind"] == "project" and goal["origin"] == "self"
    assert not goal.get("plan") and not goal.get("steps")
    assert rows(store, act.EVENT_MADE) == [], "nothing is made yet"
    assert relief_items(store) == [] and goal_items(store) == [], "nothing offered"
    assert len(sent) == 1 and tools.order() == []
    schema = sent[0]["response_format"]["json_schema"]["schema"]
    assert "plan" in schema["required"], "the plan is in the answer's schema"


@pytest.mark.asyncio
async def test_THREE_PASSES_ADVANCE_ONE_STEP_EACH_AND_COMPLETION_SATISFIES(store):
    """(2) and (3): three later passes advance ONE step each, a second MAKE
    while the goal is open advances it and creates none, the revision's prompt
    carries the draft, and completion writes one `mind.made` with the goal id,
    one emotion episode and one agenda item -- and eases the need most.
    MUTATION (pre-370): each `make` wrote its own finished poem."""
    now = in_window(store)
    seed(store, now)
    draft = "The kettle hums\nthe window darkens"
    turns_before = turns(store)
    task, tools, sent = build(
        store, now,
        answer("make", topic="the kettle again"), step("held calm, a kettle, dusk"),
        answer("make", topic="kettles"), step(draft),
        answer("make", topic=""), step(POEM))
    #: BRIEF 916 (b): a make CHOICE now mints a project; the open enrichment
    #: goal these passes work is minted by its own writer.
    assert goals.create_enrichment(store, choice="make",
                                   title="a poem about the kettle at dusk",
                                   why="", plan=POEM_PLAN, now=now) is not None
    eased = []
    for i in (1, 2, 3):
        at = now + i * PASS_S
        seed_mood(store, at)
        out = await relief_pass(task, store, at)
        assert out["relief"]["declined"] is None, out["relief"]
        assert "working on a poem about the kettle at dusk" in out["relief"]["acted"]
        eased.append(task._stepping.result()["eased"])
        active, archived = goal_rows(store)
        if i < 3:
            (goal,) = active
            assert len(goal["steps"]) == i and archived == []
            assert goals.enrichment_state(goal) == goals.STATE_ADVANCED
        relief_prompt = sent[-2]["messages"][1]["content"]
        assert "Unfinished, something you set out to do: a poem about the kettle" \
            in relief_prompt, "the open goal is named as unfinished work"
    step_prompts = [b["messages"][1]["content"] for b in sent
                    if b["response_format"]["json_schema"]["name"] == goals.STEP_NAME]
    assert len(step_prompts) == 3
    assert draft in step_prompts[2] and "Now do step 3 of 3: a revision" in step_prompts[2]
    assert "This is the last step" in step_prompts[2]
    active, (done,) = goal_rows(store)
    assert active == [] and goals.enrichment_state(done) == goals.STATE_COMPLETED
    assert [s["text"] for s in done["steps"]][1] == draft, "the drafts stay on the row"
    (made,) = rows(store, act.EVENT_MADE)
    assert made["goal_id"] == done["id"] and made["text"] == POEM
    held = read_state(store, mood.STATE)
    assert [ep["source"] for ep in held["episodes"].values()] == ["goals"]
    assert held[mood.SATISFACTION_FIELD]["goal_id"] == done["id"]
    (item,) = goal_items(store)
    assert "finished" in item["why"] and "a poem about the kettle at dusk" in item["why"]
    assert POEM not in str(item), "the offer is the wish to share it, not the piece"
    assert eased[2] > eased[0] and eased[2] > eased[1], eased
    assert sum(eased) <= 1.0 + 1e-9, "no more than one pass relieves today"
    counts = goals.enrichment_health(store, now + 4 * PASS_S)
    assert (counts["created"], counts["advanced"], counts["completed"]) == (1, 3, 1)
    assert turns(store) == turns_before and tools.order() == []


@pytest.mark.asyncio
async def test_A_RESEARCH_GOALS_STEPS_ARE_WORK_ON_ITS_TOPIC_AND_ONE_OFFER(store):
    """A research goal carries 369's topic key; each step is a piece of work
    on it; the completed goal and the topic do NOT both raise it -- the ONE
    offer is the topic's own `topic` item. MUTATION (pre-370): `research`
    started a reading pass and nothing counted it on the topic."""
    now = anchor(store)
    seed_mood(store, now)
    question = "why the skylight ticks at dusk"
    key = route_effects.note_curiosity(store, question, now=now, why="test.370", rests_on="guess")
    assert key and topics.next_to_work(store, now)["key"] == key
    got = finish(store, now, choice="research", title=question, topic_key=key,
                 text="It is the frame cooling: metal shrinks as the sun goes.")
    row = read_state(store, key) or store.get("state", key)["json"]
    assert topics.work_count(row) == 3, "each step is a piece of work on the topic"
    assert topics.raisable(row)
    assert got["offered_by"] == goals.OFFER_BY_TOPIC
    assert goal_items(store) == [], "the goal offers nothing of its own"
    (item,) = topics.agenda_items(store, now=now + 600.0)
    assert item.store_key == key and item.origin == topics.ORIGIN


# --------------------------------------------- (2) it spends time, or not


@pytest.mark.asyncio
async def test_A_STALE_GOAL_IS_SET_ASIDE_WITH_A_ROW_AND_NOTHING_DELETED(store):
    """`BRAIN_MIND_GOAL_STALE_S` (three days) untouched: set aside, archived,
    a ledger row, and the plan and drafts still on the row."""
    now = anchor(store)
    made = goals.create_enrichment(store, choice="make", title="a poem",
                                   why="", plan=POEM_PLAN, now=now)
    goals.record_step(store, made["id"], "a held calm", now=now + 60.0)
    assert goals.set_aside_stale(store, now + 60.0 + goals.stale_s() - 1.0) == []
    (closed,) = goals.set_aside_stale(store, now + 60.0 + goals.stale_s() + 1.0)
    active, (kept,) = goal_rows(store)
    assert active == [] and kept["id"] == made["id"] and kept["set_aside"] is True
    assert goals.enrichment_state(kept) == goals.STATE_SET_ASIDE
    assert kept["plan"] == POEM_PLAN and kept["steps"][0]["text"] == "a held calm"
    (row,) = ledger(store, goals.LEDGER_SOURCE, goals.EVENT_SET_ASIDE)
    assert row["goal"] == made["id"] and row["steps_done"] == 1
    assert goals.enrichment_health(store, now)["set_aside"] == 1
    assert rows(store, act.EVENT_MADE) == [] and goal_items(store) == []


@pytest.mark.asyncio
async def test_MUSIC_AND_DOZE_ARE_NOT_GOALS(store):
    """Music, watch, doze and the bid stay as 344 and 354 built them."""
    now = in_window(store)
    seed(store, now)
    task, _tools, sent = build(store, now, answer("doze"))
    out = await relief_pass(task, store, now)
    assert out["relief"]["choice"] == "doze" and out.get("activity") == act.DOZE
    schema = sent[0]["response_format"]["json_schema"]["schema"]
    assert "plan" in schema["properties"], "the same call that now carries a plan"
    task2, tools2, _s = build(store, now + PASS_S, relief_bench.music("Neil Young"),
                              music=True)
    out2 = await relief_pass(task2, store, now + PASS_S)
    assert out2["relief"]["choice"] == "music" and out2["activity"] == act.MUSIC
    assert any(n.startswith("roon_") for n in tools2.order())
    assert goal_rows(store) == ([], [])


@pytest.mark.asyncio
async def test_A_PLAN_OF_ONE_OR_SIX_STEPS_IS_REFUSED_AND_COUNTED(store):
    now = in_window(store)
    seed(store, now)
    task, _tools, _sent = build(
        store, now, answer("make", topic="a poem", plan=["write it"]),
        answer("make", topic="a poem", plan=[f"step {n}" for n in range(6)]))
    one = await relief_pass(task, store, now)
    six = await relief_pass(task, store, now + PASS_S)
    for out, n in ((one, 1), (six, 6)):
        assert out["relief"]["choice"] is None
        assert f"planned {n} steps" in out["relief"]["why"]
    assert goal_rows(store) == ([], [])
    assert goals.enrichment_health(store, now)["plan_refused"] == 2
    assert [r["steps"] for r in ledger(store, goals.LEDGER_SOURCE,
                                       goals.EVENT_PLAN_REFUSED)] == [1, 6]
    assert task.relief["refused"] == 2


@pytest.mark.asyncio
async def test_AN_UNREACHABLE_OR_LATE_STEP_IS_NOT_A_STEP(store, monkeypatch):
    """A tier that cannot be reached, or does not answer inside the step's
    budget, advances nothing and counts no step."""
    now = anchor(store)
    made = goals.create_enrichment(store, choice="make", title="a poem", why="",
                                   plan=POEM_PLAN, now=now)
    mind = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True), clock=lambda: now)
    transport, _sent = relief_bench.engine(None, refuse=True)
    jobs = relief_bench.wire(mind, transport)
    got = await jobs.run_goal_step(made["id"])
    assert got["outcome"] == reflective.UNREACHABLE
    monkeypatch.setattr(goals, "STEP_TIMEOUT_S", 0.05)
    slow, _s2 = relief_bench.engine(step("too late"), delay_s=0.5)
    jobs2 = relief_bench.wire(mind, slow)
    mind_residents.load_reflective(store)
    later = await jobs2.run_goal_step(made["id"])
    assert later["outcome"] == reflective.UNREACHABLE
    (goal,), _a = goal_rows(store)
    assert goal["steps"] == [] and goals.enrichment_state(goal) == goals.STATE_OPEN
    assert goals.enrichment_health(store, now)["advanced"] == 0


# ------------------------------- the idle tick: the goal and 369's topics


def test_THE_MULL_ALTERNATES_GOAL_STEPS_AND_TOPIC_WORK_OVER_A_DAY(store):
    """THE PRECEDENCE, pinned: with an open goal and topics under the bar, the
    idle tick alternates a goal step and a topic pass, so over a day of
    driven ticks both progress. MUTATION (pre-370): every idle tick is a
    topic pass and the goal never moves."""
    now = anchor(store)
    seed_mood(store, now)
    keys = [route_effects.note_curiosity(store, q, now=now, why="test.370", rests_on="guess")
            for q in ("why the skylight ticks at dusk",
                      "what the vinyl wall says about his taste",
                      "whether the hall light flickers on a timer")]
    made = goals.create_enrichment(store, choice="make", title="a poem", why="",
                                   plan=["the feeling", "a draft", "another draft",
                                         "a revision"], now=now)
    clock = {"t": now}
    #: Every finding in words the topic does not yet hold, so each is WORK
    #: and not a re-derivation (369's test).
    replies = [f"DETAIL {keys[0]} | glint{i} hinge{i} draught{i} | https://x.invalid/{i}"
               for i in range(48)]
    gateway = ScriptedGateway(*replies)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: clock["t"])
    transport, sent = relief_bench.engine(*[step(f"part {n}") for n in range(4)])
    relief_bench.wire(loop, transport)
    faculty = inner_life.InnerLife(loop)
    kinds = []
    for i in range(24):
        clock["t"] = now + (i + 1) * 3600.0
        got = asyncio.run(faculty.mull("act", now=clock["t"]))
        kinds.append("goal" if got.get("goal_step") else "topic")
    assert kinds[0] == "goal", kinds
    assert all(not (a == b == "goal") for a, b in zip(kinds, kinds[1:], strict=False)), (
        "never two steps running while a topic waits: they alternate", kinds)
    assert kinds.count("goal") == 4 and len(sent) == 4, "the 4-step goal finished"
    _active, (done,) = goal_rows(store)
    assert done["id"] == made["id"] and goals.enrichment_state(done) == goals.STATE_COMPLETED
    work = [r for r in ledger(store, topics.LEDGER_SOURCE, topics.EVENT)
            if r["state"] == topics.STATE_WORK]
    assert len(work) >= 4, "the topics progressed between the steps"
    assert loop.health()["relief"]["completed"] == 1


def test_HEALTH_CARRIES_THE_OPEN_GOAL_AND_THE_COUNTS(store):
    """(4) `/health.mind.relief`: kind, steps done of planned, age, counts."""
    now = anchor(store)
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True), clock=lambda: now + 120.0)
    assert loop.health()["relief"]["open"] is None
    made = goals.create_enrichment(store, choice="remember", title="the rain",
                                   why="", plan=POEM_PLAN, now=now)
    goals.record_step(store, made["id"], "the rain on the skylight", now=now + 60.0)
    block = loop.health()["relief"]
    assert block["open"] == {"kind": "remember", "steps_done": 1, "planned": 3,
                             "age_s": 120.0, "state": goals.STATE_ADVANCED}
    assert {k: block[k] for k in goals.COUNT_KEYS} == {
        "created": 1, "advanced": 1, "completed": 0, "set_aside": 0,
        "plan_refused": 0}


# ----------------------------------- (3a, 3b) the satisfaction and context


def self_block(store: Any, now: float) -> str:
    return LiveBlockSource(store).self_block(now)


def test_THE_SATISFACTION_LINGERS_AND_THE_LINE_STANDS_WHILE_IT_DOES(store):
    """3a and 3b under decision 144's timing: the residue and the `Today you
    finished:` line are there at one hour and gone once the affect path's own
    step drives the satisfaction under its floor; the need stays down while it
    stands. MUTATION (pre-370): no satisfaction, no line."""
    now = anchor(store)
    seed_mood(store, now)
    got = finish(store, now)
    done_at = now + 3 * 60.0
    assert got["satisfied"] is True
    t = done_at
    seen: list[tuple[float, bool, float]] = []
    while t < done_at + 6 * 3600.0:
        t += 15 * 60.0
        mood.tick(store, t)
        held = read_state(store, mood.STATE)
        stands = mood.SATISFACTION_FIELD in held
        seen.append((t - done_at, stands, level(store, t)))
        block = self_block(store, t)
        assert ("Today you finished: a poem about the kettle at dusk" in block) is stands
        if stands:
            assert "I wrote this down so it would stay." in block
            assert level(store, t) == 0.0, "the need stays eased while it stands"
    at_hour = [s for age, s, _ in seen if age == 3600.0]
    assert at_hour == [True], "the residue is there at one hour"
    gone = [age for age, s, _ in seen if not s]
    assert gone, "and it fades by the affect path's own step"
    horizon = (goals_floor_minutes() + 15.0) * 60.0
    assert min(gone) <= horizon
    assert all(not s for age, s, _ in seen if age >= min(gone)), "and stays gone"


def goals_floor_minutes() -> float:
    """The affect path's own horizon: `episode_half_life('goals')` halvings
    from `SATISFACTION_AT` down to `EPISODE_FLOOR`."""
    import math

    return mood.episode_half_life(mood.SATISFACTION_SOURCE) * math.log2(
        mood.SATISFACTION_AT / mood.EPISODE_FLOOR)


def test_A_LONG_PIECE_IS_ITS_OPENING_LINES_AND_AN_ID_THE_MEMORY_TOOL_FETCHES(store):
    now = anchor(store)
    seed_mood(store, now)
    lines = [f"line {n} of a long poem about the kettle and the dusk light"
             for n in range(14)]
    long_text = "\n".join(lines)
    assert len(long_text) > 600
    got = finish(store, now, text=long_text)
    block = self_block(store, now + 300.0)
    assert "It opens: “line 0 of a long poem" in block and "line 13" not in block
    assert f"query {got['id']}" in block
    tools = {t.name: t for t in memory_tool.build(ToolsConfig())}
    recall = tools["recall_memory"]
    ctx = ToolContext(store=store, session_id="reachy", run_id="run-370")
    out = asyncio.run(recall.executor({"query": got["id"], "kind": "made"}, ctx))
    assert out["ok"] is True, out
    (memory,) = out["memories"]
    assert long_text in memory, "the whole piece, fetched by its id"


def test_A_TURN_AFTER_THE_OFFER_IS_TAKEN_UP_HAS_THE_WHOLE_PIECE(store):
    """3c: "yes, let's hear it" -- the next turn's prompt (the Self block of
    the uncached tail) HAS the poem, so the robot reads it and does not
    invent one; the offer itself is the wish and carries its cause."""
    now = anchor(store)
    seed_mood(store, now)
    finish(store, now)
    (item,) = goal_items(store)
    assert item["why"].startswith("you finished something you set out to do")
    taken = now + 20 * 60.0
    block = self_block(store, taken)
    assert "never make up others" in block
    assert "The kettle hums its one held note / and the window keeps the dusk; / " \
           "I wrote this down so it would stay." in block
