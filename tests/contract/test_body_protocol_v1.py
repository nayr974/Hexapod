"""Body protocol v1, against its own schema, over a real WebSocket.

Task 08 Part C: "`tests/contract/test_body_protocol_v1.py` validates every
emitted frame against `body-protocol-v1.schema.json` and exercises each frame
type both directions with the gateway stubbed."

The app under test is the real one -- `brain.body.build_app` with a real
`Hub`, a real `RunEngine` and a real store on disk -- driven through
Starlette's `TestClient`, which speaks the socket. Only the model gateway is
a script. Every frame the brain sends is validated twice: once inside the
server, because the app is built with `debug_frames=True`, and once here, so
a frame that never reaches the socket is checked too.

`jsonschema` is the validator (a dev dependency; the brain does not import it
at runtime). The checks it makes are the ones the schema's own description
sets out: the root `oneOf` picks the direction, the per-type `$defs` entry
pins the shape, and `x-emitter-required` is "the fields the brain always
sets" -- the strong statement for a brain reimplementation.
"""

from __future__ import annotations

import asyncio
import json
import pathlib

import jsonschema
import pytest
from brain.body import Hub, build_app, frames
from brain.body.server import ConvergeState
from brain.context import SYSTEM_CONTEXT_DELIM, ContextAssembler
from brain.gateway import TextDelta, UsageDelta
from brain.store import Store
from brain.turn import DropEveryTurn, ManualClock, RunEngine
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA_PATH = (
    REPO
    / "docs"
    / "contracts"
    / "body-protocol-v1.schema.json"
)
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
ROOT = jsonschema.Draft202012Validator(SCHEMA)
DEFS = SCHEMA["$defs"]

#: Contract 2.1 step 3, asserted at `tests/golden/test_ws.py:51-55`.
CONVERGE_ORDER = ("mood", "mute", "beeps", "rest")


def check(frame: dict, *, direction: str = "out") -> dict:
    """Root schema, per-type schema, and (outbound) the emitter-required list."""
    ROOT.validate(frame)
    # `$defs` is carried into the per-type document so its own `$ref`s
    # (`#/$defs/run_id`, `#/$defs/mood_tag`, ...) still resolve.
    jsonschema.Draft202012Validator({**DEFS[frame["type"]], "$defs": DEFS}).validate(frame)
    per_type = DEFS[frame["type"]]
    if direction == "out":
        missing = [f for f in per_type.get("x-emitter-required", ()) if f not in frame]
        assert not missing, f"{frame['type']} is missing {missing}"
    return frame


# --------------------------------------------------------------------------
# the harness
# --------------------------------------------------------------------------


class ScriptedGateway:
    """The gateway stub: one reply, streamed, with a usage block last."""

    def __init__(self, parts=("Hello ", "there."), hang: bool = False) -> None:
        self.parts = list(parts)
        self.hang = hang
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        for part in self.parts:
            yield TextDelta(text=part)
        if self.hang:
            await asyncio.Event().wait()
        yield UsageDelta(prompt_tokens=14_400, cached_tokens=12_800, completion_tokens=4)

    async def aclose(self) -> None:
        pass


class Harness:
    def __init__(self, store, engine, hub, app, gateway) -> None:
        self.store = store
        self.engine = engine
        self.hub = hub
        self.app = app
        self.gateway = gateway

    def client(self) -> TestClient:
        return TestClient(self.app)


def build(tmp_path, *, parts=("Hello ", "there."), hang=False, gate=None, token=None,
          state=None, assembler=None) -> Harness:
    store = Store.open(tmp_path / "hexapod.db")
    for key, value in (state or {}).items():
        store.set("state", key, {"json": value}, writer="test")
    gateway = ScriptedGateway(parts, hang=hang)
    hub = Hub()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        assembler=assembler,
        broadcast=hub.broadcast,
        gate=gate,
        clock=ManualClock(1_000.0),
    )
    hub.on_robot_overflow = engine.on_robot_overflow
    app = build_app(
        engine=engine,
        hub=hub,
        converge=ConvergeState(store, clock=lambda: 1_000.0),
        token=token,
        debug_frames=True,
        health=lambda: {"status": "ok", "session_id": "reachy"},
    )
    return Harness(store, engine, hub, app, gateway)


