"""BRIEF 463: what the subconscious notices reaches the reply.

Decision 177 and the exchange of 2026-11-12 15:21-15:30Z: he said "Good
morning" over and over; the robot answered "Morning." eleven times; the
subconscious saw the loop inside 45 s at strength 3, 4 and 3 and none of it
reached a reply, because the tail line needed 5. Later one strength-5 thought
about a mug rode eight replies while the loop ran again under it.

1. FRESH THOUGHTS SURFACE: the strongest non-`nothing` thought of strength 3
   or more made since the robot's previous reply (an edge on the turn, no
   clock); with none, the standing rule (strength 5, the age cap).
2. A THOUGHT RIDES ONE REPLY: once a reply has carried it, it is spent.
3. THE PROMPT RATES THE EXCHANGE ITSELF: a pattern in the talk is a `notice`
   of strength 6 or more, with one worked line.
4. AGENTS.md says what the line is.
5. The reply's `turn_request` row records the line it carried; `HEALTH_WRITES`
   is unchanged.
6. The fixture holds the loop.

Every instant is derived from a row this file seeds (the store stamps
`turns.ts` itself); no date literal. No model is called.
"""

from __future__ import annotations

import json
import pathlib
import time

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import as_epoch
from brain.context.history import HistorySource
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from brain.turn.turns import Turn
from mind.common import read_state

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "bench-463"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-463.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def sc():
    import importlib

    return importlib.import_module("brain.mind_loop.subconscious")


def a_moment_later() -> float:
    """The box's clock, ten milliseconds on (the store stamps `turns.ts` to
    the millisecond, so a thought must lie BETWEEN two rows)."""
    time.sleep(0.01)
    return time.time()


def exchange(store, said: str = "Good morning.", replied: str = "Morning.") -> float:
    """One exchange of his on SESSION. Returns the reply row's own epoch.
    A real moment passes first, so a thought dated just before is BEFORE it."""
    time.sleep(0.01)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": said,
                           "speaker": "Ryan", "source": "voice"}, writer="test")
    rid = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                 "text": replied}, writer="test")
    row = next(r for r in store.query("turns", order="id desc", limit=4) if r["id"] == rid)
    at = as_epoch(row["ts"])
    assert at is not None
    return float(at)


class Faculty:
    """The subconscious's own writer (`Subconscious.apply`), with no pass
    around it: the thought is handed in, the surface row is what it writes."""

    def __init__(self, store) -> None:
        mod = sc()
        self.mod = mod

        class _Mind:
            def __init__(self, store_) -> None:
                from brain.mind_loop.loop import MindConfig

                self.store = store_
                self.gateway = None
                self.config = MindConfig(subconscious=True, session_id=SESSION)
                self.camera_config = None

            def now(self) -> float:
                return time.time()

        self.fac = mod.Subconscious(_Mind(store), onset=lambda: (False, 1),
                                    speaking=lambda: False, frame=None,
                                    room_text=lambda _now: "")
        self.state: dict = {}

    def think(self, text: str, strength: int, *, at: float, kind: str = "feel") -> int:
        t = self.mod.Thought(text, kind, strength)
        out = self.fac.apply(self.state, t, [], now=at, frame=False)
        return int(out["ledger_id"])


def assembler(store) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                            live=LiveBlockSource(store, count_tokens=stub_tokens),
                            history=HistorySource(store))


def tail_of(ctx) -> str:
    return ctx.messages[-1]["content"]


# ------------------------------------------------ (1) fresh thoughts surface


def test_a_strength_3_thought_after_the_previous_reply_renders_and_one_before_it_does_not(
        store):
    f = Faculty(store)
    before = a_moment_later()
    f.think("the ritual is looping", 3, at=before)
    reply_at = exchange(store)
    assert reply_at > before
    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("Good morning.", now=reply_at + 5, speaker="Ryan", session_id=SESSION)
    assert "the ritual is looping" not in tail_of(ctx), "made before the reply: not fresh"
    assert "noticed" not in ctx.slot_names
    assert "## Now" in tail_of(ctx), "the tail is a real tail"

    after = a_moment_later()
    assert after > reply_at
    lid = f.think("the ritual has stalled", 3, at=after)
    ctx = asm.build("Good morning.", now=after + 5, speaker="Ryan", session_id=SESSION)
    assert "Just noticed: the ritual has stalled" in tail_of(ctx)
    assert "noticed" in ctx.slot_names
    assert ctx.noticed["ledger_id"] == lid and ctx.noticed["strength"] == 3


