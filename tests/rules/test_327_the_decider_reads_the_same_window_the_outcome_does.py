"""BRIEF 327: the decider reads the same window the outcome does.

**THE TWO FAULTS, RE-VERIFIED AT THE SOURCE AND NOT INHERITED** (gx10-1,
2026-10-30, origin/main 1d5823d57):

* `ResponseDecider.verdict` read `after_ts=str(act.get("ts") or "")`
  (`brain/social/decide.py`; no line number, because a published line moves with
  the next commit that edits the file). For a frame that is
  the instant the act happened. For a SPOKEN act it is the instant the words
  were committed -- `perform` stamps the act row at the run's terminal and the
  speech runs on for some twenty seconds after it -- while the outcome window
  326 built opens at the speech's END (`_Waiting.from_ts`,
  `window_from: speech_end`). So 158 D2 was handed four seconds of the robot's
  own talking, counted `no_utterance`, never consumed, and
  `verdict_by: decider` was reachable for a glance and effectively never for a
  remark: a dead top rung on exactly the acts the precedence was built for.
* `row_keys.SPEAKING_REASON_CLOSED` (`socket_closed`) is one of the four closed
  words of the speaking row's `reason` and `session.py` imported three
  (`ENQUEUE`, `DRAINED`, `CANCELLED`).

**AND ONE CORRECTION TO THE BRIEF'S SECOND PREMISE, DRIVEN OUT OF THE REAL
GATEWAY BY THE ARM BELOW AND NOT REASONED.** The brief says a reply whose socket
died mid-speech "writes its falling edge under a word that is not its own" and
names `reply_cancelled`, through `aclose` -> `_cancel_tts`. It does not: `aclose`
calls `_finish_turn` FIRST (`session.py`, "`aclose` and the undriven path reach
the end of a reply through this method"), `_finish_turn` writes
`reply_drained`, and `SpeakingWriter.note`'s change test then swallows
`_cancel_tts`'s write entirely. So the word was `reply_drained` -- "the reply
finished" -- which is worse than a mis-spelled withdrawal: it is the word that
OPENS the outcome window, so 326 scored a posterior on four seconds after a
reply nobody heard the end of. The writer therefore goes in `_finish_turn`, and
`_cancel_tts` is left alone.

**EACH ARM NAMES THE MUTATION THAT REDS IT, AND WHICH LEVEL IT PROVES.** The
levels matter here because 326's own lesson was that a hand-written double can
be faithful to the level above and blind to the level below: the consumed arm
drives the REAL `ResponseDecider` over the REAL `DecisionClient` (only the HTTP
opener is a stub), and the socket-closed arm drives the REAL `VoiceSession`
through the real `RunObserver` and the real `SpeakingWriter` into the real
`Answerer` through `Brain._bind_speech_edges`.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import json
import pathlib
import time

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.marks import store_marks_sink
from brain.gateway_voice.session import VoiceSession
from brain.social import bid as bid_mod
from brain.social import decide as decide_mod
from brain.social import rows
from brain.speaking_state import SpeakingWriter
from brain.store import Store
from brain.turn import SpeechProgress

from brain import row_keys as rk
from tests.rules.test_326_a_raise_is_an_act_that_gets_an_outcome import (
    SESSION,
    Rig,
)
from tests.rules.test_social_decide_response import _client as decision_client

#: The act is stamped this far behind his turn, and the speech ends this far
#: behind it. Both are BRIEF 327's own numbers and both are derived from one
#: read of the clock below, never typed into a row.
ACT_BEHIND_S = 22.0
SPEECH_END_BEHIND_S = 2.0

#: An answer the floor cannot refuse (`DEFAULT_MIN_P['response']` is 0.6 at the
#: time of writing and the arm asserts the margin rather than assuming it).
ENGAGED = {"engaged": 0.95, "brush_off": 0.03, "unrelated": 0.02}

#: Three clauses, so the queue is not empty while the first is synthesising.
REPLY = ("The light moves across the sill. It only ever goes one way. "
         "I notice it every afternoon.")


# =========================================================== the tree under test
#
# **A BARE `make test` FROM A WORKTREE WITHOUT `PYTHONPATH` TESTS THE LIVE
# TREE** (CLAUDE.md, THE LIVE TREE), and on this landing the two trees differ by
# exactly this brief. RELATIVE, because a spelled worktree root can only ever
# pass in the tree that wrote it (`tests/test_no_worktree_root_is_spelled.py`).

ROOT = pathlib.Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "brain" / "src" / "brain" / "gateway_voice" / "session.py"


@pytest.mark.parametrize("module", [bid_mod, decide_mod])
def test_the_EDITED_MODULES_RESOLVED_INSIDE_THIS_TREE(module):
    """MUTATION: run this file with no `PYTHONPATH` from a worktree and it reds,
    naming the live tree's path -- which is the whole of the fault it guards.

    LEVEL: the import system. It proves nothing about the brief and everything
    about whether the arms below are about this tree.
    """
    source = pathlib.Path(module.__file__).resolve()
    assert source.is_relative_to(ROOT), f"{module.__name__} came from {source}"
    assert pathlib.Path(__file__).resolve().is_relative_to(ROOT)
    assert GATEWAY.is_file(), f"the third edited module is missing: {GATEWAY}"


# ======================================================================= the rig


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def store2(tmp_path):
    with Store.open(tmp_path / "second.db") as handle:
        yield handle


class Rig327(Rig):
    """326's rig with a SETTABLE WALL, which is the whole of what 327 needs.

    **THE THREE INSTANTS ARE DERIVED FROM ONE READ OF THE CLOCK.** The act's
    `ts` comes from `perform`'s `now`, the window's `from_ts` from the
    answerer's `wall` at the falling edge, and his turn's `ts` from the STORE's
    own clock -- which the test cannot drive. So the one it cannot set is taken
    as the origin (a turn appended in the same breath as `base`) and the other
    two are placed behind it, and every arm then asserts the gaps it got by
    READING THE ROWS BACK. A typed stamp against a stored one is this
    repository's two-clock fault.
    """

    def __init__(self, store, *, clients: int = 1):
        super().__init__(store, clients=clients)
        self.wall = [time.time()]
        self.answerer = bid_mod.Answerer(
            store, self.moment, hub=self.hub, relay=self.relay,
            session_id=SESSION, clock=lambda: self.now[0],
            wall=lambda: self.wall[0])

    def spoken_act_two_seconds_before_his_turn(self, said: str) -> dict:
        """The live shape of clause 1: act, then speech end, then his reply."""
        base = time.time()
        self.wall[0] = base - SPEECH_END_BEHIND_S
        out = self.raise_once(said, now=base - ACT_BEHIND_S)
        assert self.speech_ends() is True, "the window has to be open to score"
        self.his_turn("Oh, the one in the hallway.")
        return out

    def gaps(self) -> dict[str, float]:
        """The three instants, READ BACK out of the rows that carry them."""
        entry = self.answerer._pending[-1]
        his = [r for r in self.store.query(
            "turns", where={"session_id": SESSION, "role": rk.TURN_ROLE_HIS},
            order="id desc", limit=5)]
        assert his, "no turn of his was written"
        his_at = decide_mod._epoch(str(his[0]["ts"]))
        act_at = decide_mod._epoch(str(entry.act["ts"]))
        from_at = decide_mod._epoch(entry.from_ts)
        assert None not in (his_at, act_at, from_at)
        return {"his_after_act": his_at - act_at,
                "his_after_speech_end": his_at - from_at}

    def real_decider(self, *, probs=None):
        """158 D2's REAL class over the REAL client. Only the socket is a stub."""
        client = None
        if probs is not None:
            client, _opener = decision_client(probs=probs)
        def get(name, default=""):
            return "1" if name == decide_mod.KNOB_RESPONSE else default

        decider = decide_mod.ResponseDecider(client=client, get=get,
                                             store=self.store)
        assert decider.on() is True, "the knob has to be on to reach D2 at all"
        return decider