def drain_converge(ws) -> list[dict]:
    """Read the connect-time push: everything up to and including `beeps`.

    `mute` and `beeps` are always sent (contract 2.1), and `rest` only when a
    rest tracker exists, so `beeps` is the frame that always ends the
    always-present part of the push.
    """
    out: list[dict] = []
    while True:
        frame = check(ws.receive_json())
        out.append(frame)
        if frame["type"] == "beeps":
            return out


def read_until_terminal(ws, limit: int = 50) -> list[dict]:
    out: list[dict] = []
    for _ in range(limit):
        frame = check(ws.receive_json())
        out.append(frame)
        if frame["type"] == "run_state":
            return out
    raise AssertionError("no terminal run_state arrived")


# --------------------------------------------------------------------------
# 1. connection lifecycle and the converge push
# --------------------------------------------------------------------------


def test_converge_push_is_mute_and_beeps_on_an_empty_store(tmp_path):
    """Contract 2.1: `mute` and `beeps` always; `mood` and `rest` are gated."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        push = drain_converge(ws)
    assert [f["type"] for f in push] == ["mute", "beeps"]
    assert push[0] == {"type": "mute", "muted": False}
    assert push[1] == {"type": "beeps", "enabled": True}


def test_converge_push_order_is_mood_mute_beeps_rest(tmp_path):
    """`app.py:349-373`, asserted at `tests/golden/test_ws.py:51-55`."""
    # TASK 43 PART B.4: the row is `state.mind.mood` in the shape the mind's
    # mood tick writes (`mind/src/mind/mood.py`), not the `state.mood` in the
    # old app's `mood.json` shape this fixture used to invent. The reader had
    # been reading that invented row all along, which is why this test passed
    # over a converge push the live brain has never sent.
    harness = build(
        tmp_path,
        state={
            "mind.mood": {
                "updated_at": 1_000.0 - 60,
                "suggested_emotion": "curious",
                "episodes": {"curious": {"intensity": 0.62}},
                "valence": 0.31,
                "arousal": 0.44,
            },
            "mute": True,
            "beeps": False,
            "rest": {"depth": 0.35, "resting": False},
        },
    )
    with harness.client() as client, client.websocket_connect("/robot?session=reachy") as ws:
        push = [check(ws.receive_json()) for _ in range(4)]
    assert [f["type"] for f in push] == list(CONVERGE_ORDER)
    # `ts` is contract v2 section 5, which a v1 body ignores (invariant 12;
    # the v1 schema's `mood` is `additionalProperties: true`, and `check`
    # above has just validated this frame against it). The v1 fields are
    # asserted whole.
    assert {k: v for k, v in push[0].items() if k != "ts"} == {
        "type": "mood",
        "dominant": "curious",
        "intensity": 0.62,
        "valence": 0.31,
        "arousal": 0.44,
    }
    assert push[1]["muted"] is True
    assert push[2]["enabled"] is False
    # `rest.py:226-233`: the connect push carries event null and reason "".
    assert push[3] == {"type": "rest", "depth": 0.35, "resting": False, "event": None, "reason": ""}


def test_a_stale_mood_file_is_not_pushed(tmp_path):
    """`prosody.py:29`: older than 35 minutes is not sent."""
    harness = build(
        tmp_path,
        state={"mind.mood": {"updated_at": 1_000.0 - (36 * 60),
                             "suggested_emotion": "happy",
                             "episodes": {"happy": {"intensity": 1.0}}}},
    )
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        push = drain_converge(ws)
    assert [f["type"] for f in push] == ["mute", "beeps"]


def test_mood_push_can_be_disabled(tmp_path):
    """`prosody.py:51-55`: `REACHYD_MOODPUSH=0|false|off` suppresses it."""
    store = Store.open(tmp_path / "hexapod.db")
    store.set("state", "mind.mood",
              {"json": {"suggested_emotion": "happy",
                        "episodes": {"happy": {"intensity": 0.5}}}}, writer="t")
    converge = ConvergeState(store, mood_push_enabled=False)
    assert [f["type"] for f in converge.frames()] == ["mute", "beeps"]


def test_the_session_default_is_reachy(tmp_path):
    """Contract 1: query `?session=<id>`, default `"reachy"` (`app.py:33,346`).

    The Pi never sets `?session=` (`brain_bridge.py:62-66`), so the default is
    the only session it ever uses.
    """
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        assert [c.session_id for c in harness.hub.clients("reachy")] == ["reachy"]
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"


def test_a_named_session_is_honoured(tmp_path):
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot?session=lab") as ws:
        drain_converge(ws)
        assert harness.hub.clients("lab")
        assert harness.hub.clients("reachy") == ()
        harness.hub.broadcast("reachy", frames.session_reset())
        harness.hub.broadcast("lab", frames.wake("proactive", "test"))
        assert check(ws.receive_json()) == {
            "type": "wake",
            "kind": "proactive",
            "source": "test",
        }


def refused_close_code(client, url: str, headers: dict | None = None) -> int:
    """Connect, expect the contract's refusal, and return the close code.

    Contract 1 refuses **after** the accept: the handshake succeeds and the
    socket is then closed with 4401, no frame sent. So the failure lands on the
    first receive, not on the `with` line -- which is exactly what distinguishes
    it from the voice socket's pre-accept refusal, delivered as an HTTP 403 that
    would raise while connecting (`bench/10/partB/00-token-carriers.md` 3, 6a).
    """
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(url, headers=headers or {}) as ws:
            ws.receive_json()
    return excinfo.value.code


def test_an_unauthorized_socket_is_closed_with_4401_and_no_frame(tmp_path):
    """Contract 1: accept, close 4401, send nothing (`app.py:342-345`)."""
    harness = build(tmp_path, token="s3cret")
    with harness.client() as client:
        assert refused_close_code(client, "/robot") == 4401
        with client.websocket_connect("/robot?token=s3cret") as ws:
            assert drain_converge(ws)


def test_the_pi_may_authorize_with_a_bearer_header(tmp_path):
    """`brain_bridge.py:108-114`: the Pi uses the header, never the query."""
    harness = build(tmp_path, token="s3cret")
    with harness.client() as client:
        with client.websocket_connect(
            "/robot", headers={"Authorization": "Bearer s3cret"}
        ) as ws:
            assert drain_converge(ws)


def test_the_header_carrier_is_case_insensitive(tmp_path):
    """The Pi sends `Authorization`; HTTP header names are not case-sensitive."""
    harness = build(tmp_path, token="s3cret")
    with harness.client() as client:
        with client.websocket_connect(
            "/robot", headers={"authorization": "Bearer s3cret"}
        ) as ws:
            assert drain_converge(ws)


@pytest.mark.parametrize("url,headers", [
    ("/robot", {"Authorization": "Bearer wrong"}),
    ("/robot?token=wrong", None),
    ("/robot?token=wrong", {"Authorization": "Bearer wrong"}),
    ("/robot?token=s3cretx", None),          # a prefix-plus is not the token
    ("/robot?token=s3cre", None),            # nor is a prefix
])
def test_a_wrong_credential_is_refused_on_either_carrier(tmp_path, url, headers):
    harness = build(tmp_path, token="s3cret")
    with harness.client() as client:
        assert refused_close_code(client, url, headers) == 4401


def test_an_authorization_header_without_the_bearer_scheme_is_refused(tmp_path):
    """Task 10 Part B.3.

    Before this task `_authorized` stripped the scheme with
    `removeprefix("Bearer ")`, which is a no-op on a header that has none -- so
    a bare `Authorization: s3cret` was accepted. The contract names one shape,
    `Authorization: Bearer <t>` (section 1), and that is now the only header
    shape that authorises. The Pi is unaffected: it always writes the scheme
    (`brain_bridge.py:107-114`).
    """
    harness = build(tmp_path, token="s3cret")
    with harness.client() as client:
        assert refused_close_code(
            client, "/robot", {"Authorization": "s3cret"}) == 4401
        assert refused_close_code(
            client, "/robot", {"Authorization": "Basic s3cret"}) == 4401
        assert refused_close_code(
            client, "/robot", {"Authorization": "bearer s3cret"}) == 4401


@pytest.mark.parametrize("token", [None, ""])
def test_no_token_configured_accepts_every_connection(tmp_path, token):
    """Contract 1: "with no token configured every connection is accepted".

    Recorded here as a semantic, not just as the default: `app.py:137` reads
    `BRAIN_TOKEN` as `get("BRAIN_TOKEN") or None`, so an unset key and an empty
    one are the same open state. Task 10 Part B changes which value is
    deployed, and deliberately leaves this behaviour alone.
    """
    harness = build(tmp_path, token=token)
    with harness.client() as client:
        with client.websocket_connect("/robot") as ws:
            assert drain_converge(ws)
        with client.websocket_connect("/robot?token=anything") as ws:
            assert drain_converge(ws)


def test_disconnect_unregisters_the_client(tmp_path):
    """Contract 2.3: the handler unregisters and the pump is cancelled."""
    harness = build(tmp_path)
    with harness.client() as client:
        with client.websocket_connect("/robot") as ws:
            drain_converge(ws)
            assert len(harness.hub.clients("reachy")) == 1
        assert harness.hub.clients("reachy") == ()


def test_health_is_served_beside_the_socket(tmp_path):
    harness = build(tmp_path)
    with harness.client() as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# --------------------------------------------------------------------------
# 2. chat.send: the whole reply sequence
# --------------------------------------------------------------------------


def test_chat_send_produces_ack_message_deltas_and_one_terminal(tmp_path):
    """Contract 3.1's reply list and invariants 1, 3 and 6."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json(
            {
                "type": "chat.send",
                "text": "hello there reachy",
                "speaker": "speaker_0",
                "speaker_epoch": "aosc-7f3a",
                "client_msg_id": "9b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e",
            }
        )
        got = read_until_terminal(ws)

    assert [f["type"] for f in got] == [
        "user_message_ack",
        "user_message",
        "assistant_delta",
        "assistant_delta",
        "run_state",
    ]
    ack, message, first, second, terminal = got
    run_id = ack["run_id"]
    assert ack["client_msg_id"] == "9b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e"
    assert message["text"] == "hello there reachy"
    assert message["speaker"] == "speaker_0"
    assert message["label"] == "speaker_0"  # unbound: the tag stands in
    assert message["via"] == "voice" and message["trigger"] == "voice"
    assert (first["seq"], second["seq"]) == (0, 1)
    assert first["text"] + second["text"] == "Hello there."
    assert terminal == {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}
    assert all(f.get("run_id", run_id) == run_id for f in got)


