"""Brief 842: his turn with Tier A known down, and canned lines out of history.

The rows (12-06, 831's first run): Tier A's container was stopped 02:22:03.9Z
to 03:11:34.8Z. From 02:36:04Z his voice turns came about one every 9 s, 387 to
03:35:48Z, and 244 were answered "Sorry, I lost that. Could you say it again?"
(`turn_recovery`, every one `engine_down`, ConnectError). At 03:12:25Z, the
engine back, the model wrote "Sorry, I lost that." as its own reply: 841 found
163 of 304 history lines were lost lines.

* (1) Tier A KNOWN DOWN (the gateway's own state, `ModelGateway.engine_down`)
  answers his turn ONCE with `OFFLINE_NOTICE`; later turns of the spell get no
  speech (a SILENT run, `OFFLINE_ACK` on the row, the body's glance). When the
  engine serves, the next turn is answered normally and its request carries
  what he said meanwhile. A gateway without that state keeps `LOST_LINE`
  (`test_534_...`).
* (3) A canned line is absent from the history the model reads: the region
  (`SessionHistory.append_rows`) and the tail (`tail_lines`); his words stay.

(2), the echo path, is not built: the rows show no turn opened by its own line.

Doubles: test_534's scripted gateway given the real gateway's down state, a
real SQLite store, `ManualClock` (turns 12 s apart by `advance`, no sleep).
"""

from __future__ import annotations

import datetime as dt

import httpx
import pytest
from brain.context.history import SessionHistory, tail_lines
from brain.gateway import (
    GatewayConfig,
    ModelGateway,
    TextDelta,
    TierConfig,
    TierUnavailable,
    TurnRequest,
)
from brain.gateway_voice.floor import FLOOR
from brain.store import Store
from brain.turn import ManualClock
from brain.turn import engine as engine_mod

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_534_an_error_on_his_turn_does_not_end_in_silence import (
    REPLY,
    ScriptGateway,
    his,
    one_turn,
    recovery,
    said,
)
from tests.rules.test_turn_route import make_engine, turns_of

#: Read off the modules so each arm fails on its own assertion on main.
LOST_LINE = engine_mod.LOST_LINE
OFFLINE_NOTICE = getattr(engine_mod, "OFFLINE_NOTICE", "<no offline notice before 842>")
OFFLINE_ACK = getattr(engine_mod, "OFFLINE_ACK", "<no offline ack before 842>")
DOWN = "tier a is not answering: ConnectError('All connection attempts failed')"

#: His words in the window, verbatim from the 12-06 rows.
WINDOW_WORDS = [
    "Hello.",
    "Sorry, one sec, my robot's trying to talk and I've got a muffle.",
    "Hi.",
    "Go on.",
    "Not too bad.",
]


class DownGateway(ScriptGateway):
    """The scripted gateway with the real one's down state: a refused connect
    opens a spell (a new number), a response closes it."""

    def __init__(self, script) -> None:
        super().__init__(script)
        self.spell: int | None = None
        self.spells = 0

    def engine_down(self, tier: str = "a") -> int | None:
        return self.spell

    async def _run(self, step):
        if isinstance(step, TierUnavailable):
            if self.spell is None:
                self.spells += 1
                self.spell = self.spells
            raise step
        self.spell = None
        async for delta in super()._run(step):
            yield delta


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


@pytest.fixture(autouse=True)
def _empty_floor():
    FLOOR.clear()
    yield
    FLOOR.clear()


def down() -> TierUnavailable:
    return TierUnavailable(DOWN, tier="a")


def request_text(req) -> str:
    return "\n".join(str(m.get("content") or "") for m in req.messages)


@pytest.mark.asyncio
async def test_engine_down_five_turns_in_a_minute_yield_one_spoken_line(store, clock):
    gateway = DownGateway([down()])
    glances: list[str] = []
    engine, sink = make_engine(store, gateway, clock)
    engine.quiet_ack = lambda run: glances.append(run.run_id)

    runs = []
    for i, words in enumerate(WINDOW_WORDS):
        runs.append(await one_turn(engine, his(words, i)))
        clock.advance(12.0)

    spoken = [said(sink, r) for r in runs]
    assert spoken[0] == OFFLINE_NOTICE
    assert spoken[1:] == ["", "", "", ""], "a second line was spoken in the spell"
    assert LOST_LINE not in spoken
    assert glances == runs[1:]
    rows = turns_of(store, "assistant")
    assert [r["text"] for r in rows] == [OFFLINE_NOTICE] + [OFFLINE_ACK] * 4
    assert [recovery(store, r)[0]["outcome"] for r in runs] == (
        ["offline_notice"] + ["offline_ack"] * 4)
    assert len(gateway.requests) == 5, "a retry was sent to an engine that is not there"


