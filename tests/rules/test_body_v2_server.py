"""Task 38 Part B.1: `hello` on the converge push, and the two halves agreeing.

WHAT THE LIVE PROOF IS, AND WHY IT IS NOT IN THIS FILE. Results 37 C.7: the
shell on the robot logs, once per session,

    body.link: no hello within 5.0s: the brain is speaking v1 (contract 2.0;
    v2 is not wired into brain/body/server.py yet). Carrying on, identity
    unverified.

and reports `identity_verified: false`, `hello_seen: 0`, `hello_missing: 1`.
When Part B is published that line stops and `identity_verified` goes true.
That check needs the robot and a brain restart, so it is **not made here** and
is recorded as owed in the results.

WHAT *IS* MADE HERE, WHICH IS THE PART THAT WOULD OTHERWISE BE ASSUMED. The
two halves of this frame live in two packages that never import each other,
and `tests/body/test_shell_link.py` verifies the shell against a `hello`
**typed by hand in the test file** -- which is precisely the shape CLAUDE.md
warns about, a reader and a writer spelling one thing twice. So the tests
below take the bytes the brain's real `/robot` socket puts on the wire and
feed them to the real shell: `body.frames.apply`, and then the whole
`BrainLink` receive loop. Nothing in either direction is retyped.
"""

from __future__ import annotations

import json
import logging
import pathlib

import jsonschema
import pytest
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell.link import BrainLink
from brain.body import BrainIdentity, ConvergeState, Hub, build_app, v2
from brain.body.identity import BRAIN_ID_STATE_KEY, UNSTABLE_PREFIX
from brain.store import Store
from fastapi.testclient import TestClient

from body import frames as body_frames

REPO = pathlib.Path(__file__).resolve().parents[2]
V1_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v1.schema.json").read_text("utf-8")
)
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)


class _Engine:
    """`build_app` wants an engine; the converge push never touches it."""

    async def submit(self, turn):  # pragma: no cover - never reached here
        raise AssertionError("no turn is submitted in these tests")


def _app(store, *, identity=None, debug_frames=True, token=None):
    return build_app(
        engine=_Engine(),
        hub=Hub(),
        converge=ConvergeState(store, clock=lambda: 1_000.0),
        token=token,
        debug_frames=debug_frames,
        health=lambda: {"status": "ok"},
        identity=identity,
    )


def _push(store, identity, *, limit: int = 6) -> list[dict]:
    """Every frame the real socket queues at connect, in order."""
    with TestClient(_app(store, identity=identity)) as client:
        with client.websocket_connect("/robot") as ws:
            out = []
            for _ in range(limit):
                frame = ws.receive_json()
                out.append(frame)
                if frame["type"] == "beeps":
                    break
            return out


# =====================================================================
# 1. the frame, on the wire, from the real socket
# =====================================================================


def test_hello_is_the_first_frame_and_the_converge_push_follows(tmp_path):
    """Contract 2.0: "Before the converge push, before anything"."""
    store = Store.open(tmp_path / "hexapod.db")
    identity = BrainIdentity(store)
    push = _push(store, identity)
    assert [f["type"] for f in push] == ["hello", "mute", "beeps"]
    hello = push[0]
    assert hello["protocol"] == "body/2" == v2.PROTOCOL
    assert hello["brain_id"] == identity.brain_id
    assert hello["instance_id"] == identity.instance_id
    assert hello["session_id"] == "reachy"
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(hello)


def test_without_an_identity_the_push_is_v1s_exactly(tmp_path):
    """SEEN TO FAIL THE OTHER WAY, and it is the way back that depends on it.

    `tests/contract/test_body_protocol_v1.py` asserts the push is
    `["mute", "beeps"]` on an empty store. If `hello` were unconditional, that
    test -- the deployed app's contract -- would fail. The same two lines are
    asserted here so the reason the parameter is optional is written beside
    the parameter rather than only in another file.
    """
    store = Store.open(tmp_path / "hexapod.db")
    assert [f["type"] for f in _push(store, None)] == ["mute", "beeps"]


def test_a_hello_checked_against_the_v1_schema_is_seen_to_fail(tmp_path):
    """SEEN TO FAIL. The reason `_validate_out` picks a schema per frame.

    With `debug_frames=True` every outbound frame is validated inside
    `send_out`; the pump catches `Exception` and returns, so a `hello` put
    through the v1 validator would not raise anywhere visible -- it would
    leave a live socket that never sends another frame. This asserts the
    failure the routing avoids, and that the routed call does not raise.
    """
    from brain.body import frames as v1_frames

    hello = v2.build_hello("hexapod-x", "abcdef012345", "reachy")
    with pytest.raises(v1_frames.FrameSchemaError):
        v1_frames.validate_out(hello)
    v2.validate_out(hello)  # the same frame, against the document it was built to