def test_the_strongest_fresh_thought_wins_and_nothing_and_strength_2_never_do(store):
    f = Faculty(store)
    reply_at = exchange(store)
    a_moment_later()
    f.think("a faint one", 2, at=a_moment_later())
    f.think("the loop tightens", 4, at=a_moment_later())
    f.think("the ritual is looping", 3, at=a_moment_later())
    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("Good morning.", now=reply_at + 30, speaker="Ryan", session_id=SESSION)
    assert "Just noticed: the loop tightens" in tail_of(ctx)
    assert "a faint one" not in tail_of(ctx)


# ---------------------------------------------- the standing rule, as today


def test_with_no_fresh_thought_a_strength_5_thought_inside_the_age_cap_renders(store):
    f = Faculty(store)
    at = a_moment_later()
    lid = f.think("a mug with a red fox on it", 5, at=at, kind="notice")
    reply_at = exchange(store)
    #: Fresh but under 3: not a fresh line, and not in the way of the standing one.
    f.think("a faint one", 2, at=a_moment_later())
    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("Good morning.", now=reply_at + 5, speaker="Ryan", session_id=SESSION)
    assert "Just noticed: a mug with a red fox on it" in tail_of(ctx)
    assert ctx.noticed["ledger_id"] == lid
    #: Past the age cap: nothing, as today.
    late = asm.build("Good morning.", now=at + 601, speaker="Ryan", session_id=SESSION)
    assert "a mug with a red fox" not in tail_of(late)
    assert late.noticed is None


# --------------------------------------------- (2) and (5) through the engine


