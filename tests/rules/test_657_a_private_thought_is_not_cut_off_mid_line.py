"""BRIEF 657: a private thought is not cut off mid-line.

From gx10-1's rows (2026-11-26, read-only): of 97 inner-life passes in 24 h,
22 reached the 512-token bound (`runs` where `session_id='reachy-iv'` and
`state='FINAL'`, `completion_tokens` at 512), and a pass writes its kept lines
LAST, after its reasoning (Ryan, 2026-11-27 02:01Z: "shouldn't the reasoning
go first?"), so a cut pass lost exactly the lines it wanted kept.

Real `Store` under tmp_path, the real `RunEngine` (and, for the voice turn,
the real `ModelGateway` over a mock transport); no model is called. The
scripted model below writes a fixed text and is cut, like the engine, at
each request's own `max_tokens`, one "token" a word with its whitespace.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from types import SimpleNamespace

import pytest
from brain.gateway import TextDelta, UsageDelta
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.store import Store
from brain.tools.memory import curiosity_key
from brain.turn import ManualClock, RunEngine
from brain.turn import engine as engine_mod
from brain.turn.turns import Turn
from mind.common import append_ledger, epoch

from tests.rules.test_465_an_inner_life_pass_thinks_it_does_not_answer import assembler

IV = deliver.PROPOSER_SESSION
#: The voice turn's bound, which this brief does not move (`BRAIN_MAX_TOKENS`).
VOICE_BOUND = 512
#: The planning session's figures (the brief): the pass's bound and its one
#: closing step's.
PASS_BOUND = 1024
CLOSING_BOUND = 160
REASON_LINE = "I keep turning the recall tool over and it keeps one thing apart.\n"
WONDER_WORDS = "Whether the recall tool keeps the days apart from the facts"
#: BRIEF 697c (2): a WONDER carries its line to him; its curiosity is asked
#: by the line.
WONDER_TO_HIM = "Do you keep the days apart from the facts?"
WONDER = f"WONDER {WONDER_WORDS} | {WONDER_TO_HIM}\n"
NOTE = "NOTE spent the quiet on what the recall tool keeps apart\n"
THOUGHT = "THOUGHT The days and the facts are kept in two places.\n"


def _tokens(text: str) -> list[str]:
    return re.findall(r"\S+\s*", text)


def _reasoning(n: int) -> str:
    """`n` tokens of reasoning, whole lines, then the rest of a line."""
    out: list[str] = []
    while len(out) < n:
        out.extend(_tokens(REASON_LINE))
    return "".join(out[:n])


class _Bounded:
    """A scripted Tier A: each request takes the next text and is cut at its
    own `max_tokens`, with the usage the engine counts tokens from."""

    def __init__(self, *replies: str) -> None:
        self.replies = [_tokens(r) for r in replies]
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(req)

    async def _run(self, req):
        words = self.replies.pop(0) if self.replies else []
        take = words[: int(req.max_tokens)]
        yield TextDelta(text="".join(take))
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=len(take))

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-657.db") as s:
        yield s


def _mind(store, gw):
    from brain.mind_loop.loop import MindConfig, MindLoop

    asm = assembler(store)
    asm.align(lambda t: int(round(len(t.split()) / 0.75)))
    engine = RunEngine(store=store, gateway=gw, assembler=asm,
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0, max_tokens=VOICE_BOUND)
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=time.time)


def _row(store, key: str):
    got = store.get("state", key)
    return got["json"] if got else None


def _final(store, run_id: str) -> dict:
    (row,) = store.query("runs", where={"run_id": run_id, "state": "FINAL"}, limit=2)
    return row


def _said(store, run_id: str) -> str:
    (row,) = store.query("turns", where={"run_id": run_id, "role": "assistant"}, limit=2)
    return str(row["text"])


# ------------------------------------------------- (1) the bound is 1,024


@pytest.mark.asyncio
async def test_a_700_token_pass_ends_whole(store):
    """Its reasoning first and its kept lines last, 700 tokens in all. On the
    512 bound it was cut inside its reasoning and its WONDER never written."""
    text = _reasoning(670) + "\n" + WONDER + NOTE + THOUGHT
    assert 690 < len(_tokens(text)) < 720
    gw = _Bounded(text)
    got = await il.InnerLife(_mind(store, gw)).mull("act")
    assert _row(store, curiosity_key(WONDER_TO_HIM))["question"] == WONDER_TO_HIM, \
        "the pass was cut before its kept lines"
    assert got["effects"]["NOTE"] == 1
    assert got["gist"] == THOUGHT.removeprefix("THOUGHT ").strip()
    assert [r.max_tokens for r in gw.requests] == [PASS_BOUND]
    assert deliver.CUT_DROP not in (got["effects"].get("drops") or {})
    assert _final(store, got["run_id"])["error"] is None


@pytest.mark.asyncio
async def test_a_pass_inside_the_bound_gets_no_closing_step_and_a_voice_turn_keeps_its_bound(
        store):
    gw = _Bounded(_reasoning(250) + "\n" + NOTE + THOUGHT,
                  _reasoning(VOICE_BOUND + 200))
    loop = _mind(store, gw)
    got = await il.InnerLife(loop).mull("act")
    assert [r.max_tokens for r in gw.requests] == [PASS_BOUND], "not one request at the pass bound"
    assert _final(store, got["run_id"])["error"] is None
    #: NOT CHANGED: a voice turn's bound, and no voice turn is given the step
    run_id, _ = await loop.engine.submit(Turn(text="hello there", session_id="reachy"))
    await loop.engine.settle()
    assert [r.max_tokens for r in gw.requests] == [PASS_BOUND, VOICE_BOUND]
    assert _final(store, run_id)["error"] is None


# ------------------------------------------ (2) the one short closing step


@pytest.mark.asyncio
async def test_a_pass_whose_reasoning_runs_to_the_bound_is_closed_after_its_reasoning(store):
    first = _reasoning(PASS_BOUND - 4) + "\n" + WONDER + NOTE + THOUGHT
    closing = WONDER + THOUGHT
    gw = _Bounded(first, closing)
    got = await il.InnerLife(_mind(store, gw)).mull("act")
    assert [r.max_tokens for r in gw.requests] == [PASS_BOUND, CLOSING_BOUND]
    #: a continuation of its own text: what it wrote, then the instruction
    step = gw.requests[1].messages
    assert step[-1] == {"role": "user", "content": engine_mod.PASS_CLOSE_NOW}
    assert step[-2]["role"] == "assistant"
    assert step[-2]["content"].startswith(_reasoning(40))
    assert step[-2]["content"].rstrip().endswith("WONDER Whether the recall")
    #: its kept lines are whole, and they come after the reasoning
    assert _row(store, curiosity_key(WONDER_TO_HIM))["question"] == WONDER_TO_HIM
    assert _row(store, curiosity_key("Whether the recall")) is None
    said = _said(store, got["run_id"])
    assert said.index(REASON_LINE) < said.index(WONDER) < said.index(THOUGHT)
    assert "WONDER Whether the recall\n" not in said
    assert got["gist"] == THOUGHT.removeprefix("THOUGHT ").strip()
    #: (3) the reason, on the run row
    assert _final(store, got["run_id"])["error"] == "token_bound:closed"


@pytest.mark.asyncio
async def test_a_pass_whose_closing_step_is_cut_says_so_and_mints_nothing_from_it(store):
    first = _reasoning(PASS_BOUND + 50)
    closing = NOTE + "WONDER Whether" + " the recall tool keeps" * 60
    gw = _Bounded(first, closing)
    got = await il.InnerLife(_mind(store, gw)).mull("act")
    assert [r.max_tokens for r in gw.requests] == [PASS_BOUND, CLOSING_BOUND]
    assert _final(store, got["run_id"])["error"] == "token_bound:cut"
    assert got["effects"]["NOTE"] == 1
    assert got["effects"]["WONDER"] == 0
    assert got["effects"]["drops"][deliver.CUT_DROP] == 1


def test_the_frame_says_how_much_room_and_to_leave_the_last_for_the_kept_lines():
    engine = SimpleNamespace(max_pass_tokens=PASS_BOUND)
    line = il.room_line(engine, il.FRAME)
    assert "1,024 tokens" in line
    #: the kept lines, named from the parser: those this frame offers
    named = set(re.findall(r"\b[A-Z]{4,}\b", line))
    #: BRIEF 686: and SELF, what it notices about itself.
    assert named == {"FEEL", "NOTE", "REFLECT", "REMEMBER", "WONDER", "IDEA",
                     "SELF", "RESOLVE", "DETAIL", "THOUGHT"}
    assert named <= {*deliver.INNER_LIFE_KINDS, "THOUGHT"}
    mind = SimpleNamespace(engine=engine, config=SimpleNamespace(), store=None)
    faculty = il.InnerLife.__new__(il.InnerLife)
    faculty.mind = mind
    faculty._frame_for = lambda *a, **k: il.FRAME  # type: ignore[method-assign]
    turn = faculty.turn(il.quiet_trigger(0.9))
    #: one line, after the frame and before its close: the order is unchanged
    assert turn.system_context == f"{il.FRAME}\n\n{line}\n\n{il.FRAME_CLOSE}"


# ------------------------------- a voice turn cancels the step like the pass


@pytest.mark.asyncio
async def test_a_voice_turn_arriving_in_the_closing_step_cancels_it(store):
    import httpx
    from brain.scheduler.hold import SpeechHold

    from tests.rules.test_ambient_abort import _mock_gateway
    from tests.rules.test_tool_loop import make_engine

    run_name = "r-a-greeting"
    append_ledger(store, "route", {"event": "bench.657.seed"}, writer="test")
    now = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    hold = SpeechHold()
    gates: list[asyncio.Event] = []
    bodies: list[dict] = []

    class _Stream(httpx.AsyncByteStream):
        def __init__(self, gate: asyncio.Event | None, text: str, made: int) -> None:
            self.gate, self.text, self.made = gate, text, made

        async def __aiter__(self):
            if self.gate is not None:
                await self.gate.wait()
            delta = json.dumps({"choices": [{"index": 0, "delta": {"content": self.text}}]})
            yield f"data: {delta}\n\n".encode()
            usage = json.dumps({"choices": [], "usage": {
                "prompt_tokens": 10, "completion_tokens": self.made}})
            yield f"data: {usage}\n\n".encode()
            yield b"data: [DONE]\n\n"

    def handler(request):
        body = json.loads(request.content)
        bodies.append(body)
        if len(bodies) == 1:
            #: the pass, at its bound, mid-reasoning
            return httpx.Response(200, stream=_Stream(None, _reasoning(60),
                                                      int(body["max_tokens"])),
                                  headers={"content-type": "text/event-stream"})
        gate = asyncio.Event()
        gates.append(gate)
        return httpx.Response(200, stream=_Stream(gate, NOTE + THOUGHT, 20),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    gw.ambient_hold = hold
    engine, _sink = make_engine(store, gw, ManualClock(1_000.0))
    mind = SimpleNamespace(store=store, now=lambda: now, gateway=gw, _hold=hold,
                           engine=engine, asleep=lambda: False,
                           config=SimpleNamespace(session_id="bench-657", eyes=False,
                                                  tz="UTC"))
    faculty = il.InnerLife(mind)
    try:
        task = asyncio.ensure_future(faculty._pass(il.quiet_trigger(0.9), now=now))

        async def until(predicate, timeout: float = 5.0) -> bool:
            end = asyncio.get_running_loop().time() + timeout
            while asyncio.get_running_loop().time() < end:
                if predicate():
                    return True
                await asyncio.sleep(0.005)
            return False

        assert await until(lambda: len(gates) == 1 and bool(gw.ambient_in_flight())), \
            "no closing step was sent"
        assert bodies[1]["max_tokens"] == CLOSING_BOUND
        assert hold.reply_coming(run_name)
        assert gw.abort_deferrable(reason=f"reply coming ({run_name})")
        runs = lambda: store.query("runs", order="id")  # noqa: E731
        assert await until(lambda: any(r["state"] in ("ABORTED", "ERROR") for r in runs()))
        held = [r for r in runs() if r["state"] in ("ABORTED", "ERROR")]
        assert [r["state"] for r in held] == ["ABORTED"]
        assert store.query("turns", where={"run_id": held[0]["run_id"]}) == [], \
            "the pass a reply took wrote a turn"
        assert not task.done()
        hold.reply_over(run_name, "last audio")
        #: run again after the reply, from the top: its own bound first
        assert await until(lambda: len(bodies) == 3)
        assert bodies[2]["max_tokens"] == PASS_BOUND
        for gate in gates:
            gate.set()
        got = await asyncio.wait_for(task, 10.0)
        await asyncio.wait_for(engine.settle(), 5.0)
    finally:
        for gate in gates:
            gate.set()
        await gw.aclose()
    assert got["state"] == "FINAL" and got["run_id"] != held[0]["run_id"]