def test_the_v2_only_list_is_exactly_what_the_two_documents_say():
    """The transcribed list, against the frozen schemas, in both directions.

    `v2.V2_ONLY_ROBOT_FRAMES` decides which validator a frame gets. A name
    missing from it is a frame checked against the wrong document; a name too
    many is a v1 frame that stops being checked against v1. Either would be
    silent, so it is derived here and compared, never assumed.
    """
    v2_only = {t for t in v2.ROBOT_FRAMES if t not in V1_SCHEMA["$defs"]}
    assert set(v2.V2_ONLY_ROBOT_FRAMES) == v2_only
    assert set(v2.V2_ONLY_ROBOT_FRAMES) <= set(V2_SCHEMA["$defs"])
    # and the complement really is in v1, which is what keeps them on v1's
    # validator
    assert {t for t in v2.ROBOT_FRAMES} - v2_only <= set(V1_SCHEMA["$defs"])


# =====================================================================
# 2. the two halves, against each other, with nothing retyped
# =====================================================================


def test_the_shell_accepts_the_brains_own_hello(tmp_path):
    """The brain's real wire bytes through the shell's real consumer."""
    store = Store.open(tmp_path / "hexapod.db")
    identity = BrainIdentity(store)
    hello = _push(store, identity)[0]

    state = body_frames.BodyState()
    state.expect(identity.brain_id)            # what REACHYD_BRAIN_ID pins
    assert body_frames.apply(state, hello) is True
    assert state.brain_id == identity.brain_id
    assert state.instance_id == identity.instance_id


def test_the_shell_refuses_a_different_brains_hello(tmp_path):
    """SEEN TO FAIL: the same consumer, one field changed, and it refuses.

    This is the 2026-09-06 incident in one assertion (results 09, finding
    15): the address changed, the credential did not have to, and for ~90 s
    the robot's body belonged to another brain on this LAN.
    """
    store = Store.open(tmp_path / "hexapod.db")
    identity = BrainIdentity(store)
    hello = _push(store, identity)[0]

    state = body_frames.BodyState()
    state.expect("hexapod-some-other-brain")
    with pytest.raises(body_frames.IdentityRefused):
        body_frames.apply(state, hello)


