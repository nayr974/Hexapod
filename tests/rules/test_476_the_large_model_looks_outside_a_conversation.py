"""BRIEF 476: outside a conversation the large model does the looking, and a
live turn cancels it at once (decision 186).

(1) The subconscious's look: an idle scene and a frame sends the frame to
    TIER A for a plain account, and the pass (Tier B) thinks over THAT TEXT
    with no image; in a conversation the pass runs as before. The row says
    which eye it had (`eye: a|b|none`).
(2) The minute gist picks its tier by the same switch; the row carries `tier`.
(3) Both looks are ambient Tier A calls: `abort_ambient` closes the brain's on
    the onset itself, the gist's existing onset watch closes its own; a
    cancelled look writes `cancelled: onset` and its `ms`, and is never
    re-sent.
(4) The warm's cached count around a look: a guard compares the periodic
    warm before and after a Tier A look at an unchanged prompt; a drop trips a
    latch that sends every look back to Tier B.

Every instant is derived from a row this file seeds; no date literal. Stores
are tmp_path files or doubles; no model is called.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import httpx
import numpy as np
import pytest
from brain.social import rows as social_rows
from brain.store import Store
from mind.common import append_ledger, read_state, write_state

from brain import row_keys as bk
from perception import gist as gist_mod
from perception import row_keys as pk

from .test_457_the_subconscious_notices import (
    Gateway,
    Mind,
    Onset,
    images,
    present,
    sc,
    seeded_now,
    sev,
    thought,
    user_text,
)
from .test_457_the_subconscious_notices import rows as thought_rows

FRAME = "data:image/jpeg;base64,AAAA"
SEEN_TEXT = "A man in a grey hoodie sits at a desk holding a green mug."


def look_mod():
    import importlib

    return importlib.import_module("brain.mind_loop.look")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-476.db") as handle:
        yield handle


class LookGateway(Gateway):
    """457's Tier B double, plus Tier A's `complete` and `abort_ambient`."""

    def __init__(self, replies, *, look_text: str = SEEN_TEXT,
                 look_gate: asyncio.Event | None = None) -> None:
        super().__init__(replies)
        self.look_text = look_text
        self.look_gate = look_gate
        self.looks: list[Any] = []
        self.aborts: list[dict[str, Any]] = []
        self._inflight: asyncio.Future | None = None

    async def complete(self, req: Any) -> Any:
        from brain.gateway import AmbientAborted
        from brain.gateway.types import Completion, Usage

        self.looks.append(req)
        if self.look_gate is not None:
            self._inflight = asyncio.ensure_future(self.look_gate.wait())
            try:
                await self._inflight
            except asyncio.CancelledError:
                if self.aborts:
                    raise AmbientAborted("aborted", tier="a", priority=1,
                                         consumer="x") from None
                raise
        return Completion(text=self.look_text, usage=Usage(
            prompt_tokens=420, cached_tokens=0, completion_tokens=24),
            finish_reason="stop")

    def abort_ambient(self, *, tier="a", reason="voice", consumer=None):
        self.aborts.append({"tier": tier, "reason": reason, "consumer": consumer})
        if self._inflight is not None and not self._inflight.done():
            self._inflight.cancel()
            return [consumer or "ambient"]
        return []


def bench(store, replies, *, gw=None, onset=None, warm=None):
    now = seeded_now(store)
    present(store, now)
    gw = gw or LookGateway(replies)
    mind = Mind(store, [now], gw)
    if warm is not None:
        mind.warm_last = warm
    fac = sc().Subconscious(mind, onset=onset or Onset(), speaking=lambda: False,
                            frame=lambda: FRAME,
                            room_text=lambda _now: "ROOM: Ryan at the desk")
    fac.read_rows(now)
    return fac, gw


def scene(store, state: str) -> None:
    store.set("state", social_rows.SCENE_STATE, {"json": {
        "conversation": {"state": state, "ended": state == social_rows.CONVERSATION_IDLE}}},
        writer="test")


def look_rows(store) -> list[dict[str, Any]]:
    mod = sc()
    return [r["json"] for r in store.query("ledger", where={"source": mod.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == bk.LOOK_EVENT]


# ------------------------------------------------------------ (1) the look


@pytest.mark.asyncio
async def test_an_idle_scene_and_a_frame_sends_the_look_to_tier_a_and_the_pass_carries_its_text(
        store):
    """WHAT REDS THIS (pre-476): the frame went to Tier B inside the pass call
    itself; nothing was sent to Tier A and no account text existed."""
    fac, gw = bench(store, [thought("notice")])
    scene(store, social_rows.CONVERSATION_IDLE)
    sev(store)
    await fac.run()
    await fac._task
    assert len(gw.looks) == 1, "no look went to Tier A"
    req = gw.looks[0]
    assert (req.tier, req.priority) == ("a", 1)
    assert req.tags["consumer"] == look_mod().CONSUMER
    assert sum(1 for m in req.messages if isinstance(m["content"], list)
               for p in m["content"] if p.get("type") == "image_url") == 1
    system = req.messages[0]["content"]
    assert "cannot tell" in system and "guess" in system
    #: the pass thinks over the TEXT: no image on Tier B, the account in it
    assert len(gw.calls) == 1
    assert images(gw.calls[0]) == 0
    assert SEEN_TEXT in user_text(gw.calls[0])
    got = thought_rows(store)
    assert got[-1][bk.LOOK_EYE] == bk.EYE_A
    looked = look_rows(store)
    assert len(looked) == 1
    assert looked[0][bk.LOOK_TIER] == "a" and looked[0][bk.LOOK_CANCELLED] is None
    assert isinstance(looked[0][bk.LOOK_MS], int)


@pytest.mark.asyncio
@pytest.mark.parametrize("state", [social_rows.CONVERSATION_TO_ROBOT,
                                   social_rows.CONVERSATION_SPEAKING])
async def test_an_active_conversation_sends_no_look_to_tier_a(store, state):
    """WHAT REDS THIS (pre-476): the row carried no `eye`."""
    fac, gw = bench(store, [thought("notice")])
    scene(store, state)
    sev(store)
    await fac.run()
    await fac._task
    assert gw.looks == []
    assert images(gw.calls[0]) == 1, "in a conversation the pass looks as before"
    assert thought_rows(store)[-1][bk.LOOK_EYE] == bk.EYE_B
    assert look_rows(store) == []


@pytest.mark.asyncio
async def test_a_spoken_start_has_no_eye(store):
    from .test_457_the_subconscious_notices import said

    fac, gw = bench(store, [thought("feel", text="tea, then")])
    said(store, "I think I'll make tea")
    await fac.run()
    await fac._task
    assert gw.looks == [] and images(gw.calls[0]) == 0
    assert thought_rows(store)[-1][bk.LOOK_EYE] == bk.EYE_NONE


@pytest.mark.asyncio
async def test_a_failed_look_falls_back_to_the_small_models_eye(store):
    class Down(LookGateway):
        async def complete(self, req):
            self.looks.append(req)
            raise ConnectionError("tier a down")

    fac, gw = bench(store, [thought("notice")], gw=Down([thought("notice")]))
    sev(store)
    await fac.run()
    await fac._task
    assert len(gw.looks) == 1
    assert images(gw.calls[0]) == 1
    assert thought_rows(store)[-1][bk.LOOK_EYE] == bk.EYE_B
    assert look_rows(store)[-1]["ok"] is False


# ------------------------------------------------- (3) a live turn cancels it


@pytest.mark.asyncio
async def test_an_onset_during_the_look_closes_the_call_and_the_row_reads_cancelled_onset(store):
    """WHAT REDS THIS (pre-476): there was no Tier A look to close."""
    onset = Onset()
    gw = LookGateway([thought("notice")], look_gate=asyncio.Event())
    fac, gw = bench(store, [], gw=gw, onset=onset)
    row = sev(store)
    await fac.run()
    for _ in range(100):
        if gw.looks:
            break
        await asyncio.sleep(0.01)
    assert gw.looks, "the look must be in flight"
    onset.busy, onset.seq = True, onset.seq + 1
    await asyncio.wait_for(fac._task, timeout=2.0)
    assert gw.aborts and gw.aborts[0]["consumer"] == look_mod().CONSUMER
    assert gw.aborts[0]["tier"] == "a"
    assert gw.calls == [], "the pass must not run on after a cancelled look"
    looked = look_rows(store)
    assert len(looked) == 1
    assert looked[0][bk.LOOK_CANCELLED] == bk.CANCELLED_ONSET
    assert isinstance(looked[0][bk.LOOK_MS], int) and looked[0][bk.LOOK_MS] >= 0
    assert thought_rows(store) == []
    assert [(e.table, e.row_id) for e in fac.waiting] == [("ledger", row)]


@pytest.mark.asyncio
async def test_the_cancelled_look_is_not_re_sent(store):
    onset = Onset()
    gate = asyncio.Event()
    gw = LookGateway([thought("notice")], look_gate=gate)
    fac, gw = bench(store, [], gw=gw, onset=onset)
    sev(store)
    await fac.run()
    for _ in range(100):
        if gw.looks:
            break
        await asyncio.sleep(0.01)
    onset.busy, onset.seq = True, onset.seq + 1
    await asyncio.wait_for(fac._task, timeout=2.0)
    onset.busy = False
    gate.set()
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    assert len(gw.looks) == 1, "the cancelled look was sent again"
    assert len(gw.calls) == 1
    assert thought_rows(store)[-1][bk.LOOK_EYE] == bk.EYE_B


def _mock_gateway(handler):
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="b"),
    )
    return ModelGateway(config, transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_the_look_is_an_ambient_call_that_abort_ambient_closes():
    """The real gateway: the look is registered (tier a, priority 1), so the
    turn path's `abort_ambient` closes it, and so does the look's own onset
    watch through the same call."""
    hang = asyncio.Event()

    async def handler(_request):
        await hang.wait()
        return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})

    for who in ("turn", "onset"):
        gw = _mock_gateway(handler)
        onset = Onset()
        try:
            task = asyncio.ensure_future(look_mod().look(gw, FRAME, onset=onset))
            for _ in range(200):
                if gw.ambient_in_flight(tier="a"):
                    break
                await asyncio.sleep(0.01)
            flight = gw.ambient_in_flight(tier="a")
            assert flight and flight[0]["consumer"] == look_mod().CONSUMER
            if who == "turn":
                assert gw.abort_ambient(reason="voice:reachy") == [look_mod().CONSUMER]
            else:
                onset.busy, onset.seq = True, onset.seq + 1
            got = await asyncio.wait_for(task, timeout=2.0)
            assert got.cancelled == bk.CANCELLED_ONSET, who
            assert got.ok is False and got.text == ""
            assert gw.ambient_aborts == {look_mod().CONSUMER: 1}
        finally:
            await gw.aclose()
    hang.set()


# ------------------------------------------------------- (4) the warm guard


def _warm(at: float, cached: int, prompt: int = 22417) -> dict[str, Any]:
    return {"at": at, "ok": True, "prompt_tokens": prompt, "cached_tokens": cached}


@pytest.mark.asyncio
async def test_the_warms_cached_count_is_unchanged_around_a_look(store):
    """The guard reads the periodic warm before the look and the first warm
    after it. An unchanged prompt with an unchanged cached count keeps the
    look on Tier A; the same prompt with fewer cached tokens is an eviction
    and trips the latch, after which no look goes to Tier A."""
    box: list[dict[str, Any] | None] = [None]
    fac, gw = bench(store, [thought("notice"), thought("feel", text="the mug again"),
                            thought("notice", text="he stands")],
                    warm=lambda: box[0])
    t0 = time.time()
    box[0] = _warm(t0 - 60, 22400)
    sev(store)
    await fac.run()
    await fac._task
    assert len(gw.looks) == 1
    #: the next warm, after the look, at the same prompt and the same count
    box[0] = _warm(time.time() + 1, 22400)
    await fac.run()
    guard = read_state(store, bk.LOOK_GUARD_STATE) or {}
    assert guard.get(bk.LOOK_GUARD_KEPT) == 1 and not guard.get(bk.LOOK_GUARD_TRIPPED)
    sev(store, "Ryan sets the mug down by the keyboard")
    await fac.run()
    await fac._task
    assert len(gw.looks) == 2, "a kept warm keeps the look on Tier A"
    #: the warm after the second look lost blocks at the same prompt
    box[0] = _warm(time.time() + 2, 6400)
    await fac.run()
    guard = read_state(store, bk.LOOK_GUARD_STATE) or {}
    tripped = guard.get(bk.LOOK_GUARD_TRIPPED)
    assert tripped and tripped["before"]["cached_tokens"] == 22400
    assert tripped["after"]["cached_tokens"] == 6400
    sev(store, "Ryan stands up from the chair")
    await fac.run()
    await fac._task
    assert len(gw.looks) == 2, "a tripped guard sent a look to Tier A"
    assert thought_rows(store)[-1][bk.LOOK_EYE] == bk.EYE_B


def test_a_changed_prompt_is_not_an_eviction(store):
    mod = look_mod()
    now = time.time()
    mod.note_look(store, _warm(now - 60, 22400), ended_at=now)
    assert mod.check_warm(store, _warm(now + 5, 19200, prompt=20817)) == mod.KEPT
    assert not (read_state(store, bk.LOOK_GUARD_STATE) or {}).get(bk.LOOK_GUARD_TRIPPED)


def test_a_warm_before_the_look_ended_decides_nothing(store):
    mod = look_mod()
    now = time.time()
    mod.note_look(store, _warm(now - 60, 22400), ended_at=now)
    assert mod.check_warm(store, _warm(now - 60, 22400)) is None
    assert mod.check_warm(store, _warm(now - 1, 6400)) is None


def test_a_gist_look_on_tier_a_is_guarded_too(store):
    """A `gist_call` row with tier a, read by the subconscious's row reader,
    is a Tier A look the next warm is checked against."""
    box = [_warm(time.time() - 60, 22400)]
    fac, _gw = bench(store, [], warm=lambda: box[0])
    append_ledger(store, "perception", {"event": "gist_call", "tier": "a", "ok": True},
                  writer="test")
    fac.read_rows(time.time())
    box[0] = _warm(time.time() + 1, 3200)
    fac.check_warm()
    assert (read_state(store, bk.LOOK_GUARD_STATE) or {}).get(bk.LOOK_GUARD_TRIPPED)


def test_a_restart_rearms_the_look(store):
    write_state(store, bk.LOOK_GUARD_STATE, {bk.LOOK_GUARD_TRIPPED: {"at": 1.0}},
                writer="test")
    fac, _gw = bench(store, [])
    fac.check_warm()
    assert not (read_state(store, bk.LOOK_GUARD_STATE) or {}).get(bk.LOOK_GUARD_TRIPPED)


# --------------------------------------------------------- (2) the gist


class _Faces:
    def __init__(self):
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        self._frame = frame
        self.last = type("L", (), {"fresh": True, "etag": "x",
                                   "frame_wh": (1920, 1080)})()


class _Client:
    def __init__(self, tier: str) -> None:
        self.tier = tier
        self.calls: list[Any] = []
        self.done = threading.Event()
        self.block: threading.Event | None = None
        self.aborts = 0
        self.aborts_missed = 0
        self._aborted = False

    def complete(self, messages):
        self.calls.append(messages)
        self.done.set()
        if self.block is not None:
            self.block.wait(5.0)
        if self._aborted:
            raise gist_mod.GistAborted("shut down for voice")
        return ("a lamp and a desk.", {"prompt_tokens": 306, "completion_tokens": 9},
                "stop")

    def abort(self):
        self.aborts += 1
        self._aborted = True
        if self.block is not None:
            self.block.set()
        return True

    def describe(self):
        return {"url": "http://192.0.2.1:8004", "model": f"tier-{self.tier}"}


class _GistStore:
    def __init__(self, state=()):
        self.appends: list[dict[str, Any]] = []
        self.state = list(state)

    def append(self, value, *, writer="x"):
        self.appends.append(value)

    def query(self, table, where=None, order=None, limit=None):
        if table != "state":
            return []
        rows = [r for r in self.state
                if all(r.get(k) == v for k, v in (where or {}).items())]
        return rows[:limit or 100]

    def rows(self, event):
        return [v for v in self.appends if v.get("event") == event]


class _GistOnset:
    enabled = True

    def __init__(self, busy=False):
        self.busy = busy

    def read(self):
        from perception.speech_onset import OnsetState

        now = time.time()
        return OnsetState(bool(self.busy), "speech" if self.busy else "quiet", seq=1,
                          pid=1, first_voiced_wall=now, open_wall=now, written_wall=now,
                          deadline_wall=now + 30, session_id="reachy", run_id="r1")

    def describe(self):
        return {"enabled": True}


def _scene_row(state: str) -> dict[str, Any]:
    return {"id": 1, "key": pk.SCENE_STATE_KEY,
            "json": {"conversation": {"state": state}}}


def _gist(store, onset, a, b):
    stage = gist_mod.GistStage(_Faces(), client=b, client_a=a, clock=lambda: 0.0,
                               store=store, wall=time.time, speech=None,
                               yield_to_speech=False, onset=onset)
    return stage


def _slot():
    from perception.ingest_head import FrameSlot

    return FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0, dark_s=0.0,
                     frozen_s=0.0, camera_ok=True)


def _settle(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.005)
    return False


@pytest.mark.parametrize("state,onset_busy,tripped,want", [
    ("idle", False, False, "a"),
    ("to_robot", False, False, "b"),
    ("speaking", False, False, "b"),
    ("idle", True, False, "b"),
    ("idle", False, True, "b"),
])
def test_the_gist_picks_its_tier_by_the_same_switch(state, onset_busy, tripped, want):
    """WHAT REDS THIS (pre-476): `GistStage` took one client, Tier B's."""
    rows = [_scene_row(state)]
    if tripped:
        rows.append({"id": 2, "key": pk.LOOK_GUARD_STATE,
                     "json": {pk.LOOK_GUARD_TRIPPED: {"at": 1.0}}})
    store = _GistStore(rows)
    a, b = _Client("a"), _Client("b")
    stage = _gist(store, _GistOnset(onset_busy), a, b)
    try:
        stage(_slot())
        assert _settle(lambda: stage.counters.ok + stage.counters.aborted
                       + stage.counters.failed == 1)
        stage(_slot())  # drains the row
        assert (len(a.calls), len(b.calls)) == ((1, 0) if want == "a" else (0, 1))
        row = store.rows(gist_mod.ROW_CALL)[0]
        assert row[pk.LOOK_TIER] == want
        assert row[pk.LOOK_CANCELLED] is None
    finally:
        stage.close()