@contextlib.contextmanager
def _reads_recorded():
    """Record every call the PRODUCTION reader is given, in order, WHOLE.

    It wraps `decide.first_utterance_in_window` itself rather than counting a
    double's calls, so what it reports is what the production path did -- and
    the list is the instrument: a length of 2 is the two-reads fault and a
    wrong `after_ts` is the two-starts one, told apart by the same reading.

    **BRIEF 329 WIDENED IT FROM THE START TO THE WHOLE CALL.** It recorded
    `after_ts` alone, which is the only argument 327 moved; 329 moves the SPAN
    as well, and a recorder that keeps one argument cannot see a read taken
    over the wrong window from the right instant. The entries are the kwargs
    dicts, so this file's own arms read `c["after_ts"]`.
    """
    real = decide_mod.first_utterance_in_window
    calls: list[dict] = []

    def counted(store_, **kw):
        calls.append(dict(kw))
        return real(store_, **kw)

    decide_mod.first_utterance_in_window = counted
    try:
        yield calls
    finally:
        decide_mod.first_utterance_in_window = real


# ======================================= clause 1: the entry's window, not the act's


def test_A_REMARK_HIS_REPLY_LANDS_IN_IS_CONSUMED_BY_THE_REAL_DECIDER(store):
    """**THE DEAD TOP RUNG, MADE REACHABLE.** His reply is 2 s after the speech
    ended and 22 s after the act's own `ts`, which is the live shape of a raise:
    inside the outcome window, far outside a window measured from the act.

    PRE-327 this row carries `verdict_by: reply` -- D2 reads the robot's own
    talking time, counts `no_utterance`, writes nothing and hands the verdict
    down one rung.

    MUTATION: ignore `window` in `ResponseDecider.verdict` and read
    `after_ts=str(act.get("ts") or "")` again (the pre-327 line) and this reds
    with `consumed == 0`, `no_utterance == 1` and `verdict_by: reply`.

    LEVEL: the real `ResponseDecider` over the real `DecisionClient` and the
    real `Answerer.score`; the stub is the HTTP opener alone, so the floor, the
    parse, the mapping and the row are all production code.
    """
    rig = Rig327(store)
    rig.spoken_act_two_seconds_before_his_turn("I keep thinking about that window.")

    #: THE GAPS ARE MEASURED, NOT ASSUMED: this is the premise of the arm and a
    #: fixture that drifted would otherwise prove the opposite thing quietly.
    gaps = rig.gaps()
    assert gaps["his_after_act"] > rows.OUTCOME_WINDOW_S, gaps
    assert ACT_BEHIND_S - 2.0 <= gaps["his_after_act"] <= ACT_BEHIND_S + 2.0, gaps
    assert 0.0 <= gaps["his_after_speech_end"] <= rows.OUTCOME_WINDOW_S, gaps

    decider = rig.real_decider(probs=ENGAGED)
    assert max(ENGAGED.values()) > decider.min_p(), "the answer must clear the floor"
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": False}, decider=decider)

    assert len(written) == 1
    assert decider.asked == 1 and decider.consumed == 1, decider.fallbacks
    assert decider.no_utterance == 0 and decider.blind_reads == 0
    assert written[0]["window_from"] == rows.OUTCOME_FROM_SPEECH_END
    assert written[0]["verdict_by"] == rows.OUTCOME_BY_DECIDER
    assert written[0]["verdict"] == rows.OUTCOME_POSITIVE
    assert rig.answerer.describe()["verdict_by_reply"] == 0, \
        "the top rung spoke, so the reply branch must not have"