class _Socket:
    """A `wsclient.WebSocket` stand-in over a scripted list of raw frames.

    `probe` is called at the top of every `recv`, which is the only place the
    link's state can be read WHILE a session is live: `BrainLink._session`
    clears `_hello_ok` in its `finally`, before `on_disconnect`, so a
    snapshot taken after `run()` returns always reads false whatever happened.
    Asserting on that one would be a check that measures nothing.

    `on_drained` fires once, when the last real frame has been handed over and
    only the close is left. It is how the clock is pushed past the `hello`
    window at the one moment that is fair to both brains: after everything the
    brain was going to say has been said.
    """

    def __init__(self, script, probe=None, on_drained=None) -> None:
        self.script = list(script)
        self.sent: list[str] = []
        self.closed = False
        self._probe = probe
        self._on_drained = on_drained

    def recv(self) -> str:
        if self._on_drained is not None and not any(
            isinstance(x, str) for x in self.script
        ):
            self._on_drained()
            self._on_drained = None
        if self._probe is not None:
            self._probe()
        if not self.script:
            raise AssertionError("script exhausted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def send_text(self, text: str) -> None:
        self.sent.append(text)

    def close(self, code: int = 1000) -> None:
        self.closed = True


def _run_link(raw_frames, *, brain_id, caplog):
    """One whole session of the REAL shell link over the given raw frames.

    The clock is scripted, not real, and it moves exactly once: `mono` answers
    0.0 while the brain is talking and 100.0 -- well past `hello_timeout_s`
    -- once it has said everything it is going to say. So a brain that sent a
    `hello` is verified inside the window and a brain that did not is seen to
    lapse, **under the same clock**, which is what makes the pair of tests
    below a comparison and not two settings.
    """
    from body.shell import wsclient

    now = [0.0]
    clock = clockmod.Clock(mono=lambda: now[0], wall=lambda: 1_789_298_174.0)
    seen: list[dict] = []

    def connect(url, headers=None, timeout=None):
        return _Socket(
            [*raw_frames, wsclient.WebSocketClosed(1012, "bye")],
            probe=lambda: seen.append(link.snapshot()),
            on_drained=lambda: now.__setitem__(0, 100.0),
        )

    cfg = configmod.Config(
        brain_url="ws://127.0.0.1:1/robot", brain_id=brain_id,
        hello_timeout_s=5.0, tick_s=0.01,
    )
    holder: list[BrainLink] = []

    def sleep(_seconds):
        holder[0].stop()

    link = BrainLink(cfg, clock, connect=connect, sleep=sleep)
    holder.append(link)
    with caplog.at_level(logging.WARNING, logger="body.link"):
        link.run()
    assert seen, "the link never reached its receive loop"
    return link, seen[-1]


def test_identity_verified_goes_true_and_the_lapse_line_stops(tmp_path, caplog):
    """RESULTS 37 C.7's LINE, OFF -- as far as it can be shown off a robot.

    The shell's whole receive loop, driven by the frames the brain's real
    socket emitted, with `REACHYD_BRAIN_ID` pinned to the id the brain minted.
    `identity_verified` is what the shell's own `snapshot()` calls it and is
    what the robot's journal will report.
    """
    store = Store.open(tmp_path / "hexapod.db")
    identity = BrainIdentity(store)
    push = _push(store, identity)

    link, snap = _run_link([json.dumps(f) for f in push],
                           brain_id=identity.brain_id, caplog=caplog)
    assert snap["identity_verified"] is True
    assert snap["hello_seen"] == 1
    assert snap["hello_missing"] == 0
    assert snap["identity_refusals"] == 0
    assert snap["brain_identity"]["brain_id"] == identity.brain_id
    assert "no hello within" not in caplog.text


def test_the_lapse_line_is_seen_to_appear_when_the_brain_sends_no_hello(
    tmp_path, caplog
):
    """SEEN TO FAIL. The same harness against a v1 push, which is today.

    Without this the test above proves nothing: a `identity_verified` that
    were true whatever arrived would pass it. Here the brain is built with no
    identity -- the deployed brain, exactly -- and the shell produces results
    37 C.7's line and `hello_missing: 1`.
    """
    store = Store.open(tmp_path / "hexapod.db")
    push = _push(store, None)
    assert [f["type"] for f in push] == ["mute", "beeps"]

    link, snap = _run_link([json.dumps(f) for f in push],
                           brain_id="hexapod-gx10-1", caplog=caplog)
    assert snap["identity_verified"] is False
    assert snap["hello_seen"] == 0
    assert snap["hello_missing"] == 1
    assert "no hello within" in caplog.text


# =====================================================================
# 3. `brain_id`: stable across restarts, and independent of any address
# =====================================================================


def test_the_id_is_minted_once_and_read_back_on_every_later_start(tmp_path):
    """Contract 2.0: "Survives restarts, reinstalls and a change of IP"."""
    store = Store.open(tmp_path / "hexapod.db")
    first = BrainIdentity(store)
    minted = first.brain_id
    assert first.source == "minted"
    assert store.get("state", BRAIN_ID_STATE_KEY)["json"]["brain_id"] == minted

    # a second process against the same store: same brain, new instance
    second = BrainIdentity(store)
    assert second.brain_id == minted
    assert second.source == "store"
    assert second.instance_id != first.instance_id


def test_a_different_store_is_a_different_brain(tmp_path):
    """gx10-2 gets its own id without anyone choosing one, which is the
    property the 2026-09-06 incident needed."""
    a = BrainIdentity(Store.open(tmp_path / "a.db"))
    b = BrainIdentity(Store.open(tmp_path / "b.db"))
    assert a.brain_id != b.brain_id


def test_the_id_names_no_host_and_no_address(tmp_path):
    """Contract 2.0, the whole point of the field.

    Asserted against this box's actual hostname and addresses, because "not a
    hostname" is only a claim until something checks it against the names
    this machine really answers to.
    """
    import socket

    identity = BrainIdentity(Store.open(tmp_path / "hexapod.db"))
    value = identity.brain_id
    host = socket.gethostname()
    assert host not in value
    assert host.split(".")[0] not in value
    for addr in socket.gethostbyname_ex(host)[2] + ["127.0.0.1", "10.0.0.6"]:
        assert addr not in value
    assert value.startswith("hexapod-")


def test_the_env_pins_it_and_wins_over_the_store(tmp_path):
    store = Store.open(tmp_path / "hexapod.db")
    assert BrainIdentity(store).brain_id                # mints one
    pinned = BrainIdentity(store, configured="hexapod-gx10-1")
    assert pinned.brain_id == "hexapod-gx10-1"
    assert pinned.source == "config"


class _BrokenStore:
    def get(self, *a, **k):
        raise RuntimeError("the store is not readable")

    def set(self, *a, **k):  # pragma: no cover - never reached
        raise RuntimeError("the store is not writable")


def test_a_brain_that_cannot_reach_its_store_says_so_on_the_wire():
    """SEEN TO FAIL, in the direction that matters: the value ADMITS it.

    A brain that cannot prove who it is must not answer with a plausible
    name. `unstable-` is refused by any body that has pinned an id -- which
    is contract 2.0's "it does not degrade and it does not carry on" applied
    to the one case where the brain genuinely does not know.
    """
    identity = BrainIdentity(_BrokenStore())
    assert identity.brain_id.startswith(UNSTABLE_PREFIX)
    assert identity.source == "unstable"

    state = body_frames.BodyState()
    state.expect("hexapod-gx10-1")
    hello = v2.build_hello(identity.brain_id, identity.instance_id, "reachy")
    with pytest.raises(body_frames.IdentityRefused):
        body_frames.apply(state, hello)


def test_the_instance_id_changes_per_process_and_drops_per_run_state(tmp_path):
    """Contract 2.0's second field, through the shell's own consumer."""
    store = Store.open(tmp_path / "hexapod.db")
    first, second = BrainIdentity(store), BrainIdentity(store)
    assert first.instance_id != second.instance_id

    state = body_frames.BodyState()
    body_frames.apply(state, v2.build_hello(first.brain_id, first.instance_id, "reachy"))
    state.run_text["r1"] = "half a reply"
    state.pending["c1"] = None
    body_frames.apply(state, v2.build_hello(second.brain_id, second.instance_id, "reachy"))
    assert state.run_text == {}
    assert state.pending == {}
