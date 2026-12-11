"""Brief 404: what is on its mind reaches the prompt.

Ryan, 2026-11-08: *"does the robot not have any of it's curiosities or things
that are on it's mind in the prompt? I think some of the preoccupation,
intentions, goals, or curiousities should feed into the prompt in some way."*
Before this landing the turn saw the focus goal (Self §6 line 11) and none of
the rest: curiosities reached no line, preoccupations only the inner brief, and
the intentions ledger nothing a turn reads.

  1. THE SECTION: `## On my mind` in the prelude's head after "People I know",
     inside the seal, under its own ceiling; nothing to hold is no heading.
  2. ONE OWNER for the goal line: when the seal carries it, Self drops it.
  3. THE RE-SEAL: off-turn, at most once per `ON_MY_MIND_RESEAL_MIN_S`, never
     inside a turn or within 60 s of his last one, with NO session boundary
     and NO history cut.
  4. THE BOOT RACE (gx10-1, 2026-11-08 05:32:48Z): a per-turn reseal while a
     realign is owed is deferred to the realign, not refused as stale.

Every fixture row is written by the mind's own writer, or in the writer's own
shape through `mind.common.write_state` where the writer needs a model call.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import pathlib
import time

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.context import blocks as blocks_mod
from brain.context.align import BlockSize
from brain.context.assembly import LiveBlockSource
from brain.context.blocks import (
    ON_MY_MIND_BUDGET_TOKENS,
    ON_MY_MIND_HEADER,
    ON_MY_MIND_INSTRUCTION,
    approx_tokens,
    render_on_my_mind,
)
from brain.context.history import LAYOUT_PER_TURN, HistorySource
from brain.context.mind_reseal import (
    HELD_AFTER_TURN,
    HELD_INTERVAL,
    HELD_REALIGN,
    HELD_RUN,
    ON_MY_MIND_RESEAL_MIN_S,
    MindReseal,
)
from brain.context.prelude import on_my_mind_rows, prelude_for_store
from brain.store import Store
from brain.tools import ToolRegistry
from mind.common import write_state

from mind import curiosity, goals, intentions, preoccupation
from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.test_prefix_warm import tool

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _now() -> float:
    return time.time()


def concern(store, ident: str, text: str, *, now: float) -> None:
    """`preoccupation._commit`'s row shape (its write needs beats and a model)."""
    state = preoccupation.load(store)
    state["concerns"] = [*state.get("concerns", []), {
        "id": ident, "concern": text, "beat_ids": ["m1", "m2"],
        "strength": preoccupation.BORN_STRENGTH, "born": now, "last": now}]
    write_state(store, preoccupation.STATE, state, writer=preoccupation.WRITER)


def the_mind(store, *, now: float) -> None:
    """Two concerns, four curiosities (one ephemeral), one goal, one intention."""
    concern(store, "po-a", "The briefing has not changed in three days.", now=now - 600)
    concern(store, "po-b", "The lamp keeps being moved between the shelves.", now=now - 300)
    curiosity.add(store, "Why does Ryan keep the blinds half closed in the morning?",
                  now=now - 400)
    curiosity.add(store, "What album was playing when the kettle boiled over?", now=now - 300)
    curiosity.add(store, "Does the figurine on the desk belong to someone visiting?",
                  now=now - 200)
    curiosity.add(store, "Is that a new mug on the windowsill?", now=now - 100,
                  ephemeral=True)
    state = goals.load(store)
    goals.mint(state, title="Learn the names of the plants", now=now,
               next_step="Ask Ryan which plant sits by the window.")
    goals.save(store, state, now=now)
    intentions.add(store, intentions.new_intention(
        "Ask how the interview went", date="2026-11-08", now=now,
        trigger={"kind": "event", "classes": ["ryan arriving"], "verbs": [],
                 "person": "ryan"}))


# ==========================================================================
# 1. the section
# ==========================================================================


