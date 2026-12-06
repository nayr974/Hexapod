"""BRIEF 841: the reply's `[EMOTION:x]` is taught, and the one it writes moves
the body.

The share of his spoken replies carrying a tag was about 95% a day up to 11-29
and fell to 70% (12-02), 50% (12-03) and 29% of the model's own replies on
12-06 (27 of 94; the day's other 153 spoken lines were the engine's canned
`LOST_LINE`). Read on gx10-1's store (`mode=ro`), the two halves of the chain:

* DOWNSTREAM LOSES NOTHING. Every stored reply with a tag has its
  `body.emotion` row and no untagged one has one, every day from 11-20 to
  12-06 (12-06: 27 tagged, 27 rows); the dropped-thinking rows carry a tag on
  at most one run a day. The words-for-him strip (788), the head labels (792),
  the clause splitter, the presynth (663) and the TTS retry (834) do not eat
  the tag; the model does not write it.
* THE MODEL WRITES IT FROM ITS OWN LINES. On the 12-01 to 12-06 reply
  requests, a tail whose robot lines all carry a tag gave a tagged reply 334
  times in 348; a tail under a quarter tagged gave one 55 times in 271. And
  the sealed instructions stopped carrying it: 718 took out "use `[EMOTION:*]`
  tags very often" and left the one tag line in the paragraph that says what a
  reply IS as a brake ("more tags is not more to say") right after "then stop:
  that is the whole reply". A one-sentence reply is where it shows: 6 of 39
  tagged on 12-06 (41 of 43 on 11-24).

So the fix is the teaching, in `prompts/AGENTS.md`'s own style: the shape of a
reply includes its tag, and the Body Language section says what the tag is
(the head and the antennas), names the eleven, and that a reply carries one.
No floor or quota on tags in code.

Parts:

1. THE SEALED INSTRUCTIONS TEACH THE TAG, read from the bootstrap as the
   assembler renders it (`load_bootstrap` -> `render_bootstrap`), the head of
   the sealed prefix. Red on main.
2. A TAG IN THE RAW OUTPUT REACHES THE BODY on the three ways a reply is
   voiced: the driven socket on its own, the first clause synthesised before
   the socket attached (663) and a TTS request the server dropped and the
   client sent again (834). The tap sees the deltas the engine broadcasts,
   the emotion frame goes downstream, and the run's `body.emotion` row names
   the tag. These pin what the store already shows (green on main).
"""

from __future__ import annotations

import asyncio
import pathlib