def test_system_context_rides_the_leading_system_message(tmp_path):
    """Contract 3.1 plus task 10 Part A.1: the field is carried on the wire,
    and the brain merges it into the *first* system message as a delimited
    final section. Never a second `system` turn -- Qwen3's template answers
    HTTP 400 "System message must be at the beginning", which killed two live
    turns in task 09 Part D.5. The frames the Pi sees are unchanged and the
    directive is still never persisted."""
    directive = (
        "[The user spoke again while you were replying, so your reply was cut off. "
        "They heard only: \u00abTesting one.\u00bb \u2014 the rest was not heard.]"
    )
    asm = ContextAssembler(REPO / "prompts")
    harness = build(tmp_path, assembler=asm)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json(
            {
                "type": "chat.send",
                "text": "sorry, what did you say about the light",
                "client_msg_id": "c0ffee",
                "system_context": directive,
            }
        )
        got = read_until_terminal(ws)

    assert [f["type"] for f in got] == [
        "user_message_ack", "user_message", "assistant_delta", "assistant_delta", "run_state",
    ]
    assert got[-1]["state"] == "final"

    messages = harness.gateway.requests[0].messages
    roles = [m["role"] for m in messages]
    assert roles == ["system", "user"], "exactly one system message, and it is first"
    system, user = messages
    assert system["content"].endswith(SYSTEM_CONTEXT_DELIM + directive)
    assert system["content"].startswith(asm.prefix), "the cached prefix is untouched"
    assert directive not in user["content"]
    assert user["content"].endswith("sorry, what did you say about the light")

    # "never persisted" (contract 3.1): not in the turn row, not in the reply.
    assert all(directive not in (row["text"] or "") for row in harness.store.query("turns"))