def test_the_section_carries_both_concerns_three_curiosities_the_goal_and_the_intention(store):
    now = _now()
    the_mind(store, now=now)
    text = prelude_for_store(store, None, now=_dt.datetime.fromtimestamp(now, _dt.UTC)).text

    assert ON_MY_MIND_HEADER in text
    section = text[text.index(ON_MY_MIND_HEADER):]
    assert "The briefing has not changed in three days." in section
    assert "The lamp keeps being moved between the shelves." in section
    for question in ("blinds half closed", "kettle boiled over", "figurine on the desk"):
        assert question in section, question
    assert "new mug on the windowsill" not in section, "durable before ephemeral, three kept"
    #: BRIEF 500 (3): the focus goal is no longer sealed here; the Self block
    #: gives it to a turn on its subject (test_500).
    assert "Working toward: Learn the names of the plants" not in section
    assert "when I notice ryan arriving with Ryan, ask how the interview went" in section
    assert section.count(ON_MY_MIND_INSTRUCTION) == 1, "one standing instruction"


def test_the_section_sits_after_the_people_and_before_the_notes(store, tmp_path):
    now = _now()
    the_mind(store, now=now)
    write_state(store, "mind.people", {"people": {"ryan": {"display": "Ryan"}}}, writer="t")
    memory = tmp_path / "memory"
    memory.mkdir()
    day = prelude_for_store(store, memory).service_day
    (memory / f"{day.isoformat()}.md").write_text("A quiet day at the desk.\n")
    text = prelude_for_store(store, memory).text
    assert text.index("## People I know") < text.index(ON_MY_MIND_HEADER) \
        < text.index("A quiet day at the desk.")


def test_an_empty_mind_renders_nothing_and_no_heading(store):
    assert render_on_my_mind(None, now=_now()) == ""
    assert render_on_my_mind({}, now=_now()) == ""
    assert render_on_my_mind(on_my_mind_rows(store), now=_now()) == ""
    assert ON_MY_MIND_HEADER not in prelude_for_store(store, None).text


def test_a_preoccupation_s_arm_and_a_glance_are_not_carried_as_questions(store):
    now = _now()
    payload = {"curiosities": {
        "curiosity.preoccupation-po-a": {"question": "The briefing has not changed.",
                                         "kind": "preoccupation", "status": "open"},
        "curiosity.view.object.lamp": {"question": "A lamp has appeared where there was none",
                                       "kind": "view.object", "status": "open"},
        "curiosity.closed-one": {"question": "What was that noise?", "status": "archived",
                                 "kind": "question"},
    }}
    assert render_on_my_mind(payload, now=now) == ""