@pytest.mark.asyncio
async def test_the_engine_returns_and_the_next_turn_carries_the_held_words(store, clock):
    gateway = DownGateway([down(), down(), down(), [TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    engine.quiet_ack = lambda run: None

    for i, words in enumerate(WINDOW_WORDS[:3]):
        await one_turn(engine, his(words, i))
        clock.advance(12.0)
    run_id = await one_turn(engine, his("Can you hear me now?", 9))

    assert said(sink, run_id) == REPLY
    text = request_text(gateway.requests[-1])
    for words in WINDOW_WORDS[:3]:
        assert words in text, f"held words missing from the first real request: {words!r}"
    assert "Can you hear me now?" in text

    # Read once: the reply after it carries them no more.
    clock.advance(12.0)
    await one_turn(engine, his("And now?", 10))
    assert WINDOW_WORDS[0] not in request_text(gateway.requests[-1])


@pytest.mark.asyncio
async def test_a_new_spell_is_told_again(store, clock):
    gateway = DownGateway([down(), down(), [TextDelta(text=REPLY)], down(), down()])
    engine, sink = make_engine(store, gateway, clock)
    engine.quiet_ack = lambda run: None

    runs = []
    for i in range(5):
        runs.append(await one_turn(engine, his(f"turn {i}", i)))
        clock.advance(12.0)
    assert [said(sink, r) for r in runs] == [OFFLINE_NOTICE, "", REPLY, OFFLINE_NOTICE, ""]


@pytest.mark.asyncio
async def test_the_gateway_keeps_the_down_state_from_its_own_calls():
    up = {"serving": False}

    def handle(request: httpx.Request) -> httpx.Response:
        if not up["serving"]:
            raise httpx.ConnectError("All connection attempts failed", request=request)
        body = ('data: {"choices":[{"delta":{"content":"hi"},"finish_reason":"stop"}]}\n\n'
                "data: [DONE]\n\n")
        return httpx.Response(200, text=body,
                              headers={"content-type": "text/event-stream"})

    gateway = ModelGateway(
        GatewayConfig(a=TierConfig(base_url="http://tier-a.test", served_model_name="a"),
                      b=TierConfig(base_url="http://tier-b.test", served_model_name="b")),
        transport=httpx.MockTransport(handle))
    req = TurnRequest(tier="a", priority=0, deadline_s=5.0,
                      messages=[{"role": "user", "content": "hello"}], max_tokens=8)

    async def call():
        async for _ in gateway.stream_turn(req):
            pass

    try:
        assert gateway.engine_down("a") is None
        with pytest.raises(TierUnavailable):
            await call()
        first = gateway.engine_down("a")
        assert isinstance(first, int)
        with pytest.raises(TierUnavailable):
            await call()
        assert gateway.engine_down("a") == first, "one spell, one number"
        up["serving"] = True
        await call()
        assert gateway.engine_down("a") is None
        up["serving"] = False
        with pytest.raises(TierUnavailable):
            await call()
        assert gateway.engine_down("a") not in (None, first)
    finally:
        await gateway.aclose()


# ---------------------------------------------------------------- the history


def _rows() -> list[dict]:
    """His turns and the robot's lines, in the window's shape: two lost lines,
    a notice, an ack, then a real reply. Stamps from now, not a literal."""
    t0 = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5)

    def ts(i: int) -> str:
        return (t0 + dt.timedelta(seconds=9 * i)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    lines = [
        ("user", "Hey robot.", None), ("assistant", LOST_LINE, "spoken"),
        ("user", "Oh, you're rebooting. Fine.", None), ("assistant", LOST_LINE, "cut"),
        ("user", "Hello.", None), ("assistant", OFFLINE_NOTICE, "spoken"),
        ("user", "Go on.", None), ("assistant", OFFLINE_ACK, "silent"),
        ("user", "Can't hear you, Allison.", None),
        ("assistant", "Two seats, and game physics took it personally.", "spoken"),
    ]
    rows = []
    for i, (role, text, outcome) in enumerate(lines):
        row = {"id": i + 1, "role": role, "text": text, "run_id": f"r{i // 2}",
               "ts": ts(i), "session_id": "reachy"}
        if role == "user":
            row.update(source="voice", speaker="speaker_1")
        else:
            row["speech_outcome"] = outcome
        rows.append(row)
    return rows


def test_a_lost_line_is_absent_from_the_history_region():
    region = SessionHistory("reachy", block=1600)
    region.append_rows(_rows())
    text = region.lines_text()
    for canned in (LOST_LINE, OFFLINE_NOTICE, OFFLINE_ACK, "Sorry, I lost that"):
        assert canned not in text
    for words in ("Hey robot.", "Oh, you're rebooting. Fine.", "Hello.", "Go on."):
        assert words in text, f"his words left the region: {words!r}"
    assert "game physics" in text


def test_a_lost_line_is_absent_from_the_history_tail():
    lines = tail_lines(_rows())
    contents = [line.content for line in lines]
    assert not any("Sorry, I lost that" in c or OFFLINE_NOTICE in c or OFFLINE_ACK in c
                   for c in contents)
    assert [line.role for line in lines if line.role == "assistant"] == ["assistant"]
    assert sum(1 for line in lines if line.role == "user") == 5