def test_a_silent_run_emits_no_deltas(tmp_path):
    """Invariant 4 (`tests/golden/test_ws.py:63-75`)."""
    harness = build(tmp_path, parts=())
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.send", "text": "say nothing", "client_msg_id": "m1"})
        got = read_until_terminal(ws)
    assert [f["type"] for f in got] == ["user_message_ack", "user_message", "run_state"]
    assert got[-1]["state"] == "silent"


def test_a_gate_dropped_send_gets_a_null_run_ack_and_nothing_else(tmp_path):
    """Contract 3.1, 4.1 and invariant 1 (`tests/golden/test_ws.py:78-97`)."""
    harness = build(tmp_path, gate=DropEveryTurn())
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.send", "text": "hello", "client_msg_id": "m1"})
        ack = check(ws.receive_json())
        assert ack == {"type": "user_message_ack", "client_msg_id": "m1", "run_id": None}
        # Nothing follows. Prove it with a frame we push ourselves: if a
        # terminal were coming it would be queued before this one.
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"


def test_an_empty_send_is_DROPPED_with_a_null_run_ack_and_nothing_else(tmp_path):
    """Contract 3.1 and 4.1, AMENDED 2026-09-26 (results 111 next-slice 26).

    An empty `text` is now the FOURTH reason for the null-run ack, beside the
    three gates (voice-presence, rest name-gate, floor). This test used to be
    `test_an_empty_send_still_acks_but_sends_no_user_message` and asserted
    `["user_message_ack", "run_state"]` -- the ADMITTED sequence -- because an
    empty send bought a run: the engine's idle branch never asked
    `route_final` and `_start_run` has no opinion about text. Point 6's rule
    ("must not create or extend a turn") was enforced only where a run was
    already in flight.

    The frames are now identical to a gate drop's, which is why this reads like
    the test above it, and the Pi needs no edit: v1 already documents a null
    `run_id` as "dropped, no reply coming", on which it returns to idle without
    sounds.
    """
    harness = build(tmp_path, parts=())
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.send"})
        ack = check(ws.receive_json())
        assert ack == {
            "type": "user_message_ack", "client_msg_id": None, "run_id": None,
        }
        # Nothing follows -- NOT a `read_until_terminal`, which is what hung for
        # twenty minutes when the drop first landed against the old assertion.
        # Proven with a frame we push ourselves: a terminal would be queued
        # ahead of it.
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"