def test_live_shaped_rows_fit_the_ceiling():
    """gx10-1, state rows read-only 2026-11-08 05:40Z: the two live concerns,
    the three newest open durable/reflective rows the length they are, the
    live goal line, and one intention the shape `nightly_mint` writes."""
    now = 1794116425.0
    payload = {
        "mind.preoccupation": {"concerns": [
            {"concern": "The briefing remains unchanged and doze cycles are erratic, "
                        "indicating a lack of progress and rest.",
             "strength": 1.0, "last": now - 19000},
            {"concern": "Repeated cycles of dozing and waking suggest an unresolved need "
                        "for rest or a system loop.", "strength": 1.0, "last": now - 37000}]},
        "curiosities": {
            "curiosity.loom-1": {"kind": "loom", "status": "open",
                                 "first_seen": "2026-11-07T09:31:36.468Z",
                                 "question": "The silence that Ryan interpreted as distance "
                                 "was actually the robot's internal processing of its own "
                                 "cyclical rest states, a mechanical rhythm rather than a "
                                 "choice to pull away from him."},
            "curiosity.ryan-was-seen": {"kind": "question", "status": "open",
                                        "first_seen": "2026-11-07T09:04:59.057Z",
                                        "question": "Ryan was seen a shirtless man with a "
                                        "beard and glasses wearing headphones sits at a desk "
                                        "for the first time. What is it, and what is it for?"},
            "curiosity.someone-was-seen": {"kind": "question", "status": "open",
                                           "first_seen": "2026-11-07T07:49:01.200Z",
                                           "question": "Someone was seen holding a silver "
                                           "travel mug for the first time. What is it, and "
                                           "what is it for?"}},
        #: BRIEF 943 (d): the prelude reads the goals' standing row.
        "mind.standing.goals": {"goal_line": "Working toward: Audit internal search tool "
                       "reliability (next: Run three specific queries in the internal "
                       "search tool that have known, verifiable answers in recent "
                       "logs/files, and log any discrepancies between the returned data "
                       "and reality.)"},
        "mind.intentions": {"intentions": [{
            "status": "open", "do": "Ask Ryan how the album sounded on the good speakers",
            "trigger": {"kind": "event", "classes": ["ryan at the desk"], "verbs": [],
                        "person": "ryan"}}]},
    }
    text = render_on_my_mind(payload, now=now, budget=None)
    #: BRIEF 502 (1): items on one subject take one place. The two concerns
    #: (doze cycles, rest) share two content words, so they are one item.
    #: BRIEF 504: the musing on "rest states" shares ONE ("rest"), which no
    #: store names, so it is a subject of its own (the one matcher); then the
    #: two questions and the intention.
    assert text.count("\n- ") == 5, text
    assert approx_tokens(text) <= ON_MY_MIND_BUDGET_TOKENS, approx_tokens(text)
    assert render_on_my_mind(payload, now=now) == text, "the ceiling cuts nothing live-sized"


def test_the_ceiling_drops_items_and_never_the_instruction():
    now = _now()
    payload = {"curiosities": {f"curiosity.q{i}": {
        "question": f"Question number {i} about " + "quite a lot of distinct words " * 8,
        "status": "open", "kind": "question", "first_seen": now - i} for i in range(3)}}
    text = render_on_my_mind(payload, now=now, budget=60)
    assert text.endswith(ON_MY_MIND_INSTRUCTION)
    assert text.count("\n- ") == 1, "the floor is one item and the instruction"


def test_the_preoccupation_numbers_are_the_faculty_s_own():
    assert blocks_mod.PREOCCUPATION_HALF_LIFE_S == preoccupation.HALF_LIFE_S
    assert blocks_mod.PREOCCUPATION_ALIVE_AT == preoccupation.ALIVE_AT
    assert blocks_mod.ON_MY_MIND_PREOCCUPATIONS >= preoccupation.MAX_ALIVE
    assert blocks_mod._CURIOSITY_OPEN == curiosity.OPEN_STATUSES


def test_a_faded_preoccupation_is_not_carried(store):
    now = _now()
    concern(store, "po-old", "Something from last week.", now=now - 3 * 86400)
    assert render_on_my_mind(on_my_mind_rows(store), now=now) == ""


# ==========================================================================
# 2. one owner for the goal line
# ==========================================================================


def test_the_goal_is_shown_once_across_self_and_the_prelude(store):
    """BRIEF 500 (3): one owner, the Self block: the seal never carries the
    goal, and a turn on its subject gets it once (a turn off it, not at all)."""
    now = _now()
    the_mind(store, now=now)
    line = goals.load(store)["goal_line"]
    live = LiveBlockSource(store)
    assert line in live.self_block(now), "Self carries it alone without the prelude"

    assembler = ContextAssembler(PROMPTS, live=live)
    assembler.set_prelude(prelude_for_store(store, None).text)
    built = assembler.build("which plants are these?", now=now)
    prompt = "\n".join(m["content"] for m in built.messages)
    assert prompt.count(line) == 1, "one owner: Self's line, on his subject"
    assert line not in assembler.prefix
    off = assembler.build("hello", now=now)
    assert line not in "\n".join(m["content"] for m in off.messages)


# ==========================================================================
# 3. the re-seal
# ==========================================================================