def test_the_call_row_is_queued_before_the_counter_says_the_call_is_done():
    """WHAT REDS THIS: `_do` bumped `ok`/`aborted`/`failed` and only then
    built and queued the `gist_call` row, so a tick that settled on the
    counter could drain before the row existed. A FULL gate's +30 d clock
    run read `rows(ROW_CALL)[0]` -> IndexError once. The worker is held
    0.3 s inside `_call_row` here, which is where a loaded box preempted it.
    """
    store = _GistStore([_scene_row("idle")])
    a, b = _Client("a"), _Client("b")
    stage = _gist(store, _GistOnset(False), a, b)
    built = stage._call_row

    def slow_call_row(result):
        time.sleep(0.3)
        return built(result)

    stage._call_row = slow_call_row
    try:
        stage(_slot())
        assert _settle(lambda: stage.counters.ok + stage.counters.aborted
                       + stage.counters.failed == 1)
        stage(_slot())  # drains the row
        assert len(store.rows(gist_mod.ROW_CALL)) == 1
    finally:
        stage.close()


def test_an_onset_closes_the_gists_tier_a_call_and_its_row_reads_cancelled_onset():
    store = _GistStore([_scene_row("idle")])
    a, b = _Client("a"), _Client("b")
    a.block = threading.Event()
    onset = _GistOnset(False)
    stage = _gist(store, onset, a, b)
    try:
        stage(_slot())
        assert a.done.wait(5.0)
        onset.busy = True
        assert _settle(lambda: stage.counters.aborted == 1)
        assert a.aborts == 1 and b.aborts == 0
        stage(_slot())
        row = store.rows(gist_mod.ROW_CALL)[0]
        assert row[pk.LOOK_TIER] == "a"
        assert row[pk.LOOK_CANCELLED] == pk.CANCELLED_ONSET
        assert isinstance(row[pk.LOOK_MS], int)
        #: dropped, never retried: one call, on A
        assert len(a.calls) == 1 and b.calls == []
    finally:
        stage.close()


def test_a_gist_with_no_tier_a_client_stays_on_tier_b():
    store = _GistStore([_scene_row("idle")])
    b = _Client("b")
    stage = gist_mod.GistStage(_Faces(), client=b, clock=lambda: 0.0, store=store,
                               wall=time.time, speech=None, yield_to_speech=False,
                               onset=_GistOnset(False))
    try:
        stage(_slot())
        assert _settle(lambda: stage.counters.ok == 1)
        assert len(b.calls) == 1
    finally:
        stage.close()


def test_the_switch_keys_are_the_scenes_own():
    assert pk.SCENE_STATE_KEY == social_rows.SCENE_STATE
    assert frozenset(pk.CONVERSATION_ACTIVE) == social_rows.CONVERSATION_ACTIVE_STATES
    assert bk.LOOK_GUARD_STATE == pk.LOOK_GUARD_STATE