def test_ONE_READ_OF_HIS_UTTERANCES_PER_ACT_WITH_ONE_START(store, store2):
    """**THE THING THIS BRIEF REMOVES IS TWO STARTS, AND TWO READS WITH IT.**
    Pre-327 a spoken act with the decider on read `turns` twice -- once from the
    act's `ts` for D2 and once from the entry's `from_ts` for the reply branch.
    Now it is read once, and the one `after_ts` it is read on is the entry's.

    MUTATION: give `_replied_in` its own `first_utterance_in_window` call back
    (the pre-327 body) and this reds at 2 reads; pass `act["ts"]` as the start
    and it reds on the recorded `after_ts`.

    LEVEL: the seam between `Answerer.score` and `decide`, instrumented by
    wrapping the production reader -- so it counts the calls the production code
    makes and not a double's.
    """
    rig = Rig327(store)
    rig.spoken_act_two_seconds_before_his_turn("Another thought about it.")
    entry_from_ts = rig.answerer._pending[-1].from_ts
    act_ts = str(rig.answerer._pending[-1].act["ts"])
    assert entry_from_ts != act_ts, "the two starts have to differ, or nothing is proved"

    with _reads_recorded() as calls:
        decider = rig.real_decider(probs=ENGAGED)
        rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
        written = rig.score(attentive={"id:Ryan": False}, decider=decider)

    assert len(written) == 1
    assert [c["after_ts"] for c in calls] == [entry_from_ts], \
        f"one read from the entry's start, got {calls} (act ts {act_ts})"

    #: ---- AND WHERE BOTH CONSUMERS RUN, WHICH IS WHERE THE SHARING SHOWS.
    #: The arm above consumes, so the reply branch is never reached and one
    #: read would also be one read with no sharing at all. With the knob on and
    #: NO CLIENT -- every box whose decision service is down -- D2 reads, writes
    #: its fallback row, consumes nothing, and the reply branch then asks the
    #: SAME question. That is two consumers and it must still be one read.
    #:
    #: MUTATION: drop `_WindowRead`'s memo (re-read on every call) and this
    #: reds at 2 reads, both from the right start -- the two-READS half of the
    #: fault, which the part above cannot see.
    rig2 = Rig327(store2)
    rig2.spoken_act_two_seconds_before_his_turn("And a third.")
    entry2 = rig2.answerer._pending[-1].from_ts
    with _reads_recorded() as calls2:
        quiet = rig2.real_decider()
        rig2.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
        row2 = rig2.score(attentive={"id:Ryan": False}, decider=quiet)[0]
    assert quiet.asked == 1 and quiet.consumed == 0 and quiet.rows == 1
    assert row2["verdict_by"] == rows.OUTCOME_BY_REPLY, \
        "the reply branch has to have run, or the sharing is untested"
    assert [c["after_ts"] for c in calls2] == [entry2], \
        f"two consumers, one read; got {calls2}"