import pytest
from brain.body import Hub
from brain.body import emotion as body_emotion
from brain.body.emotion import EMOTION_TAGS
from brain.context import bootstrap
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.floor import FLOOR
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.presynth import Presynth
from brain.gateway_voice.session import VoiceSession
from brain.row_keys import BODY_EMOTION_EVENT, EVENT

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_834_a_dropped_tts_connection_is_retried import (
    SPEECH,
    IdleClosingServer,
    _engine_on,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"

asyncio_test = pytest.mark.asyncio


# ================================================ 1. the sealed instructions


def sealed_head() -> str:
    """The bootstrap files as the assembler renders them into the prefix
    (`ContextAssembler`: `load_bootstrap(prompts_root)` then
    `render_bootstrap`), from the tree under test (`no_live_state_dir`)."""
    return bootstrap.render_bootstrap(bootstrap.load_bootstrap(PROMPTS))


def paragraph(text: str, lead: str) -> str:
    """The one paragraph of `text` that opens with `lead`."""
    found = [p for p in text.split("\n\n") if p.startswith(lead)]
    assert len(found) == 1, f"{lead!r}: {len(found)} paragraphs"
    return found[0]


def body_language(text: str) -> str:
    """The `## Body Language` section's first paragraph."""
    section = text.split("\n## Body Language\n", 1)[1].split("\n## ", 1)[0]
    return section.strip().split("\n\n", 1)[0]


def test_the_shape_of_a_reply_includes_its_tag():
    """The paragraph that says what a reply IS names the tag as part of it.
    On main its only tag word is the brake, after "that is the whole reply",
    so a one-sentence reply ends at its full stop."""
    turn = paragraph(sealed_head(), "**How a turn goes.**")
    # 709's rule stays word for word (`test_709_...`); the tag joins it.
    assert "then stop: that is the whole reply." in turn
    assert ("The tag is part of that first sentence, not another line: "
            "a one-sentence reply ends on its `[EMOTION:x]`.") in turn
    # The tag is taught before the line that bounds it, not only bounded.
    assert turn.index("[EMOTION:x]") < turn.index("more tags is not more to say")


def test_the_body_language_says_what_the_tag_is_and_names_the_eleven():
    """What the tag does (the head and the antennas), the eleven by name, and
    that a reply carries one, ahead of 662's rule, which stays word for word."""
    opening = body_language(sealed_head())
    head, rule = opening.split("**Every reply has a tag right after its first sentence.**", 1)
    assert "the `[EMOTION:x]` tag is how it shows what you feel" in head
    assert "head and antennas" in head
    assert set(name for name in EMOTION_TAGS if f"`{name}`" in head) == set(EMOTION_TAGS)
    assert "so it always carries a tag" in head
    assert "Never leave it out and never put it first" in rule


def test_the_tag_is_taught_once_in_the_sealed_text_and_never_as_optional():
    """No sealed line teaches the opposite: the omission 718 removed stays out,
    and the new line is sealed once."""
    whole = sealed_head()
    assert whole.count("the `[EMOTION:x]` tag is how it shows what you feel") == 1
    assert "omit the tag" not in whole.lower()
    assert "very often" not in whole.lower()


# ================================================ 2. the tag reaches the body


SESSION = "t841"
#: A reply the way 662 asks for it: one sentence, the tag, the rest.
OPENING = "Hello there Ryan, it is good to hear your voice again. "
TAG = "[EMOTION:happy] "
REST = "I was just thinking about the garden and the rain."


@pytest.fixture(autouse=True)
def _clean():
    FLOOR.clear()
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    FLOOR.clear()
    ANCHORS.clear()
    PLAYBACK.clear()


class Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.pcm = 0

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.pcm += len(data)


class Body:
    """The brain's emotion tap as `app.py` wires it: on the broadcast, with the
    anchor registry and the ledger. `frames` is what reached the robot."""

    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.rows: list[dict] = []
        self.tap = body_emotion.emotion_tap(
            self._downstream,
            ledger=self.rows.append,
            anchor=ANCHORS.offer,
            anchor_terminal=ANCHORS.run_terminal,
        )

    def _downstream(self, _session_id: str, frame: dict) -> None:
        if frame.get("type") == "emotion":
            self.frames.append(frame)

    def emotion_rows(self, run_id: str) -> list[dict]:
        return [r for r in self.rows
                if r.get(EVENT) == BODY_EMOTION_EVENT and r.get("run_id") == run_id]


async def settle(session: VoiceSession, *, driven: bool = True) -> None:
    """Until the session has nothing left to speak. A bound against a hang,
    not an order: every engine here is in memory."""
    for _ in range(30000):
        if not session._speech_pending() and (not driven or session._driven_done):
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the reply never finished speaking")


def assert_reached(body: Body, run_id: str) -> None:
    assert [f.get("tag") for f in body.frames] == ["happy"], body.frames
    rows = body.emotion_rows(run_id)
    assert len(rows) == 1, body.rows
    assert rows[0]["tags"] == ["happy"]
    assert rows[0]["sent"] == 1 and rows[0]["dropped"] == 0


async def voiced(tts_engine) -> tuple[Body, VoiceSession, Sends]:
    """One reply on a driven socket that is already the speaker (the path
    before 663's early start): the engine broadcasts each delta, the tap sees
    it inside the broadcast, the socket after it."""
    run_id = "r841voiced"
    body = Body()
    sends = Sends()
    session = VoiceSession(
        send_json=sends.json, send_bytes=sends.bytes, config=VoiceConfig(),
        stt_engine=StubSttEngine(), tts_engine=tts_engine, session_id=SESSION,
    )
    session.driven = True
    session._turn_run_id = run_id
    ANCHORS.attach(SESSION, session._offer_anchor)
    try:
        for text in (OPENING + TAG, REST):
            body.tap(SESSION, {"type": "assistant_delta", "run_id": run_id, "text": text})
            await session._on_delta(text)
        body.tap(SESSION, {"type": "run_state", "run_id": run_id, "state": "final"})
        await session._on_terminal("final")
        await settle(session, driven=False)
        await session._maybe_finish_turn("audio_end")
    finally:
        ANCHORS.detach(SESSION, session._offer_anchor)
        await session.aclose()
    return body, session, sends


@asyncio_test
async def test_a_voiced_replys_tag_reaches_the_body_and_its_row():
    body, _session, sends = await voiced(StubTtsEngine(sample_rate=24000))
    assert sends.pcm > 0, "the reply was spoken"
    assert_reached(body, "r841voiced")


@asyncio_test
async def test_a_retried_replys_tag_reaches_the_body_and_its_row():
    """834: the server drops the first request before a byte; the client sends
    it again on a fresh connection and the reply is spoken. Its tag still
    moves the body."""
    server = IdleClosingServer()
    server.drop_next = 1
    engine = _engine_on(server)
    try:
        body, _session, sends = await voiced(engine)
    finally:
        await engine.aclose()
    assert server.dropped == [1], "the first request was dropped"
    assert server.served(SPEECH), "and the reply was spoken after the retry"
    assert sends.pcm > 0
    assert_reached(body, "r841voiced")


class CountingEngine:
    """An in-memory voice: two chunks a clause, every request recorded."""

    sample_rate = 24000

    def __init__(self) -> None:
        self.requests: list[str] = []

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append(text)
        for _ in range(2):
            await asyncio.sleep(0)
            yield b"\x10\x27" * 2400

    async def aclose(self) -> None:
        return None


@asyncio_test
async def test_a_presynthesised_replys_tag_reaches_the_body_and_its_row():
    """663: clause 0 is synthesised before the shell's socket asks, and the
    socket adopts it. The tag after the first sentence still reaches the body
    and its row, through the anchor the socket takes at the attach."""
    run_id = "r841presynth"
    engine = CountingEngine()
    hub = Hub()
    config = VoiceConfig()
    observers = RunObservers(hub, presynth=Presynth(tts_engine=engine, config=config))
    sends = Sends()
    socket = VoiceSession(
        send_json=sends.json, send_bytes=sends.bytes, config=config,
        stt_engine=StubSttEngine(), tts_engine=engine, hub=hub,
        observers=observers, ledger=lambda _row: None, session_id=SESSION,
        drive=False, speak=True,
    )
    body = Body()

    async def broadcast(frame: dict) -> None:
        body.tap(SESSION, frame)          # inside the engine's broadcast
        await socket._observer.on_frame(frame)   # then the session's watcher

    await socket.start()
    try:
        await broadcast({"type": "user_message_ack", "run_id": run_id})
        await broadcast({"type": "user_message", "run_id": run_id, "via": "voice",
                         "text": "hi"})
        await broadcast({"type": "assistant_delta", "run_id": run_id,
                         "text": OPENING + TAG})
        # Clause 0 left for the voice before the shell asked for the reply.
        for _ in range(1000):
            if engine.requests:
                break
            await asyncio.sleep(0)
        assert engine.requests, "no clause was presynthesised before the attach"
        early = engine.requests[0]
        await socket.attach_driven()
        await broadcast({"type": "assistant_delta", "run_id": run_id, "text": REST})
        await broadcast({"type": "run_state", "run_id": run_id, "state": "final"})
        await settle(socket)
    finally:
        await socket.aclose()

    assert engine.requests.count(early) == 1, "the socket adopted the early clause"
    assert sends.pcm > 0
    assert_reached(body, run_id)