# --------------------------------------------------------------------------
# 3. chat.abort, chat.overheard, chat.bind
# --------------------------------------------------------------------------


def test_chat_abort_ends_the_run_with_one_terminal(tmp_path):
    """Contract 3.2: the only reply is that run's terminal `run_state`."""
    harness = build(tmp_path, parts=("half ",), hang=True)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.send", "text": "hello", "client_msg_id": "m1"})
        ack = check(ws.receive_json())
        check(ws.receive_json())  # user_message
        delta = check(ws.receive_json())
        ws.send_json(
            {"type": "chat.abort", "run_id": ack["run_id"], "reason": "superseded-merge"}
        )
        terminal = check(ws.receive_json())

    assert delta["run_id"] == ack["run_id"]
    assert terminal == {
        "type": "run_state",
        "run_id": ack["run_id"],
        "state": "aborted",
        "reason": "superseded-merge",
    }


def test_chat_abort_without_a_run_id_takes_the_active_run(tmp_path):
    """`app.py:420`, `app.py:1607-1609`: the default is the active run."""
    harness = build(tmp_path, parts=("half ",), hang=True)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.send", "text": "hello"})
        ack = check(ws.receive_json())
        check(ws.receive_json())
        check(ws.receive_json())
        ws.send_json({"type": "chat.abort"})
        terminal = check(ws.receive_json())
    assert terminal["run_id"] == ack["run_id"]
    assert terminal["state"] == "aborted"
    assert terminal["reason"] == "user"  # `app.py:425`, the default