def test_A_FRAME_IS_READ_FROM_ITS_OWN_ts_AND_ITS_ROW_IS_UNCHANGED(store, store2):
    """**THE EASIEST WRONG IMPLEMENTATION PASSES THE SPEECH-END INSTANT FOR
    EVERYTHING**, and a frame has no speech. A rung-2 act is sent and it is
    over, so the act and the end of the act are one instant: `register`'s
    no-run-id branch sets `from_ts` to the act's own `ts`, and this arm proves
    that is the start D2 is handed -- twice, once where the window is empty and
    once where it is not, because a start is only proved by a read that could
    have found something.

    The row is pinned FIELD BY FIELD AND AS BYTES. The byte form is the one a
    key quietly changing type cannot satisfy (`level: False` and `level: 0`
    compare equal in Python and serialise differently), and the bytes were taken
    from a PRE-327 tree's own output for these inputs, not from this one's.

    MUTATION: pass `_iso(self._wall())` as every entry's `from_ts`, or hand the
    decider the speech-end instant for frames too, and part 1 reds on
    `after_ts`. Change any field of the row and it reds on the bytes.

    LEVEL: the real `Answerer.initiate` writer, the real `ResponseDecider` over
    the real `DecisionClient` and the real reader. Part 1's wall is frozen so
    the row is a constant, which is what makes a byte comparison possible at
    all; part 2 runs on the clock the store writes.
    """
    #: ---- part 1: the deterministic row, and the start of a read that misses.
    rig = Rig327(store)
    rig.wall[0] = 1_791_000_000.0  #: frozen, so `ts` is a constant, not a clock
    act = rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                why="curiosity")
    assert act is not None and act["delivered"] is True
    assert act["rung"] == rows.RUNG_COMPOSED
    entry = rig.answerer._pending[-1]
    assert entry.window_from == rows.OUTCOME_FROM_ACT
    assert entry.from_ts == str(act["ts"]), \
        "a frame's window opens at the act, so the two are one instant"

    #: A turn of his the STORE stamps -- weeks after this frozen act, so the
    #: window misses it and the denominator is still non-zero.
    rig.his_turn("Mm, go on.")
    with _reads_recorded() as calls:
        decider = rig.real_decider(probs=ENGAGED)
        rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
        written = rig.score(attentive={"id:Ryan": True}, decider=decider)
    assert [c["after_ts"] for c in calls] == [str(act["ts"])], \
        f"a frame must be read from its own ts, got {calls}"
    assert decider.no_utterance == 1 and decider.consumed == 0

    assert len(written) == 1
    row = written[0]
    assert row == {
        "event": rows.OUTCOME,
        "ts": "2026-10-03T04:00:00.000Z",
        "act": "curiosity",
        "kind": rows.ACT_COMPOSED,
        "rung": rows.RUNG_COMPOSED,
        "who": "id:Ryan",
        "verdict": rows.OUTCOME_POSITIVE,
        "level": True,
        "window_s": rows.OUTCOME_WINDOW_S,
        "posterior": rows.POSTERIOR_INITIATED,
        "origin": "",
        "window_from": rows.OUTCOME_FROM_ACT,
        "verdict_by": rows.OUTCOME_BY_LEVEL,
        #: BRIEF 632: a frame is no bid at a lowered bar.
        "engaged": False,
    }, row
    assert json.dumps(row, sort_keys=True, separators=(",", ":")).encode() == (
        b'{"act":"curiosity","engaged":false,"event":"social.outcome","kind":"composed",'
        b'"level":true,"origin":"","posterior":"initiated","rung":2,'
        b'"ts":"2026-10-03T04:00:00.000Z","verdict":"positive",'
        b'"verdict_by":"level","who":"id:Ryan","window_from":"act",'
        b'"window_s":4.0}')

    #: ---- part 2: the same start, on a window his turn IS inside. The frame
    #: path still reaches the top rung -- 327 narrowed nothing.
    live = Rig327(store2)
    live.wall[0] = time.time()
    act2 = live.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                  why="curiosity")
    assert act2 is not None
    live.his_turn("Mm, go on.")
    with _reads_recorded() as calls2:
        decider2 = live.real_decider(probs=ENGAGED)
        live.advance(rows.OUTCOME_WINDOW_S + 0.1)
        row2 = live.score(attentive={"id:Ryan": False}, decider=decider2)[0]
    assert [c["after_ts"] for c in calls2] == [str(act2["ts"])], calls2
    assert decider2.consumed == 1
    assert row2["window_from"] == rows.OUTCOME_FROM_ACT
    assert row2["verdict_by"] == rows.OUTCOME_BY_DECIDER