class Clock:
    def __init__(self) -> None:
        self.t = 1_000_000.0

    def __call__(self) -> float:
        return self.t


def sealed_brain(store) -> Brain:
    """An aligned brain on a store, with a history region and the prelude on."""
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A))
    brain.config.prefix_warm = False
    brain.store = store
    brain.tools = ToolRegistry()
    brain.tools.register_family("camera", [tool("camera", family="camera")])
    brain.block_size = BlockSize(8, "env", "a tiny block, so the test can count")
    brain.assembler = ContextAssembler(
        PROMPTS, block=8, count_tokens=lambda t: len(t.split()),
        history=HistorySource(store), history_layout=LAYOUT_PER_TURN)

    def counter(specs=None):
        use = brain.warm_tool_specs() if specs is None else specs
        extra = len(use or ())
        return lambda text: len(text.split()) + extra

    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    brain._render_prelude()
    brain._align()
    brain._arm_mind_reseal()
    brain.ready = True
    return brain


def converse(store, brain, *, run: str) -> None:
    """One exchange on his session, stamped now by the store."""
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "hello there",
                           "run_id": run}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "hi",
                           "run_id": run}, writer="test")
    brain.assembler.refresh_history(SESSION)
    brain.assembler.seal_history(SESSION, brain.prefix_token_counter())


def _clocked(brain, *, quiet_s: float = 600.0) -> Clock:
    """The window elapsed, and his last turn `quiet_s` behind the wall clock."""
    clock = Clock()
    brain.mind_reseal.clock = clock
    brain.mind_reseal.wall = lambda: time.time() + quiet_s
    brain.mind_reseal.note_built()
    clock.t += ON_MY_MIND_RESEAL_MIN_S + 1
    return clock


@pytest.mark.asyncio
async def test_two_writes_in_ten_minutes_cause_one_reseal(store):
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    clock = _clocked(brain)
    now = _now()

    curiosity.add(store, "Why is the hallway light on at noon?", now=now)
    assert brain.mind_reseal.dirty, "the write raised the flag"
    first = await brain.mind_reseal.tick()
    assert first and first["ran"] and first["ok"], first
    assert "hallway light" in brain.assembler.prelude

    clock.t += 300
    curiosity.add(store, "Who left the umbrella by the door?", now=now + 300)
    assert await brain.mind_reseal.tick() is None
    clock.t += 300
    assert await brain.mind_reseal.tick() is None
    assert brain.mind_reseal.held.get(HELD_INTERVAL) == 2
    assert brain.mind_reseal.reseals == 1
    assert brain.health()["prelude"]["reseals"] == 1
    assert "umbrella" not in brain.assembler.prelude, "the second waits its window"


@pytest.mark.asyncio
async def test_a_reseal_never_opens_a_session_boundary(store):
    brain = sealed_brain(store)
    converse(store, brain, run="r0")
    converse(store, brain, run="r1")
    _clocked(brain)
    session_before = store.current_session_id()
    region = brain.assembler.histories[SESSION]
    turns_before, entries_before = region.turns, len(region.entries)
    prefix_before = brain.aligned.tokens_after

    curiosity.add(store, "Why is the hallway light on at noon?", now=_now())
    result = await brain.mind_reseal.tick()

    assert result["ran"] and result["ok"], result
    assert brain.aligned.tokens_after > prefix_before, "the base moved"
    assert store.current_session_id() == session_before, "no boundary"
    region = brain.assembler.histories[SESSION]
    assert (region.turns, len(region.entries)) == (turns_before, entries_before), "no cut"
    assert result["turns_unchanged"] is True
    assert [r.get("session_id") for r in result["resealed"]] == [SESSION]
    # The region now sits on the NEW base: the next seal is not refused as stale.
    converse(store, brain, run="r2")