def test_chat_overheard_is_stored_and_answers_nothing(tmp_path):
    """Contract 3.3: no run, no ack, no reply frame."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json(
            {
                "type": "chat.overheard",
                "text": "did you feed the cat",
                "speaker": "speaker_1",
                "speaker_epoch": "aosc-7f3a",
            }
        )
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"
    rows = harness.store.query("turns")
    assert len(rows) == 1 and rows[0]["source"] == "overheard"
    assert harness.store.query("runs") == []


def test_chat_bind_persists_and_answers_speaker_relabel(tmp_path):
    """Contract 3.4 and 4.10 (`engine.py:1534-1558`).

    **TASK 34 PART C/C.2 CHANGED THE KEY AND NOT THE WIRE.** The row is keyed
    `<speaker_epoch>:<turn_seq>:<speaker_N>`, because the diarizer's id cannot
    be relied on across an utterance boundary. The FRAME still carries the bare
    tag -- contract 4.10 calls it "the raw tag that was bound" -- so the Pi's
    parser sees exactly what it always saw. `speaker_epoch` is a new OPTIONAL
    field on `chat.bind` (`additionalProperties` is true on that frame, so it
    is an addition and not a break) and the deployed Pi does not send it.

    **A vote is about an utterance, so there has to be one.** The frame carries
    no turn and never will; `bind_speaker` takes it from the newest turn of
    this session carrying this tag on this epoch -- the one the person just
    spoke -- and that turn is seeded here.
    """
    harness = build(tmp_path)
    harness.store.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 1, "role": "user", "text": "hello",
         "speaker": "speaker_0", "speaker_epoch": "f3484d44", "source": "voice"},
        writer="test",
    )
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json(
            {"type": "chat.bind", "speaker": "speaker_0", "label": "ryan",
             "confidence": 0.9, "speaker_epoch": "f3484d44"}
        )
        relabel = check(ws.receive_json())
    assert relabel == {
        "type": "speaker_relabel",
        "speaker": "speaker_0",
        "label": "ryan",
        "seq_floor": 1,
    }
    assert (harness.store.get("speaker_bindings",
                              "f3484d44:1:speaker_0")["confidence"] == 0.9)
    assert harness.store.get("speaker_bindings", "speaker_0") is None, (
        "nothing writes the bare tag any more: a row keyed on it names the "
        "wrong person within thirty minutes")
    assert harness.store.get("speaker_bindings", "f3484d44:speaker_0") is None, (
        "and nothing writes the pair either: without the turn it is a standing "
        "map the next lone speaker on this socket inherits")


def test_chat_bind_with_no_epoch_anywhere_writes_nothing(tmp_path):
    """Task 34 Part C/C.2, fail-closed. The Pi's own vote has no epoch field.

    `chat.bind` from the deployed Pi carries `speaker`, `label` and
    `confidence` and nothing else, so `bind_speaker` resolves the epoch **and
    the turn** from the newest turn of this session carrying that tag. With no
    such turn there is no key, and a binding that cannot be keyed correctly is
    not written: writing `speaker_0` would be a row that relabels whoever
    speaks first on the next socket.
    """
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.bind", "speaker": "speaker_0", "label": "ryan"})
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset", (
            "no speaker_relabel was broadcast")
    assert harness.store.query("speaker_bindings") == []


def test_chat_bind_with_an_empty_field_is_ignored(tmp_path):
    """`app.py:412-413`: both must be non-empty or the frame does nothing."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.bind", "speaker": "", "label": "ryan"})
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"
    assert harness.store.query("speaker_bindings") == []


