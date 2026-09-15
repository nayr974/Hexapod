"""The robot makes a sound that is not speech. Task 39 Part F.2.

**The finding this file exists for.** `v2.build_sfx` was written by task 37
Part A.3 with the other v2 emitters and **had no caller anywhere in
`brain/src/brain`** -- `grep -rn build_sfx brain/src/brain` returned the
definition, the `__all__` entry and nothing else. The body's half was finished
and waiting: `_on_sfx` handles the frame, nine banks are rendered at
construction (361,564 bytes, synthesised, no asset file), `beeps_enabled` is
true, and `sfx.played` on the body's `/status` read **0**. So the robot had
never made a sound that was not speech, and there was no way to test the
speaker path without a whole LLM reply -- which is exactly what made an hour
of diagnosis on 2026-09-15 cost an hour.

Two things close it, and this file owns both:

1. The tap that sends `sfx` on the two events the brain owns, with the old
   app's cadence (`brain/body/sfx.py` carries the RRRobot lines).
2. `POST /api/robot/beep`, behind the same token as every other robot action,
   so the speaker can be asked directly.

The bank names are the load-bearing part and they are checked against the
body's real `SfxBanks`, never retyped: a name that is right in the brain and
wrong on the body is dropped with an INFO line on a Pi, which is silence.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
from typing import Any

import jsonschema
import pytest
from body.shell import sfx as body_sfx
from brain.body import Hub, v2
from brain.body import sfx as brain_sfx
from brain.console import EventBus, mount_console
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
TOKEN = "console-token-for-the-tests"

#: The schema pins `run_id` to `^r[0-9a-f]{12}$` (v1 `engine.py:330-331`,
#: unchanged in v2), so the tap's frames are validated against real ones.
RUN_1 = "r0f3a91c4b2d6"
RUN_2 = "r7e12b4d80a35"


def validate(frame: dict) -> dict:
    """Every frame this file builds, against the frozen v2 schema."""
    jsonschema.validate(
        frame, {"$ref": "#/$defs/sfx", "$defs": V2_SCHEMA["$defs"]}
    )
    return frame


class Sink:
    """The downstream of the tap: what the robot would have been sent."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, frame))

    def sfx(self) -> list[dict]:
        return [f for _, f in self.frames if f.get("type") == "sfx"]

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for _, f in self.frames]


