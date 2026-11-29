"""Brief 383: the transcript as the model sees it.

Gx10-2's read of the 2026-11-07 04:19Z exchange, on Ryan's report "it often
acts like it has no idea what was just said by it or to it": no turn was lost,
but the model saw him as `speaker_1:` in the history and `Ryan:` on the live
line, every "Ryan" it read was a third-person note about him, the newest lines
sat after a filler block that ended "ignore it", and every per-turn reseal had
failed since boot because roon's tools registered while `realign_and_rewarm`
was running and were never counted (15 tools in the prefix, 23 on the turn).

One test per item the brief names, each seen red on the pre-383 tree:

1. his name in the history, and the binding kept while the room holds him
   (decision 151), yielding to a contradicting face;
2. the filler never says "ignore it" of what follows;
3. a registration during the realign is counted, and the seal holds after it.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import pathlib
import time

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.context import align as align_mod
from brain.context import history as history_mod
from brain.context.align import BlockSize
from brain.context.history import LAYOUT_PER_TURN, HistorySource, SessionHistory
from brain.gateway import UsageDelta
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import binder as binder_mod

from perception import track as track_mod
from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_speaker_binder import (
    EPOCH,
    bindings,
    engine_for,
    face,
    last_user_seq,
    write_feed,
)
from tests.test_prefix_warm import tool

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture
def feed(tmp_path):
    return tmp_path / "faces.json"


def _iso(epoch: float) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.UTC).isoformat().replace("+00:00", "Z")


def room_saw(store, name: str, *, ago_s: float) -> None:
    """The room model's own record of its last sighting of `name`: the
    `entities` row `id:<name>` perception stamps on every sighting."""
    store.set("entities", f"id:{name}", {
        "kind": "person", "label": name, "last_seen": _iso(time.time() - ago_s),
        "confidence": 0.0, "source": "head", "frame": "head_camera",
    }, writer="perception")


async def voice(engine, text: str, speaker: str = "speaker_1") -> None:
    await engine.submit(binder_mod_turn(text, speaker))
    await engine.drain()


def binder_mod_turn(text: str, speaker: str):
    from brain.turn import Turn

    return Turn(text=text, speaker=speaker, speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE)


# ==========================================================================
# 1. his name in the history
# ==========================================================================


def test_a_bound_speaker_1_renders_as_Ryan_in_history_and_an_unbound_speaker_2_as_its_tag(store):
    """The history line uses the live line's own resolution (`binder.label_for`
    on the row's own `<epoch>:<turn_seq>:<tag>`), so the model sees one
    speaker where there was one."""
    for seq, (speaker, text, reply) in enumerate(
            [("speaker_1", "the kettle is on", "Lovely."),
             ("speaker_2", "who is that", "Not sure yet.")], start=1):
        store.append("turns", {"session_id": SESSION, "role": "user", "turn_seq": seq * 2 - 1,
                               "text": text, "speaker": speaker, "speaker_epoch": EPOCH,
                               "run_id": f"r{seq}"}, writer="test")
        store.append("turns", {"session_id": SESSION, "role": "assistant",
                               "turn_seq": seq * 2, "text": reply, "run_id": f"r{seq}"},
                     writer="test")
    store.set("speaker_bindings", f"{EPOCH}:1:speaker_1",
              {"name": "Ryan", "face_id": "450ed9", "confidence": 0.975,
               "bound_by": "face", "seq_floor": 1}, writer="brain.turn")

    region = SessionHistory(SESSION, block=1600)
    HistorySource(store).refresh(region)
    lines = [e.line for e in region.entries]

    assert "Ryan: the kettle is on" in lines, lines
    assert not any(line.startswith("speaker_1:") for line in lines), lines
    assert "speaker_2: who is that" in lines, lines
    #: and the store's row keeps its raw tag, by contract
    assert store.query("turns", where={"turn_seq": 1})[0]["speaker"] == "speaker_1"


# ==========================================================================
# 1. ... and the binding is kept while the room model holds him (decision 151)
# ==========================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("now_in_view", ["nobody", "crowd"])
async def test_speaker_1_five_minutes_after_his_face_with_him_present_in_the_room_is_bound(
        store, feed, now_in_view):
    """Bound by his face once; five minutes later nobody (or two people) in
    view, and the room model still holds him -- so the tag is still his."""
    write_feed(feed, [face("450ed9", label="Ryan", status="known")])
    engine = engine_for(store, feed)
    await voice(engine, "hello")
    assert bindings(store, "speaker_1")["name"] == "Ryan"

    room_saw(store, "Ryan", ago_s=300.0)
    write_feed(feed, [] if now_in_view == "nobody" else
               [face("450ed9", track_id=1), face("p2", track_id=2)])
    await voice(engine, "what was I saying")

    row = bindings(store, "speaker_1", seq=last_user_seq(store))
    assert row is not None and row["name"] == "Ryan", row
    assert row["bound_by"] == {"nobody": binder_mod.RULE_STANDING_NOBODY,
                               "crowd": binder_mod.RULE_STANDING_CROWD}[now_in_view]
    assert engine.label_for("speaker_1", EPOCH, last_user_seq(store)) == "Ryan"


@pytest.mark.asyncio
async def test_speaker_1_after_the_room_has_expired_him_is_not_bound(store, feed):
    """The room's own expiry, `IDENTITY_LINGER_S`, and no timer of ours: held
    while the room holds him, lapsed the turn after it lets him go."""
    write_feed(feed, [face("450ed9", label="Ryan", status="known")])
    engine = engine_for(store, feed)
    await voice(engine, "hello")
    room_saw(store, "Ryan", ago_s=track_mod.IDENTITY_LINGER_S - 5.0)
    write_feed(feed, [])
    await voice(engine, "still here")
    assert bindings(store, "speaker_1", seq=last_user_seq(store))["name"] == "Ryan"

    room_saw(store, "Ryan", ago_s=track_mod.IDENTITY_LINGER_S + 5.0)
    write_feed(feed, [])
    await voice(engine, "anyone there")

    assert bindings(store, "speaker_1", seq=last_user_seq(store)) is None
    assert engine.label_for("speaker_1", EPOCH, last_user_seq(store)) == "speaker_1"


@pytest.mark.asyncio
async def test_a_different_known_face_alone_in_view_rebinds_that_turn_to_that_face(store, feed):
    write_feed(feed, [face("450ed9", label="Ryan", status="known")])
    engine = engine_for(store, feed)
    await voice(engine, "hello")
    room_saw(store, "Ryan", ago_s=10.0)

    write_feed(feed, [face("a77c01", label="Ana", status="known")])
    await voice(engine, "it's me now")

    row = bindings(store, "speaker_1", seq=last_user_seq(store))
    assert (row["name"], row["face_id"], row["bound_by"]) == (
        "Ana", "a77c01", binder_mod.RULE_FACE_REBIND)


@pytest.mark.asyncio
async def test_an_unnamed_stranger_alone_in_view_is_not_called_Ryan(store, feed):
    """The 2026-09 case the per-turn key was built against: the face in view is
    not his, so the standing binding does not name this turn."""
    write_feed(feed, [face("450ed9", label="Ryan", status="known")])
    engine = engine_for(store, feed)
    await voice(engine, "hello")
    room_saw(store, "Ryan", ago_s=10.0)

    write_feed(feed, [face("5e25b8")])
    await voice(engine, "hi robot")

    row = bindings(store, "speaker_1", seq=last_user_seq(store))
    assert row["name"] is None and row["face_id"] == "5e25b8", row
    assert row["bound_by"] == binder_mod.RULE_FACE_UNNAMED


def test_the_linger_is_the_room_models_own_constant():
    """Mirrored because the brain does not import perception; held equal here."""
    assert binder_mod.ROOM_IDENTITY_LINGER_S == track_mod.IDENTITY_LINGER_S


# ==========================================================================
# 1. ... the summary quotes once, and a presence row is a note
# ==========================================================================


def test_the_summarys_quoted_reply_has_one_label(monkeypatch):
    """With line stamps on, the line is `19:48 Reachy: ...`, and the quote
    used to be `Reachy: "19:48 Reachy: ..."`."""
    monkeypatch.setenv(history_mod.HISTORY_LINE_STAMPS_ENV, "1")
    region = SessionHistory(SESSION, block=1600, robot_label="Reachy",
                            tz=dt.UTC)
    entry = region._entry(7, "r7", "assistant", {
        "role": "assistant", "text": "I can hear the kettle.",
        "ts": _iso(time.time() - 60.0)})
    assert entry is not None and "Reachy:" in entry.line
    quoted = entry.quoted()
    assert quoted == 'Reachy: "I can hear the kettle."', quoted
    assert quoted.count("Reachy:") == 1, quoted


def test_a_presence_row_is_not_under_Reachy():
    region = SessionHistory(SESSION, block=1600, robot_label="Reachy")
    entry = region._entry(3, "r3", "user", {
        "role": "user", "source": "presence", "text": "Ryan just arrived",
        "speaker": None})
    #: BRIEF 398 goes further than 383's unlabelled note: the row renders no
    #: line at all -- under Reachy, under the user, or as a note -- and the
    #: wake reaches the model in its own turn's system position instead.
    assert entry is None, entry


# ==========================================================================
# 2. the filler never says "ignore it" of what follows
# ==========================================================================


def _stub(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def test_the_filler_header_says_the_conversation_continues(store):
    """And the newest turns -- which the per-turn layout appends AFTER the
    padding -- follow a header that points forward at them."""
    asm = ContextAssembler(PROMPTS, count_tokens=_stub, history=HistorySource(store),
                           history_layout=LAYOUT_PER_TURN)
    asm.align(_stub)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "first question",
                           "run_id": "r1"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "first answer", "run_id": "r1"}, writer="test")
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, _stub)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "the newest words",
                           "run_id": "r2"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "the newest reply", "run_id": "r2"}, writer="test")

    system = asm.build("x", session_id=SESSION).messages[0]["content"]
    header = "## Block alignment filler"
    last = system.rindex(header)
    after = system[last:]
    assert "the newest words" in after and "the newest reply" in after, (
        "precondition: the unsealed turns sit after the padding")
    head = after[:after.index(")") + 1].lower()
    #: BRIEF 384: planning's sentence -- the newest lines follow
    assert "the newest lines follow" in head, head
    for at in [i for i in range(len(system)) if system.startswith(header, i)]:
        filler_head = system[at:system.index(")", at) + 1].lower()
        assert "ignore" not in filler_head, ("no filler header says ignore it", filler_head)
    assert align_mod.ALIGN_HEAD.strip() in system


# ==========================================================================
# 3. the registration race
# ==========================================================================


class HeldGateway:
    """Every warm waits on `release`, so a registration can land mid-task."""

    def __init__(self) -> None:
        self.requests: list = []
        self.release = asyncio.Event()
        self.started = asyncio.Event()

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        self.started.set()
        await self.release.wait()
        yield UsageDelta(prompt_tokens=100, cached_tokens=96, completion_tokens=1)


def raced_brain(store=None) -> Brain:
    """An aligned brain whose counter, like the real one, renders the CURRENT
    registry when it is not handed specs (`Brain.prefix_token_counter`)."""
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A))
    brain.gateway = HeldGateway()
    brain.tools = ToolRegistry()
    brain.tools.register_family("camera", [tool("camera", family="camera")])
    brain.block_size = BlockSize(8, "env", "a tiny block, so the test can count")
    brain.assembler = ContextAssembler(
        PROMPTS, block=8, count_tokens=lambda t: len(t.split()),
        history=HistorySource(store) if store is not None else None,
        history_layout=LAYOUT_PER_TURN)

    def counter(specs=None):
        use = brain.warm_tool_specs() if specs is None else specs
        extra = len(use or ())
        return lambda text: len(text.split()) + extra

    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    brain._align()
    brain.tools.subscribe(brain._on_tools_changed)
    return brain


async def _register_during_the_task(brain: Brain) -> dict:
    brain.tools.register_family("home_assistant", [tool("ha_light", family="home_assistant")])
    task = brain._realign_task
    assert task is not None
    await asyncio.wait_for(brain.gateway.started.wait(), 5)   # the task is re-warming
    brain.tools.register_family("roon", [tool(f"roon_{i}", family="roon") for i in range(8)])
    assert brain._realign_task is task, "no second task: the running one must count it"
    brain.gateway.release.set()
    return await asyncio.wait_for(task, 5)


@pytest.mark.asyncio
async def test_a_registration_during_the_task_yields_a_second_realign_and_a_prefix_that_counts_it():
    brain = raced_brain()
    result = await _register_during_the_task(brain)

    assert result["ok"] is True
    assert brain.aligned_tool_specs == brain.warm_tool_specs(), (
        "the prefix counts every tool the turn sends")
    assert result["tools"] == 10
    assert result["passes"] == 2, result
    health = brain.health()
    assert health["prefix_tools"] == health["turn_tools"] == 10
    assert health["prefix_tools_differ"] is False


@pytest.mark.asyncio
async def test_health_says_when_the_prefix_and_the_turn_differ():
    brain = raced_brain()
    brain.config.tool_realign = False
    brain.tools.register_family("roon", [tool("roon_play", family="roon")])
    health = brain.health()
    assert (health["prefix_tools"], health["turn_tools"]) == (1, 2)
    assert health["prefix_tools_differ"] is True


@pytest.mark.asyncio
async def test_the_seal_succeeds_after_two_registrations_in_a_row(store):
    """The per-turn reseal counts with the CURRENT registry; on 2026-11-07 it
    was refused as stale on every turn after roon's registration."""
    brain = raced_brain(store)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "hello there",
                           "run_id": "r1"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "hi",
                           "run_id": "r1"}, writer="test")
    brain.assembler.refresh_history(SESSION)

    await _register_during_the_task(brain)

    store.append("turns", {"session_id": SESSION, "role": "user", "text": "next one",
                           "run_id": "r2"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "ok",
                           "run_id": "r2"}, writer="test")
    brain.assembler.refresh_history(SESSION)
    # Raises StaleAlignmentError when the prefix was aligned without roon.
    brain.assembler.seal_history(SESSION, brain.prefix_token_counter())
    assert brain.health()["history_reseed"]["ok"] is True