def test_A_BLIND_READ_IS_STILL_NOT_A_SILENT_WINDOW(store):
    """One read shared by two consumers must not collapse the two zeros into
    one. With no session id the read is BLIND: D2 counts `blind_reads` and
    writes no row, and the reply branch falls through to the level -- exactly as
    the pre-326 code did, and for the convincing-zero rule's reason.

    MUTATION: return `("", 1)` from `_utterances`'s no-session branch and this
    reds -- `no_utterance` moves instead of `blind_reads` and D2 writes a
    fallback row claiming the engine was asked about a silent window.

    LEVEL: `Answerer._utterances` and the real decider; no store read happens at
    all on this path, which is the point.
    """
    rig = Rig327(store)
    rig.answerer._session_id = ""
    act = rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                why="curiosity")
    assert act is not None
    rig.his_turn("I am right here.")
    decider = rig.real_decider(probs=ENGAGED)
    rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
    row = rig.score(attentive={"id:Ryan": False}, decider=decider)[0]
    assert decider.blind_reads == 1 and decider.no_utterance == 0
    assert decider.asked == 0 and decider.rows == 0
    assert row["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert row["verdict"] == rows.OUTCOME_NEGATIVE



def test_A_READER_THAT_RAISES_IS_A_BLIND_READ_AND_NOT_A_SILENT_WINDOW(store):
    """The second zero, from the other side. `first_utterance_in_window` swallows
    an unreadable STORE itself and returns `("", 0)`; this arm makes the READER
    raise, which is what `_utterances`' own `except` is for -- and the answer has
    to be the same blind `("", 0)`, not a silent window.

    It exists because the sweep said so: with the branch returning `("", 1)`
    instead, nothing in the suite moved (mutation M11 found no arm), so the one
    place a wrong zero here would reach a posterior had no test over it.

    MUTATION: return `("", 1)` from `_utterances`' `except` and this reds --
    `no_utterance` moves instead of `blind_reads`, and D2 writes a fallback row
    claiming it was asked about a window it never saw.

    LEVEL: `Answerer._utterances` and the real decider; the raising reader is
    the only double, and it stands where the production import does.
    """
    rig = Rig327(store)
    rig.wall[0] = time.time()
    act = rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                why="curiosity")
    assert act is not None
    rig.his_turn("I am right here.")

    def boom(store_, **kw):
        raise RuntimeError("the reader is down")

    real = decide_mod.first_utterance_in_window
    decide_mod.first_utterance_in_window = boom
    try:
        decider = rig.real_decider(probs=ENGAGED)
        rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
        row = rig.score(attentive={"id:Ryan": False}, decider=decider)[0]
    finally:
        decide_mod.first_utterance_in_window = real

    assert decider.blind_reads == 1 and decider.no_utterance == 0
    assert decider.asked == 0 and decider.rows == 0
    assert row["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert row["verdict"] == rows.OUTCOME_NEGATIVE

# ============================== clause 2: the fourth word gets its writer


def _gateway_socket(observer, store, *, speaking, delay_s: float = 0.005) -> VoiceSession:
    """One of the Pi's per-reply TTS sockets (contract 2.3), with a real writer.

    The construction is `tests/rules/test_one_voice_at_a_time.py`'s, which is
    the suite's own shape for driving this socket, plus the `speaking` writer
    `app.py` injects in service.
    """

    class _Sends:
        def __init__(self) -> None:
            self.frames: list[dict] = []
            self.binary: list[bytes] = []

        async def json(self, frame) -> None:
            self.frames.append(frame)

        async def bytes(self, data: bytes) -> None:
            self.binary.append(data)

    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(delay_s=delay_s),
        observers=None,
        ledger=store_marks_sink(store, writer="test"),
        drive=False,
        speaking=speaking,
    )
    session._observer = observer
    return session