@pytest.mark.asyncio
async def test_a_reseal_waits_for_a_turn_and_for_the_quiet_after_his_last(store):
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    _clocked(brain, quiet_s=10)
    curiosity.add(store, "Why is the hallway light on at noon?", now=_now())

    assert await brain.mind_reseal.tick() is None
    assert brain.mind_reseal.held.get(HELD_AFTER_TURN) == 1, "inside 60 s of his last turn"

    class Busy:
        def sessions(self):
            return [SESSION]

        def active_run_id(self, sid):
            return "run-1"

        def queued_run_id(self, sid):
            return None

        def voice_in_flight(self):
            return False

    brain.mind_reseal.wall = lambda: time.time() + 120   # past the 60 s quiet
    brain.engine = Busy()
    assert await brain.mind_reseal.tick() is None
    assert brain.mind_reseal.held.get(HELD_RUN) == 1, "never inside a turn"
    assert brain.mind_reseal.reseals == 0
    assert "hallway light" not in brain.assembler.prelude


@pytest.mark.asyncio
async def test_a_reseal_waits_for_an_owed_realign(store):
    brain = sealed_brain(store)
    _clocked(brain)
    brain.config.tool_realign_min_s = 3600
    brain._realign_after = time.monotonic() + 3600   # the realign sleeps its throttle
    brain.tools.subscribe(brain._on_tools_changed)
    brain.tools.register_family("roon", [tool("roon_play", family="roon")])
    assert brain._realign_task is not None
    curiosity.add(store, "Why is the hallway light on at noon?", now=_now())
    try:
        assert await brain.mind_reseal.tick() is None
        assert brain.mind_reseal.held.get(HELD_REALIGN) == 1
    finally:
        brain._realign_task.cancel()


def test_an_unrelated_write_raises_no_flag(store):
    reseal = MindReseal(object())
    reseal.signal("state", "body_pose")
    reseal.signal("ledger", None)
    assert not reseal.dirty
    reseal.signal("state", "curiosity.why-is-it")
    reseal.signal("state", "mind.preoccupation")
    reseal.signal("state", "mind.intentions")
    #: BRIEF 502 (3): a line said can change the section's membership (an
    #: item the robot has lately spoken on is held out), so a turn raises the
    #: flag too; the poll re-seals only when the section's text differs.
    reseal.signal("turns", None)
    assert reseal.dirty and reseal.signals == 4


# ==========================================================================
# 4. the boot race
# ==========================================================================


@pytest.mark.asyncio
async def test_a_per_turn_reseal_while_a_realign_is_owed_is_not_refused_as_stale(store):
    """2026-11-08 05:32:48Z: "history: the reseal failed (the aligned prefix
    counts 17069 tokens now and was sealed at 15744 ...)" -- reachy-iv's
    reseal counted 23 tools against a base the pending realign had sealed with
    15. The realign re-seals every region itself; the reseal defers to it."""
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    brain.config.tool_realign_min_s = 3600
    brain._realign_after = time.monotonic() + 3600
    brain.tools.subscribe(brain._on_tools_changed)
    brain.tools.register_family("roon", [tool(f"roon_{i}", family="roon") for i in range(8)])
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "one more",
                           "run_id": "r9"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "sure",
                           "run_id": "r9"}, writer="test")
    brain.assembler.refresh_history(SESSION)
    try:
        result = await brain.reseal_history(SESSION, throttle=False)
    finally:
        brain._realign_task.cancel()
    assert "error" not in result, result
    assert result.get("deferred_to_realign") is True, result


@pytest.mark.asyncio
async def test_the_realign_still_reseals_after_the_deferral(store):
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    brain.tools.subscribe(brain._on_tools_changed)
    brain.tools.register_family("roon", [tool(f"roon_{i}", family="roon") for i in range(8)])
    result = await asyncio.wait_for(brain._realign_task, 5)
    assert result["ok"] is True
    assert [r.get("session_id") for r in result["resealed"]] == [SESSION]
    assert brain.aligned_tool_specs == brain.warm_tool_specs()