def test_chat_bind_coerces_an_unparseable_confidence_to_one(tmp_path):
    """`app.py:414-417`."""
    harness = build(tmp_path)
    harness.store.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 1, "role": "user", "text": "hello",
         "speaker": "s0", "speaker_epoch": "f3484d44", "source": "voice"},
        writer="test",
    )
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.bind", "speaker": "s0", "label": "ryan",
                      "confidence": "x", "speaker_epoch": "f3484d44"})
        check(ws.receive_json())
    assert harness.store.get("speaker_bindings", "f3484d44:1:s0")["confidence"] == 1.0


def test_an_unknown_inbound_type_is_ignored(tmp_path):
    """Invariant 12: no `else` in the dispatcher; no effect and no reply."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.telepathy", "text": "hello"})
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"
    assert harness.store.query("turns") == []


def test_unknown_fields_on_a_known_frame_are_ignored(tmp_path):
    """Invariant 12, the other half: every field is read with `.get`."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        ws.send_json({"type": "chat.send", "text": "hi", "moon_phase": "waxing"})
        got = read_until_terminal(ws)
    assert got[-1]["state"] == "final"


# --------------------------------------------------------------------------
# 4. the frames that have no inbound trigger, and the web-only pair
# --------------------------------------------------------------------------


def test_every_builder_emits_a_schema_valid_frame(tmp_path):
    """Contract section 4: all twelve outbound frames, built and checked."""
    built = [
        frames.user_message_ack("m1", "r3f9a1c2d4e5b"),
        frames.user_message_ack(None, None),
        frames.user_message(
            run_id="r3f9a1c2d4e5b",
            text="hello there reachy",
            speaker="speaker_0",
            label="ryan",
            seq=41,
            via="voice",
            trigger="voice",
            client_msg_id="m1",
        ),
        frames.assistant_delta("r3f9a1c2d4e5b", 0, "[EMOTION:happy] Hi "),
        frames.tool_call("r3f9a1c2d4e5b", "camera_look", 'direction="left"'),
        frames.run_state("r3f9a1c2d4e5b", "final", ""),
        frames.run_state("r3f9a1c2d4e5b", "aborted", "superseded-merge"),
        frames.mood("curious", 0.62, 0.31, 0.44),
        frames.mood(None, 0.0, 0.0, 0.0),
        frames.mute(False),
        frames.beeps(True),
        frames.rest(0.35, False, "stir", "overheard"),
        frames.rest(0.0, False, None, ""),
        frames.speaker_relabel("speaker_0", "ryan", 37),
        frames.session_reset(),
        frames.wake("proactive", "proactive_cadence"),
    ]
    for frame in built:
        check(frame)
    assert {f["type"] for f in built} >= {
        "user_message_ack",
        "user_message",
        "assistant_delta",
        "tool_call",
        "run_state",
        "mood",
        "mute",
        "beeps",
        "rest",
        "speaker_relabel",
        "session_reset",
        "wake",
    }


def test_the_module_builds_no_web_only_frame(tmp_path):
    """Contract 4.13: `inner_voice` and `iv_proposal` have no builder here."""
    assert not hasattr(frames, "inner_voice")
    assert not hasattr(frames, "iv_proposal")
    # And the schema agrees they are not outbound on /robot.
    outbound = SCHEMA["$defs"]["outbound"]["properties"]["type"]["enum"]
    assert "inner_voice" not in outbound and "iv_proposal" not in outbound