@pytest.fixture()
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one (`~/.local/share/hexapod`)."""
    return Store.open(tmp_path / "hexapod.db")


# ==========================================================================
# 1. THE CLOSED SET: one list, checked against the body's real assets
# ==========================================================================


def test_the_brains_bank_list_is_the_bodys_asset_list() -> None:
    """**The two sides share the set, they do not each hold a copy.**

    `v2.SFX_BANKS` is transcribed (the brain does not import the body, and the
    body does not import the brain -- the same rule `POSITION_SOURCES` and
    `CAMERA_DETAIL_REQUIRED` follow), and this is what makes the transcription
    a contract rather than a copy. A bank renamed on the body side fails here,
    in a second, instead of reaching the robot as a frame counted under
    `sfx.dropped_unknown_bank` with an INFO line on a Pi nobody is reading.

    The names in the brief were read off the live robot's `/status` on
    2026-09-15; this asserts them against the code that renders them.
    """
    banks = body_sfx.SfxBanks(16000)
    assert v2.SFX_BANKS == banks.names()
    assert v2.SFX_BANKS == (
        "ack", "ambient", "clobber", "face_lock", "greeting",
        "reject", "thinking", "thinking_intro", "tool",
    )
    # And the two the body loops rather than plays once, which is the dispatch
    # in `_on_sfx` and the only pair a `stop` frame means anything for.
    for bank in v2.SFX_LOOP_BANKS:
        assert bank in v2.SFX_BANKS
    assert set(v2.SFX_LOOP_BANKS) == {"thinking", "ambient"}


def test_an_unknown_bank_cannot_be_constructed() -> None:
    """The emitter is closed even though the wire is open (contract 4.12).

    Seen to fail in the direction that matters: the typo is the realistic
    fault, and before this it produced a frame that validated against the
    schema, went out on the socket, and made no sound.
    """
    for bad in ("thinkng", "chirp", "tool_chirp", "", "ACK"):
        with pytest.raises(ValueError, match="sfx bank must be one of"):
            v2.build_sfx(bad)

    # And every real one builds and validates.
    for bank in v2.SFX_BANKS:
        validate(v2.build_sfx(bank))


def test_the_two_banks_the_tap_names_exist() -> None:
    """The module-level constants, against the same list.

    `brain/body/sfx.py` holds `ambient` and `tool` as its own names; a test
    that only checked `SFX_BANKS` would not catch a typo in one of them.
    """
    assert brain_sfx.THINKING_BANK in v2.SFX_BANKS
    assert brain_sfx.TOOL_BANK in v2.SFX_BANKS
    assert body_sfx.SfxBanks(16000).has(brain_sfx.THINKING_BANK)
    assert body_sfx.SfxBanks(16000).has(brain_sfx.TOOL_BANK)


def test_the_loop_bank_is_ambient_and_that_is_the_old_apps_choice() -> None:
    """**`ambient`, not `thinking`** -- and the reason is measurable here.

    The old app looped `_ambient_bank` and reached `_thinking_bank` only as
    the fallback `self._ambient_bank or self._thinking_bank`
    (`audio_subprocess.py:2443`), which never fired because the ambient bank is
    never empty. The shell reproduces the split in its RENDER, so the choice is
    audible: sending `thinking` would play a bank the old app never played, at
    a level above the one the person lived with.
    """
    assert brain_sfx.THINKING_BANK == "ambient"
    banks = body_sfx.SfxBanks(16000)
    scales = banks.scales()
    assert scales["thinking"] > 0
    # The render is quieter for `ambient` than for `thinking`: `think * 0.6`
    # against `think`, which is the old `_AMBIENT_PEAK` against the louder
    # family. Asserted on the rendered bytes, not on the constants.
    loudest = {
        name: max(max(clip) if clip else 0 for clip in banks.banks[name] or [b""])
        for name in ("ambient", "thinking")
    }
    assert loudest["ambient"] <= loudest["thinking"], (
        "the ambient loop must not be louder than the thinking bank"
    )


# ==========================================================================
# 2. THE TAP: the frame is built and sent on the chosen events
# ==========================================================================


def test_a_tool_call_sends_one_chirp() -> None:
    """Tool START, one chirp, and no end frame exists to send a second on.

    `main.py:641-643` wired the old app's chirp to the brain's `tool_call`
    frame, which this brain emits at `turn/engine.py:2644` before the tool
    runs. There is exactly one `"type": "tool` broadcast in the whole of the
    old brain, so "one per call at the start" is carried, not invented.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "weather", "args": "-"})

    frames = sink.sfx()
    assert len(frames) == 1
    assert frames[0]["bank"] == "tool"
    assert frames[0]["run_id"] == RUN_1
    assert frames[0]["stop"] is False
    validate(frames[0])

    # The robot is served first: the tool_call reached the downstream before
    # the chirp did. A reply must never wait behind a beep.
    assert sink.kinds() == ["tool_call", "sfx"]

    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "clock", "args": "-"})
    assert len(sink.sfx()) == 2, "one chirp per call"
    assert tap.snapshot()["tool_sent"] == 2


@pytest.mark.asyncio
async def test_a_long_hold_starts_the_filler() -> None:
    """The ack arms the wait; the delay elapses; the loop starts.

    `audio_coordinator.py:1762` armed `_kick_thinking_delay()` on an ack with a
    real `run_id`, and `_THINKING_DELAY_S = 1.0` is the wait
    (`audio_coordinator.py:107`). The delay is shortened here and nowhere else;
    the rest is the production path.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": RUN_1})
        assert sink.sfx() == [], "the filler must not play before the wait"
        await asyncio.sleep(0.08)

        frames = sink.sfx()
        assert len(frames) == 1
        assert frames[0]["bank"] == "ambient"
        assert frames[0]["run_id"] == RUN_1
        assert frames[0]["stop"] is False
        validate(frames[0])
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_a_fast_reply_makes_no_sound_at_all() -> None:
    """**The median case, and the whole reason for the delay.**

    "Cancelled on first delta (no sound at all) for the median case (~700 ms
    response)" (`audio_coordinator.py:107`). A robot that chirped on every turn
    would be worse than one that stayed silent, which is the standing rule for
    a sound the person did not ask for.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.2)
    try:
        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": RUN_1})
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0, "text": "Yes."})
        await asyncio.sleep(0.3)
        assert sink.sfx() == [], "a fast reply still made a noise"
        assert tap.snapshot()["cancelled_before_sound"] == 1
        assert tap.snapshot()["filler_sent"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_the_filler_is_stopped_by_the_first_word_of_the_reply() -> None:
    """A filler that outlives its wait plays under the reply. One `stop`."""
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": RUN_1})
        await asyncio.sleep(0.08)
        assert len(sink.sfx()) == 1

        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0, "text": "The"})
        frames = sink.sfx()
        assert len(frames) == 2
        assert frames[1]["bank"] == "ambient"
        assert frames[1]["stop"] is True
        validate(frames[1])

        # And not a second time on the next delta: the wait is over, not
        # repeatedly ending.
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 1, "text": " sill"})
        assert len(sink.sfx()) == 2
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_a_terminal_ends_the_wait_even_with_no_reply() -> None:
    """An aborted or errored run ends the filler exactly as a finished one.

    The run that produces no text at all is the one where a filler left
    running would play for ever.
    """
    for state in ("final", "aborted", "error"):
        sink = Sink()
        tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
        try:
            tap("reachy", {"type": "user_message_ack", "client_msg_id": "m", "run_id": RUN_1})
            await asyncio.sleep(0.08)
            assert len(sink.sfx()) == 1, state
            tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": state, "reason": ""})
            frames = sink.sfx()
            assert len(frames) == 2 and frames[1]["stop"] is True, state
        finally:
            tap.close()