def _bound_writer(store, answerer, *, at: float):
    """The REAL `SpeakingWriter`, bound to the answerer the way `app.py` binds it."""
    from brain.app import Brain

    writer = SpeakingWriter(store, now=lambda: at)
    brain = Brain.__new__(Brain)
    brain.gates = None
    brain.social_answerer = answerer
    brain._bind_speech_edges(writer)
    return writer


def test_A_SOCKET_THAT_GOES_AWAY_MID_REPLY_WRITES_socket_closed(store):
    """**THE WORD WITH NO WRITER, WALKED THROUGH THE REAL GATEWAY.** The reply
    is really enqueued on a real `VoiceSession` (so the RISING edge is the
    production one), the socket is then really closed mid-reply, and the falling
    edge is read off the state row the real `SpeakingWriter` wrote.

    PRE-327 the reason on that row is `reply_drained` -- measured here, which is
    how the brief's `reply_cancelled` premise was corrected -- and `drained` is
    the word 326 OPENS a window on.

    MUTATION: write `SPEAKING_REASON_DRAINED` unconditionally at
    `_finish_turn`'s falling edge (the pre-327 line) and this reds on the row's
    `reason`, on the counter, and on the outcome row a withdrawn registration
    must not have.

    LEVEL: the real `VoiceSession`, the real `RunObserver`, the real
    `SpeakingWriter`, the real `Brain._bind_speech_edges` and the real
    `Answerer` -- five production objects and no double between them. Only the
    STT and TTS engines are stubs, and neither can decide a reason.
    """
    rig = Rig327(store)
    #: A raise registered under the run the gateway is about to speak, so the
    #: edge and the registration are about ONE reply.
    rig.raise_once("I keep thinking about that window.", run_id="rA",
                   now=time.time())
    assert rig.answerer.describe()["awaiting"] == 1

    writer = _bound_writer(store, rig.answerer, at=rig.wall[0])

    async def drive() -> None:
        observer = RunObserver(hub=None, session_id=SESSION)
        observer.progress = SpeechProgress()
        #: A SLOW ENGINE, so the reply is provably still in flight when the
        #: socket goes: a reply that had already drained writes its own falling
        #: edge and `note`'s change test then swallows the close, which is a
        #: different event and not the one this arm is about.
        socket = _gateway_socket(observer, store, speaking=writer, delay_s=5.0)
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await socket.attach_driven()
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA",
                                 "text": REPLY})
        #: THE RISING EDGE IS THE GATEWAY'S OWN, or there is no falling edge.
        assert writer.last is not None
        assert writer.last[rk.SPEAKING_BUSY] is True
        assert writer.last[rk.SPEAKING_REASON] == rk.SPEAKING_REASON_ENQUEUE
        assert socket._speech_pending() is True, \
            "the reply must still be in flight, or this is not a MID-reply close"
        #: THE SOCKET GOES AWAY MID-REPLY.
        await socket.aclose()

    asyncio.run(drive())

    assert writer.last[rk.SPEAKING_BUSY] is False
    assert writer.last[rk.SPEAKING_REASON] == rk.SPEAKING_REASON_CLOSED
    assert writer.last[rk.SPEAKING_RUN_ID] == "rA"

    #: AND 326's WITHDRAW BRANCH SAW IT: no window, no row, its own counter.
    counts = rig.answerer.describe()
    assert counts["speech_end_closed"] == 1
    assert counts["speech_end_withdrawn"] == 0, "the two words are DISJOINT"
    assert counts["speech_end_opened"] == 0 and counts["awaiting"] == 0
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    assert rig.score(attentive={"id:Ryan": True}) == []
    assert rig.outcomes() == [], "no sound reached him, so no row"