class ScriptedGateway:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.replies.pop(0) if self.replies else "Morning.")

    async def _run(self, reply):
        yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def engine_for(store, asm) -> tuple[RunEngine, ScriptedGateway]:
    gw = ScriptedGateway()
    engine = RunEngine(store=store, gateway=gw, assembler=asm,
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    return engine, gw


async def one_reply(engine, text: str = "Good morning.") -> str:
    run_id, _ = await engine.submit(Turn(text=text, session_id=SESSION, speaker="Ryan"))
    await engine.settle()
    return str(run_id)


def requests(store) -> list[dict]:
    from brain.turn.rows import TURN_REQUEST_EVENT

    out = []
    for r in store.query("ledger", where={"source": "gateway"}, order="id"):
        row = r["json"] if isinstance(r["json"], dict) else json.loads(r["json"])
        if row.get("event") == TURN_REQUEST_EVENT:
            out.append(row)
    return out


def user_content(req) -> str:
    return req.messages[-1]["content"]


@pytest.mark.asyncio
async def test_a_thought_rendered_in_one_reply_is_absent_from_the_next(store):
    """The mug defect: one strength-5 thought rode eight replies. Made BEFORE
    the previous reply, so only the standing rule can carry it, and the
    standing rule alone would carry it again on every reply for ten minutes."""
    f = Faculty(store)
    f.think("a mug with a red fox on it", 5, at=a_moment_later(), kind="notice")
    exchange(store)
    asm = assembler(store)
    asm.align(stub_tokens)
    engine, gw = engine_for(store, asm)
    await one_reply(engine)
    assert "Just noticed: a mug with a red fox on it" in user_content(gw.requests[0])
    await one_reply(engine)
    assert len(gw.requests) == 2
    assert "a mug with a red fox" not in user_content(gw.requests[1]), \
        "the same thought rode the next reply"
    assert "## Now" in user_content(gw.requests[1])
    #: The slot is free for the next one: a fresh thought takes it.
    f.think("the same greeting back and forth", 6, at=a_moment_later(), kind="notice")
    await one_reply(engine)
    assert "Just noticed: the same greeting back and forth" in user_content(gw.requests[2])


@pytest.mark.asyncio
async def test_the_reply_row_carries_the_line_it_carried(store):
    from brain.context.blocks import SUBCONSCIOUS_CARRIED_KEY
    from brain.turn.rows import TURN_REQUEST_NOTICED, TURN_REQUEST_WRITES

    f = Faculty(store)
    exchange(store)
    lid = f.think("the ritual is looping", 3, at=a_moment_later())
    asm = assembler(store)
    asm.align(stub_tokens)
    engine, _gw = engine_for(store, asm)
    run_id = await one_reply(engine)
    (row,) = [r for r in requests(store) if r["run_id"] == run_id]
    assert set(row) == TURN_REQUEST_WRITES
    assert row[TURN_REQUEST_NOTICED] == {"text": "the ritual is looping", "strength": 3,
                                         "ledger_id": lid}
    #: The spend mark names the reply's own `turns` row.
    carried = read_state(store, SUBCONSCIOUS_CARRIED_KEY) or {}
    assert lid in carried["ids"]
    reply = [r for r in store.query("turns", where={"session_id": SESSION,
                                                    "role": "assistant"}, order="id")
             if r.get("run_id") == run_id]
    assert carried["turn_id"] == reply[-1]["id"]
    #: A reply that carried no line records None, not an empty object.
    run_id = await one_reply(engine)
    (row,) = [r for r in requests(store) if r["run_id"] == run_id]
    assert row[TURN_REQUEST_NOTICED] is None


# ----------------------------------------------------- the writer's surface


def test_the_writer_keeps_recent_thoughts_of_3_and_the_standing_line_at_5(store):
    from brain.context.blocks import SUBCONSCIOUS_SURFACE_KEY

    f = Faculty(store)
    f.think("a faint one", 2, at=a_moment_later())
    assert read_state(store, SUBCONSCIOUS_SURFACE_KEY) is None
    lid = f.think("the ritual is looping", 3, at=a_moment_later())
    surface = read_state(store, SUBCONSCIOUS_SURFACE_KEY) or {}
    assert [e["ledger_id"] for e in surface["recent"]] == [lid]
    assert "text" not in surface, "the standing line is strength 5 or more"
    big = f.think("a mug with a red fox on it", 5, at=a_moment_later(), kind="notice")
    surface = read_state(store, SUBCONSCIOUS_SURFACE_KEY) or {}
    assert surface["ledger_id"] == big and len(surface["recent"]) == 2
    for i in range(sc().SURFACE_RECENT_MAX + 3):
        f.think(f"thought number {i}", 3, at=a_moment_later())
    surface = read_state(store, SUBCONSCIOUS_SURFACE_KEY) or {}
    assert len(surface["recent"]) == sc().SURFACE_RECENT_MAX
    assert surface["ledger_id"] == big, "the standing line is kept"


# ----------------------------------------------------- (3) and (4) the words


def test_the_prompt_rates_a_pattern_in_the_exchange_6_or_more_with_a_worked_line():
    mod = sc()
    text = mod.load_prompt(str(PROMPTS))
    flat = " ".join(text.split())
    assert "pattern in the talk between you" in flat.lower()
    assert "a `notice` of strength 6 or more" in flat
    examples = text.split("EXAMPLES.", 1)[1]
    worked = [json.loads(line) for line in examples.splitlines()
              if line.startswith("{") and "back and forth" in line]
    assert worked and worked[0]["kind"] == "notice" and worked[0]["strength"] >= 6
    assert ";" not in worked[0]["thought"]


def test_agents_md_says_what_the_line_is():
    text = " ".join((PROMPTS / "AGENTS.md").read_text(encoding="utf-8").split())
    assert "\"Just noticed:\" is your own passing thought about this moment" in text
    for word in ("act on it", "say it", "change course because of it", "let it go"):
        assert word in text, word
    assert "never read it out as a quote" in text


# ----------------------------------------------------------- (6) the fixture


def test_the_fixture_holds_the_loop():
    scenarios = {s["id"]: s for s in json.loads(
        (REPO / "tests" / "fixtures" / "subconscious_scenarios.json").read_text("utf-8"))}
    loop = scenarios["greeting_loop"]
    assert loop["expect_kind"] == ["notice"]
    low, high = loop["expect_strength_range"]
    assert low >= 6 and high <= 10
    #: BRIEF 956: his lines of THE TALK, by the speaker on each.
    said = [line for line in loop["changed"].splitlines()
            if line[:1].isdigit() and ", me (" not in line]
    assert len(said) >= 4, "by the fourth repeat"
    assert len({line.split(": ", 1)[1].split(" [", 1)[0] for line in said}) == 1, \
        "the same words each time"
    #: BRIEF 464: a reply under each answered turn; the last is the one judged.
    assert len(loop["robot_replies"]) == len(said) - 1
    assert len(set(loop["robot_replies"])) == 1, "the same answer each time"