@pytest.mark.asyncio
async def test_a_dropped_turn_stays_silent() -> None:
    """**`run_id: null` means the brain refused the turn. No sound.**

    `turn/engine.py:586` acks a gate-dropped turn with a null run. The old app
    returned early on exactly that -- "Stay silent (no chirp, no thinking
    loop)" (`audio_coordinator.py:1746-1752`) -- because an empty room or a
    resting name-gate is not something the person is waiting on. A robot that
    chirped at a turn it had decided to ignore would be announcing the refusal.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": None})
        await asyncio.sleep(0.08)
        assert sink.sfx() == []
        assert tap.snapshot()["armed"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_back_to_back_turns_do_not_stack_two_fillers() -> None:
    """Cancel-and-replace, as `_kick_thinking_delay` is.

    Two acks in a row must leave one wait, not two: the second turn supersedes
    the first, and a filler still playing for the superseded run is stopped on
    the way out rather than left to overlap the new one.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": RUN_1})
        await asyncio.sleep(0.08)
        assert len(sink.sfx()) == 1

        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m2", "run_id": RUN_2})
        frames = sink.sfx()
        assert frames[1]["stop"] is True, "r1's filler was left playing under r2"
        await asyncio.sleep(0.08)
        assert len(sink.sfx()) == 3
        assert sink.sfx()[2]["run_id"] == RUN_2
        assert sink.sfx()[2]["stop"] is False
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_the_tap_never_breaks_the_broadcast() -> None:
    """`look.py`'s rule, carried: a reply is never lost over a beep."""
    class Boom(Sink):
        def __call__(self, session_id: str, frame: dict) -> None:
            super().__call__(session_id, frame)
            if frame.get("type") == "sfx":
                raise RuntimeError("the socket went away")

    sink = Boom()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        # The raise happens inside `_observe`, which is inside the guard.
        tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "x", "args": "-"})
        assert sink.kinds() == ["tool_call", "sfx"]
    finally:
        tap.close()