def test_a_web_only_frame_never_reaches_the_robot_socket(tmp_path):
    """`hub.py:85-96`: `broadcast_web` skips every non-web client."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        harness.hub.broadcast_web(
            "reachy", {"type": "inner_voice", "run_id": "r3f9a1c2d4e5b", "text": "private"}
        )
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"


def test_the_schema_rejects_a_malformed_frame(tmp_path):
    """The validator is doing work: two frames the brain must never send."""
    with pytest.raises(jsonschema.ValidationError):
        ROOT.validate({"type": "run_state", "run_id": "nope", "state": "final", "reason": ""})
    with pytest.raises(jsonschema.ValidationError):
        # `pending` and `streaming` are engine-internal (invariant 2).
        ROOT.validate(
            {"type": "run_state", "run_id": "r3f9a1c2d4e5b", "state": "pending", "reason": ""}
        )
    with pytest.raises(frames.FrameSchemaError):
        frames.validate_out({"type": "run_state", "run_id": "r3f9a1c2d4e5b", "state": "final"})


# --------------------------------------------------------------------------
# 5. the overflow rule (contract 2.6, invariant 9)
# --------------------------------------------------------------------------


def test_overflow_drops_the_frame_aborts_the_run_and_latches_once():
    """`hub.py:20,114-134`, `engine.py:1385-1389`."""
    calls: list[tuple[str, str | None]] = []
    hub = Hub(on_robot_overflow=lambda s, r: calls.append((s, r)), robot_queue_max=4)
    client = hub.register("reachy", "robot")
    hub.reset_overflow("reachy", "r3f9a1c2d4e5b")

    for i in range(4):
        hub.broadcast("reachy", frames.assistant_delta("r3f9a1c2d4e5b", i, f"{i} "))
    assert len(client.queue) == 4
    for i in range(4, 8):
        hub.broadcast("reachy", frames.assistant_delta("r3f9a1c2d4e5b", i, f"{i} "))

    assert calls == [("reachy", "r3f9a1c2d4e5b")], "the latch fires once per run"
    assert client.dropped == 4


def test_a_terminal_frame_evicts_older_frames_and_always_lands():
    """H4: "a terminal `run_state` frame is delivery-guaranteed to the robot"."""
    hub = Hub(robot_queue_max=3)
    client = hub.register("reachy", "robot")
    for i in range(3):
        hub.broadcast("reachy", frames.assistant_delta("r3f9a1c2d4e5b", i, f"{i} "))
    hub.broadcast("reachy", frames.run_state("r3f9a1c2d4e5b", "final", ""))

    queued = list(client.queue)
    assert len(queued) == 3
    assert queued[-1]["type"] == "run_state"
    assert queued[0]["seq"] == 1, "the oldest frame was evicted, not the terminal"


def test_the_latch_resets_at_the_start_of_each_run():
    """H5: "overflow fires exactly once PER RUN, not once per connection"."""
    calls: list[tuple[str, str | None]] = []
    hub = Hub(on_robot_overflow=lambda s, r: calls.append((s, r)), robot_queue_max=1)
    hub.register("reachy", "robot")
    # An ack with a run id is what starts a run on the wire, and it is what
    # resets the latch (`engine.py:809`).
    hub.broadcast("reachy", frames.user_message_ack("m1", "r000000000001"))
    for _ in range(3):
        hub.broadcast("reachy", frames.assistant_delta("r000000000001", 0, "x"))
    hub.broadcast("reachy", frames.user_message_ack("m2", "r000000000002"))
    for _ in range(3):
        hub.broadcast("reachy", frames.assistant_delta("r000000000002", 0, "x"))

    assert calls == [("reachy", "r000000000001"), ("reachy", "r000000000002")]


def test_a_web_client_overflow_is_drop_and_count_only():
    """`hub.py:21,119`: web overflow never aborts a run."""
    calls: list[object] = []
    hub = Hub(on_robot_overflow=lambda s, r: calls.append((s, r)), web_queue_max=2)
    web = hub.register("reachy", "web")
    for i in range(5):
        hub.broadcast("reachy", frames.assistant_delta("r000000000001", i, "x"))
    assert calls == []
    assert web.dropped == 3


def test_broadcast_reaches_every_client_of_the_session(tmp_path):
    """`hub.py:98-127`: robot and web alike; invariant 11."""
    harness = build(tmp_path)
    with harness.client() as client, client.websocket_connect("/robot") as ws:
        drain_converge(ws)
        web = harness.hub.register("reachy", "web")
        harness.hub.broadcast("reachy", frames.session_reset())
        assert check(ws.receive_json())["type"] == "session_reset"
        assert [f["type"] for f in web.queue] == ["session_reset"]