def test_socket_closed_WITHDRAWS_EXACTLY_AS_reply_cancelled_DOES(store, store2):
    """The two words, same act, same edge, side by side: both withdraw, neither
    writes a row, and each moves its OWN counter.

    MUTATION: drop the `SPEAKING_REASON_CLOSED` branch from
    `_open_at_speech_end` and this reds with a window OPEN on a reply nobody
    heard -- which is the pre-327 state for a closed socket that arrived
    spelled correctly.

    LEVEL: `Answerer.note_speech_end` and `_open_at_speech_end` through the
    production `SpeakingWriter` bind; the gateway is one arm up.
    """
    closed_rig = Rig327(store)
    closed_rig.raise_once("One.", now=time.time())
    assert closed_rig.speech_ends(reason=rk.SPEAKING_REASON_CLOSED) is False
    closed = closed_rig.answerer.describe()
    assert (closed["speech_end_closed"], closed["speech_end_withdrawn"]) == (1, 0)

    barged_rig = Rig327(store2)
    barged_rig.raise_once("Two.", origin="reverie", now=time.time())
    assert barged_rig.speech_ends(reason=rk.SPEAKING_REASON_CANCELLED) is False
    barged = barged_rig.answerer.describe()
    assert (barged["speech_end_closed"], barged["speech_end_withdrawn"]) == (0, 1)

    for rig in (closed_rig, barged_rig):
        rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
        assert rig.score(attentive={"id:Ryan": True}) == []
        assert rig.outcomes() == []


def test_EVERY_ONE_OF_THE_FOUR_REASON_WORDS_HAS_A_WRITER_IN_THE_GATEWAY():
    """**A CLOSED SET WITH A DENOMINATOR, WALKED OVER THE SOURCE.** The census
    is keyed on the WRITER CALL -- every `self._note_speaking(...)` in
    `gateway_voice/session.py` -- and collects the `SPEAKING_REASON_*` names
    that reach its second argument, including both arms of a conditional. Keyed
    on the name alone it would count the import block and pass over an unwired
    word, which is this repository's AST-census fault.

    `_note_speaking` is the ONE seam: `SpeakingWriter.note` has exactly one
    caller in `brain/` and it is inside that method.

    MUTATION: remove the `SPEAKING_REASON_CLOSED` arm from `_cancel_tts`'s
    falling edge and this reds naming `socket_closed` as unwritten -- which is
    origin/main's state at 1d5823d57.
    """
    declared = {n for n in dir(rk) if n.startswith("SPEAKING_REASON_")}
    assert len(declared) == 4, sorted(declared)
    words = {getattr(rk, n) for n in declared}
    assert words == {"clause_enqueued", "reply_drained", "reply_cancelled",
                     "socket_closed"}

    tree = ast.parse(GATEWAY.read_text(encoding="utf-8"))
    written: set[str] = set()
    sites = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and fn.attr == "_note_speaking"):
            continue
        sites += 1
        for name in ast.walk(node):
            if isinstance(name, ast.Name) and name.id in declared:
                written.add(name.id)
    assert sites == 3, f"the gateway's writer call sites moved: {sites}"
    missing = declared - written
    assert not missing, (
        f"{len(written)} of {len(declared)} reason words have a writer in "
        f"{GATEWAY.name}; unwritten: {sorted(getattr(rk, n) for n in missing)}")