def test_no_timer_means_silence_not_a_crash() -> None:
    """Armed with no running loop: the filler is skipped, nothing raises.

    The safe failure for a sound is silence. The tool chirp is unaffected,
    because it needs no timer.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.01)
    tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": RUN_1})
    assert sink.sfx() == []
    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "x", "args": "-"})
    assert len(sink.sfx()) == 1


# ==========================================================================
# 3. THE CONSOLE ACTION: the same token as every other robot action
# ==========================================================================


def _console(store: Store, hub: Hub, tmp_path, *, token: str | None = TOKEN) -> Any:
    """The REAL console API. Nothing about the route is retyped here."""
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app,
        store=store,
        hub=hub,
        bus=EventBus(),
        token=token,
        session_id="reachy",
        static_dir=static,
    )
    assert api is not None
    app.state.console = api
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_the_beep_action_requires_the_token(store: Store, tmp_path) -> None:
    """**The one the brief names.** No token, no beep.

    It is not a new auth path and this test is the proof that it did not invent
    one: `beep` is a member of `ROBOT_ACTIONS`, and the route calls
    `api.authorize(request)` before it looks at the action. The failure modes
    checked are the three a hand-rolled check would get wrong -- no header, the
    wrong token, and the `?token=` carrier the SSE stream needs.
    """
    client = _console(store, Hub(), tmp_path)

    assert client.post("/api/robot/beep", json={}).status_code == 401
    assert client.post(
        "/api/robot/beep", json={}, headers={"Authorization": "Bearer nope"}
    ).status_code == 401
    assert client.post("/api/robot/beep?token=nope", json={}).status_code == 401

    assert client.post("/api/robot/beep", json={}, headers=_auth()).status_code == 200
    assert client.post(f"/api/robot/beep?token={TOKEN}", json={}).status_code == 200


def test_the_beep_action_sends_the_frame(store: Store, tmp_path) -> None:
    """The route builds a real `sfx` frame and broadcasts it. No state.

    A beep is an event, not a setting: nothing is written to `state`, because a
    stored beep is a robot that chirps every time it reconnects (contract 2.1
    converges `state`, and `CONVERGE_ORDER` deliberately does not name `sfx`).
    """
    client = _console(store, Hub(), tmp_path)
    body = client.post("/api/robot/beep", json={}, headers=_auth()).json()

    assert body["action"] == "beep"
    assert body["bank"] == "ack"
    assert body["stop"] is False
    validate(body["frame"])
    assert body["frame"]["type"] == "sfx"
    assert body["frame"]["bank"] == "ack"

    assert "sfx" not in v2.CONVERGE_ORDER
    assert store.get("state", "sfx") is None, "a beep is not a setting"

    # A named bank goes through, and it is checked against the closed set.
    body = client.post(
        "/api/robot/beep", json={"bank": "tool"}, headers=_auth()
    ).json()
    assert body["frame"]["bank"] == "tool"


def test_the_beep_action_refuses_a_bank_the_body_does_not_have(
    store: Store, tmp_path
) -> None:
    """422 with the list, rather than a frame the robot silently drops."""
    client = _console(store, Hub(), tmp_path)
    reply = client.post("/api/robot/beep", json={"bank": "chirp"}, headers=_auth())
    assert reply.status_code == 422
    assert reply.json()["error"]["detail"]["banks"] == list(v2.SFX_BANKS)

    # And a `stop` for a bank that is not a loop: the body would pop a
    # `_sfx_stop` entry that was never there, which is a no-op that reads like
    # a working control.
    reply = client.post(
        "/api/robot/beep", json={"bank": "ack", "stop": True}, headers=_auth()
    )
    assert reply.status_code == 422
    assert reply.json()["error"]["detail"]["loop_banks"] == list(v2.SFX_LOOP_BANKS)

    reply = client.post(
        "/api/robot/beep", json={"bank": "ambient", "stop": True}, headers=_auth()
    )
    assert reply.status_code == 200
    assert reply.json()["frame"]["stop"] is True


def test_the_brain_does_not_gate_the_beep_on_beeps(store: Store, tmp_path) -> None:
    """**The gate is the BODY's, and the brain must not hold a second copy.**

    Checked against the contract rather than assumed: 4.7 says `beeps` is "the
    gate on `sfx`" and gives the reason for its side -- "putting the gate on
    the body rather than the brain means a body that reconnected to a brain
    that forgot still cannot make a noise it was told not to". So the route
    sends the frame with beeps off, and the body drops it and counts it.

    The two halves of that drop already have their tests and are not
    duplicated here: `tests/contract/test_body_protocol_v2.py:
    test_consumer_beeps_off_makes_the_next_sfx_a_no_op` for the state machine
    and `tests/body/test_shell_audio.py:
    test_sfx_is_gated_on_beeps_at_the_play_site` for the speaker. This test
    owns only the brain's half of the split: that it does not second-guess it.

    The failure it forbids is the quiet one. A brain-side copy of the predicate
    would disagree with the body the first time either drifted, and the console
    would then report a beep that nothing made -- with `sfx.dropped_beeps_off`
    on the body's status the only place the truth existed.
    """
    client = _console(store, Hub(), tmp_path)
    store.set("state", "beeps", {"json": False}, writer="test")

    reply = client.post("/api/robot/beep", json={}, headers=_auth())
    assert reply.status_code == 200, "the brain refused a beep the body owns"
    assert reply.json()["frame"]["type"] == "sfx"


def test_the_beep_reaches_a_connected_body(store: Store, tmp_path) -> None:
    """The count in the answer is the hub's, so "0 clients" is diagnosable.

    The route reports how many robot clients the frame went to. That number is
    the first half of the end-to-end read; `sfx.played` on the body's own
    status is the second, and only the body can supply it.
    """
    hub = Hub()
    client = _console(store, hub, tmp_path)

    body = client.post("/api/robot/beep", json={}, headers=_auth()).json()
    assert body["clients"] == 0, "no body is connected in this test"

    handle = hub.register("reachy", "robot")
    try:
        body = client.post("/api/robot/beep", json={}, headers=_auth()).json()
        assert body["clients"] == 1
        queued = [
            f for f in _drain(handle) if isinstance(f, dict) and f.get("type") == "sfx"
        ]
        assert len(queued) == 1
        validate(queued[0])
        assert queued[0]["bank"] == "ack"
    finally:
        hub.unregister(handle)


def _drain(handle: Any) -> list[Any]:
    """Whatever the hub has queued for this client, without blocking.

    `HubClient.queue` is a `deque` and not an `asyncio.Queue`, deliberately:
    the terminal-frame rule evicts from the LEFT of a full queue and
    `asyncio.Queue` does not offer that (`hub.py:69-72`).
    """
    queue = getattr(handle, "queue", None)
    if queue is None:  # pragma: no cover - the hub's shape changed
        raise AssertionError(f"no queue on {handle!r}")
    return list(queue)