# ================================================== clause 3: the health key


def test_HEALTH_SOCIAL_ANSWERER_CARRIES_speech_end_closed(store):
    """The counter is READABLE, through `Brain.health()` and not off the object.
    326's four were added and read nowhere until a brief asked; a counter that
    exists, is correct and is readable nowhere is `MomentTask.describe()`'s own
    task 139 fault.

    MUTATION: drop the key from `Answerer.describe` and this reds; name it
    `closed` and the denominator line below reds on the pair.

    LEVEL: the real `Brain.health()` over a real `MomentTask` and `Answerer`.
    """
    import tests.test_health_social_block as hs

    brain = hs._brain()
    brain.social_moment_task = hs._task(store, now=[1000.0])
    answerer = brain.health()["social"]["answerer"]
    assert "speech_end_closed" in answerer, sorted(answerer)
    assert answerer["speech_end_closed"] == 0
    #: BESIDE, not instead of: 326's four are all still there.
    for name in ("awaiting", "speech_end_opened", "speech_end_withdrawn",
                 "speech_end_abandoned", "verdict_by_reply"):
        assert name in answerer, sorted(answerer)


# =================================================== clause 4: nothing else


def test_OUTCOME_KEYS_IS_UNCHANGED_BY_THIS_BRIEF():
    """327 moves which WINDOW is read and which WORD a withdrawal carries. It
    adds no field to the outcome row, so the shape the readers parse is 326's.

    MUTATION: add or drop a key here and it reds; this is a pin, not a reading.
    """
    assert rows.OUTCOME_KEYS == frozenset({
        "event", "ts", "act", "kind", "rung", "who", "verdict", "level",
        "window_s", "posterior", "origin", "window_from", "verdict_by",
        #: BRIEF 632: the act's engagement, carried.
        "engaged"})
    assert rows.OUTCOME_WINDOW_FROMS == ("act", "speech_end")
    assert rows.OUTCOME_VERDICT_BYS == ("reply", "level", "decider")


def test_THE_DECIDER_S_FIVE_COUNTERS_KEEP_THEIR_MEANINGS(store):
    """`asked`, `no_utterance`, `blind_reads`, `consumed` and `rows` are what
    they were: 327 moved the START of D2's read and nothing about what it counts.
    A silent window on a SPOKEN act still reads `no_utterance` -- now about the
    four seconds after the speech rather than four seconds of the speech.

    MUTATION: count a blind read as `no_utterance` (or either as `asked`) and
    this reds; the three are separate because they are three different faults.

    LEVEL: the real decider through the real `score`, with no client wired --
    the shape every box with the knob on and the service down is in.
    """
    rig = Rig327(store)
    #: A turn of his BEFORE the window, so the denominator is non-zero and the
    #: window is still empty -- the pair that tells a silent window from a blind
    #: read. The margin is asserted from the rows, not assumed.
    rig.his_turn("Said this before any of it.")
    base = time.time() + 1.0
    rig.wall[0] = base
    rig.raise_once("Nothing comes back.", now=base - ACT_BEHIND_S)
    assert rig.speech_ends() is True
    gaps = rig.gaps()
    assert gaps["his_after_speech_end"] < 0.0, gaps
    decider = rig.real_decider()
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    row = rig.score(attentive={"id:Ryan": True}, decider=decider)[0]
    assert decider.no_utterance == 1
    assert decider.asked == 0 and decider.consumed == 0
    assert decider.blind_reads == 0, "the lookback found rows, so it was not blind"
    assert decider.rows == 0, "no sample, no row"
    assert row["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert row["verdict"] == rows.OUTCOME_POSITIVE

