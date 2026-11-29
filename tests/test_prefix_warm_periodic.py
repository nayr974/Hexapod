"""TASK 46 ITEM 3: the periodic prefix warm, its three guards and its probe.

WHAT ORDERED IT. 2026-09-19T00:39:45Z, the first call after 70 minutes of
silence: **2,813 ms** at `prompt_tokens 16,300` against a **14,400-token
seal**, so the ~1,900 tokens of volatile region cannot account for it -- what
was evicted in those 70 minutes was the stable prefix itself. `TTFT = 220 +
0.586 x uncached` (r=0.957, n=35, gx10-1). Part I: a warm's gain intact at
101 s, gone by 757 s (n=2 pairs). Part J: a warm on a cached prefix costs
377 ms (n=1).

EVERY TEST HERE CARRIES ITS OWN NEGATIVE AND ITS OWN POSITIVE, in one
function. CLAUDE.md: "a check is seen to fail before it is trusted", and the
family it is about is the guard that never fires -- a test that only asserts
"it did not warm" passes just as well against a loop that can never warm at
all, which is the vacuous half of the 2026-09-18 `is`-on-a-bound-method fault.
So the mic is opened and the assertion is made again; the run is finished and
the assertion is made again; the clock is advanced and the assertion is made
again.

THE SIGNALS ARE THE REAL ONES. `open_mics` is driven through the process's own
`INGEST` registry -- the object `/health.voice.mic_ingest` is a `snapshot()`
of -- by arming and closing counters the way `VoiceSession` does, not by
stubbing the method. `runs_in_flight` is driven through a fake engine, and
`test_the_engine_still_exposes_the_two_methods_the_guard_reads` asserts the
real `RunEngine` still has the two methods that fake stands for: a renamed
`active_run_id` would otherwise leave this guard reading nothing for ever,
which is exactly the reader-with-no-writer fault `row_keys.py` exists for.
"""

from __future__ import annotations

import asyncio
import pathlib
from types import SimpleNamespace

import pytest
from brain.app import Config
from brain.context.warm_loop import (
    HELD_INTERVAL,
    HELD_NOT_READY,
    HELD_OFF,
    HELD_RUN_IN_FLIGHT,
    PREFIX_WARM_PERIOD_S,
    PeriodicWarm,
)
from brain.gateway_voice.ingest import INGEST
from brain.row_keys import (
    WARM_CACHE_HITS,
    WARM_CACHE_QUERIES,
    WARM_PERIODIC,
    WARM_UNCACHED,
    WARM_UNCACHED_CLEAN,
)
from brain.turn.engine import RunEngine

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[1]

#: The night's own numbers, so a row read in a failure message is recognisable.
PROMPT_TOKENS = 16_300
CACHED_TOKENS = 14_400


class FakeClock:
    """A monotonic clock a test advances by hand."""

    def __init__(self, at: float = 1_000.0) -> None:
        self.at = float(at)

    def __call__(self) -> float:
        return self.at

    def advance(self, seconds: float) -> float:
        self.at += float(seconds)
        return self.at


class FakeEngine:
    """`RunEngine`'s three helpers, with the same shapes.

    `sessions()` -> ids, `active_run_id(id)` / `queued_run_id(id)` -> a run id
    or None. Held against the real class by the contract test below.
    """

    def __init__(self) -> None:
        self.active: dict[str, str | None] = {}
        self.queued: dict[str, str | None] = {}
        self.raises = False

    def sessions(self):
        if self.raises:
            raise RuntimeError("the registry is unreadable")
        return tuple(set(self.active) | set(self.queued))

    def active_run_id(self, session_id: str) -> str | None:
        return self.active.get(session_id)

    def queued_run_id(self, session_id: str) -> str | None:
        return self.queued.get(session_id)


class FakeBrain:
    """`Brain`'s surface as the loop reads it, and nothing else.

    `warm_prefix` stamps `_warm_last_at` in the same place the real one does
    (its `finally`), because the interval guard reads that field and a fake
    that did not stamp it would make the interval test vacuous.
    """

    def __init__(self, clock: FakeClock, *, ready: bool = True) -> None:
        self.clock = clock
        self.ready = ready
        self.engine = FakeEngine()
        #: Empty on purpose: `_read_counters` must not touch the network in a
        #: unit test, and an empty Tier A url is its early return.
        self.config = SimpleNamespace(tier_a_url="")
        self.warm: dict | None = None
        self._warm_last_at: float | None = None
        self.calls = 0
        self.raise_on_warm: BaseException | None = None

    async def warm_prefix(self, session_id: str | None = None, **_kw) -> dict:
        self.calls += 1
        if self.raise_on_warm is not None:
            self._warm_last_at = self.clock()
            raise self.raise_on_warm
        row = {
            "ran": True, "ok": True, "session": session_id or "robot",
            "ms": 377,
            "prompt_tokens": PROMPT_TOKENS,
            "cached_tokens": CACHED_TOKENS,
            "completion_tokens": 3,
        }
        self.warm = row
        self._warm_last_at = self.clock()
        return row


@pytest.fixture(autouse=True)
def clean_ingest():
    """The registry is one per process; a leaked counter is a leaked guard."""
    INGEST.clear()
    yield
    INGEST.clear()


def open_mic(session: str = "robot", socket: str = "s1", *, bytes_: int = 640):
    """Arm a counter and put bytes on it, as `VoiceSession` does.

    `VoiceSession.__init__` calls `INGEST.open(...)` and `on_binary` calls
    `note(...)`. **Bytes are not what makes it a microphone** -- see
    `open_reply_socket` and section 1b: a socket is a microphone from the
    instant it opens, and only a `tts` on an audio-less socket unmakes it.
    This helper puts bytes on because a speaking session is the ordinary case,
    not because the guard needs them.
    """
    counter = INGEST.open(session, socket)
    if bytes_:
        counter.note(bytes_)
    return counter


def open_reply_socket(session: str = "robot", socket: str = "tts-1"):
    """One of the Pi's per-reply sockets: no audio, ever, and one `tts`.

    Contract 2.3. `CortexTtsSession._ensure_open` sends the `tts` in the same
    block as the `connect` (`cortex_client.py:514-540`), so this pair is what
    the registry sees a reply socket do, in that order, one RTT apart.
    """
    counter = INGEST.open(session, socket)
    counter.note_tts()
    return counter


def loop_for(brain: FakeBrain, clock: FakeClock, *, period_s: float = 120.0,
             counters=None) -> PeriodicWarm:
    return PeriodicWarm(brain, period_s=period_s, clock=clock, counters=counters)


def due(loop: PeriodicWarm) -> bool:
    return loop.hold() is None


# =====================================================================
# 1. no warm without an open voice session
# =====================================================================


@pytest.mark.asyncio
async def test_AN_EMPTY_HOUSE_WARMS_the_microphone_guard_is_gone():
    """**TASK 143 ITEM 4, and this test is the old one inverted.**

    It used to assert `hold() == HELD_NO_VOICE` with no socket open, with a
    reply socket open, and after the microphone closed again. The ruling of
    2026-10-05 struck that guard: the ARRIVAL GREETING is the one turn that
    happens before any microphone socket exists -- the robot notices him by
    camera and speaks first -- so the guard was exactly true at the moment the
    prefix was most needed, and that greeting paid a 12.4 s cold prefill
    (`prompt_tokens 22882, cached_tokens 0`) after 2 h 15 m with no tier-A call.

    The three states the old guard held on are walked here and each one WARMS,
    and the positive is still in the same function so the assertion cannot pass
    against a loop that warms unconditionally for some other reason: the two
    checks that DO remain are driven shut in their own tests below.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    loop = loop_for(brain, clock)
    clock.advance(1_000)  # far past the interval, so only the mic is in question

    # 1. NO SOCKET AT ALL -- the arrival-greeting state, and it warms now.
    assert loop.open_mics() == 0
    assert loop.hold() is None
    row = await loop.tick()
    assert brain.calls == 1
    assert row is not None and row[WARM_PERIODIC] is True

    # 2. ONE OF THE PI'S PER-REPLY SOCKETS, which is still not a microphone --
    # the `bytes_` lesson is unchanged and `open_mics` still reads 0 here --
    # and the loop warms anyway, because nothing reads that number as a guard.
    silent = open_reply_socket()
    clock.advance(1_000)
    assert loop.open_mics() == 0
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 2
    INGEST.close(silent)

    # 3. THE MICROPHONE OPEN AND CARRYING AUDIO: unchanged behaviour.
    mic = open_mic()
    clock.advance(1_000)
    assert loop.open_mics() == 1
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 3

    # 4. AND BACK: the socket closes and the loop KEEPS GOING, which is the
    # whole of the change -- this is where it used to stop for the night.
    INGEST.close(mic)
    clock.advance(1_000)
    assert loop.open_mics() == 0
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 4

    #: NO HOLD OF ANY KIND was recorded across the four, so the reason strings
    #: cannot be hiding the old one under a new name.
    assert loop.held == {}, loop.held
    #: AND THE READING SURVIVES ON `/health`, because a reader who sees warms in
    #: an empty house needs to know nobody is connected.
    assert loop.snapshot()["open_mics"] == 0


@pytest.mark.asyncio
async def test_no_warm_before_the_startup_warm_has_landed():
    """`ready` is false while `/health` says `warming`. Nothing to keep warm
    yet, and a second request beside the startup warm is contention for the
    one prefix both are trying to cache."""
    clock = FakeClock()
    brain = FakeBrain(clock, ready=False)
    open_mic()
    loop = loop_for(brain, clock)
    clock.advance(1_000)

    assert loop.hold() == HELD_NOT_READY
    assert await loop.tick() is None
    assert brain.calls == 0

    brain.ready = True
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 1


# =====================================================================
# 1b. THE GUARD THAT HELD IN EXACTLY THE SITUATION IT WAS BUILT FOR
#
# `open_mics()` shipped as `sum(1 for c in self._open if c.bytes_)`. `bytes_`
# is cumulative and never subtracted, so the test reads "audio has arrived at
# some point on this socket" -- and every socket is born failing it. The three
# tests below are the three things that has to stop meaning.
#
# The sockets are the real ones: `VoiceSession.__init__` arms the counter and
# `VoiceSession.on_tts` marks the role, so nothing here is a hand-built
# registry agreeing with a hand-built predicate.
# =====================================================================


def pi_socket(session: str = "reachy") -> object:
    """A real `VoiceSession`, armed through the production `__init__`.

    Byte-identical to the Pi's at this point, because the Pi's two sockets are
    byte-identical to EACH OTHER at the handshake (contract 1: no hello, no
    configuration message; one `_realtime_url()` builds both,
    `robot/src/rrrobot/voice/cortex_client.py:71-77, 123, 301`). What it
    becomes is decided by its first payload and by nothing else, which is the
    finding this whole section rests on.
    """
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    sent: list = []

    async def send_json(frame):
        sent.append(frame)

    async def send_bytes(_data):  # pragma: no cover - nothing speaks here
        raise AssertionError("this session sends no audio")

    s = VoiceSession(
        send_json=send_json, send_bytes=send_bytes, config=VoiceConfig(),
        stt_engine=None, tts_engine=None, session_id=session,
    )
    s.sent = sent  # type: ignore[attr-defined]
    return s


@pytest.mark.asyncio
async def test_a_microphone_that_has_not_been_spoken_into_is_an_open_voice_session():
    """**THE REGRESSION.** A socket opened and not yet spoken into IS a voice
    session, and it is the only kind that exists for the first seconds --
    70 minutes, on 2026-09-19 -- of every session the robot has.

    The negative is in the same function and it is the old rule's own words:
    the counter still reads zero bytes and zero frames throughout.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    loop = loop_for(brain, clock)

    assert loop.open_mics() == 0, "nothing is open yet"

    session = pi_socket()
    try:
        # NOT ONE BYTE, and not one frame either -- this is `/health` at
        # 01:17:42Z on the build that shipped: armed 1, open 1, bytes 0.
        snap = session.ingest.snapshot()
        assert snap["bytes"] == 0 and snap["frames"] == 0

        assert loop.open_mics() == 1, "an open microphone, before its first byte"
        assert snap["mic"] is True
        clock.advance(1_000)
        assert loop.hold() is None
        row = await loop.tick()
        assert brain.calls == 1 and row is not None

        # SEEN TO FAIL: the shipped predicate, run against this same socket.
        assert sum(1 for c in INGEST._open if c.bytes_) == 0, (
            "the byte test reads zero here, which is why the loop never fired")

        # AND IT IS STILL A MICROPHONE ONCE AUDIO ARRIVES: the new rule is
        # wider than the old one, never narrower.
        await session.on_binary(b"\x00" * 640)
        assert loop.open_mics() == 1
    finally:
        INGEST.close(session.ingest)
    assert loop.open_mics() == 0


@pytest.mark.asyncio
async def test_a_per_reply_socket_with_no_bytes_is_still_not_a_voice_session():
    """**THE ORIGINAL BUG STAYS FIXED.** The Pi opens one socket per reply
    (contract 2.3) and those carry no microphone audio. They must not warm.

    Driven through the production path: the frame is the one
    `CortexTtsSession._ensure_open` sends in the same block as its connect,
    and it is refused here (no run watcher in this session, so
    `tts_unavailable`) -- which is the point of putting `note_tts` ABOVE the
    refusal. A socket that asked to speak is a reply socket whether or not
    this brain let it.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    loop = loop_for(brain, clock)
    clock.advance(1_000)

    reply = pi_socket()
    try:
        # Before its first payload it is indistinguishable from a microphone,
        # and this test asserts that rather than hiding it: it is one loopback
        # RTT wide, and a reply socket is open because a reply is happening.
        assert loop.open_mics() == 1

        await reply.on_tts({"type": "tts", "driven": True})
        assert any(f.get("type") == "error" for f in reply.sent), (
            "the request was refused, and it still named the socket's role")

        assert reply.ingest.snapshot()["bytes"] == 0
        assert reply.ingest.snapshot()["tts_requests"] == 1
        assert reply.ingest.snapshot()["mic"] is False
        #: **THE READING STAYS 0 AND NO LONGER GATES ANYTHING** (task 143 item
        #: 4). The `bytes_` distinction this test exists for is unchanged and is
        #: still asserted; what changed is that `hold()` does not consult it, so
        #: a reply socket neither warms nor holds -- the loop warms on its
        #: interval regardless, which the next two lines drive.
        assert loop.open_mics() == 0
        assert loop.hold() is None
        assert await loop.tick() is not None
        assert brain.calls == 1

        # POSITIVE for the READING, so the 0 above is not vacuous: a microphone
        # beside the reply socket reads 1 on the same registry.
        mic = open_mic(bytes_=0)
        assert loop.open_mics() == 1
        clock.advance(1_000)
        assert loop.hold() is None
        assert await loop.tick() is not None
        assert brain.calls == 2
        INGEST.close(mic)
    finally:
        INGEST.close(reply.ingest)


@pytest.mark.asyncio
async def test_the_seventy_minute_window_that_ordered_this_warms():
    """**THE SEQUENCE, WALKED.** Not a predicate called with a hand-built
    registry: a fresh process, a socket opened, no audio ever, and the clock
    advanced tick by tick through the 70 minutes of 2026-09-18T23:29:37Z ->
    2026-09-19T00:39:45Z that ended in a 2,813 ms first call.

    Five mutants of the shipped build were all caught by the per-guard tests
    above, and none of them walked this. The fault was never in one guard: it
    was in the composition, where a guard correct in isolation read a counter
    that is structurally zero at the START of a session and therefore for the
    whole of the window the loop exists to cover. CLAUDE.md's rule about
    tests that share a harness is the same rule -- a state a component only
    observes is driven from outside it.

    The negative is the shipped predicate, run over the identical sequence.
    """
    QUIET_S_TOTAL = 70 * 60  # 23:29:37Z -> 00:39:45Z, the night's own window

    # -- the real loop, ticked for the real duration -----------------------
    INGEST.clear()
    clock = FakeClock()
    brain = FakeBrain(clock)
    loop = loop_for(brain, clock)
    session = pi_socket()
    try:
        for _ in range(int(QUIET_S_TOTAL / loop.tick_s)):
            clock.advance(loop.tick_s)
            await loop.tick()
        assert session.ingest.snapshot()["bytes"] == 0, "nobody spoke, all night"
    finally:
        INGEST.close(session.ingest)

    assert loop.ticks == QUIET_S_TOTAL / loop.tick_s == 840
    #: **THE INTERVAL IS THE ONLY THING THAT EVER HELD**, asserted as the WHOLE
    #: dict rather than as the absence of one key: the struck `HELD_NO_VOICE`
    #: cannot come back under another spelling without reding this line, which
    #: an `x not in held` could not say. 840 ticks, 35 of them due (`loop_for`
    #: pins the night's own 120 s; the default is 60 s since BRIEF 665).
    assert loop.held == {HELD_INTERVAL: 840 - 35}, loop.held
    assert loop.warms == QUIET_S_TOTAL / loop.period_s == 35, (
        "70 minutes at one warm per 120 s")
    assert brain.calls == 35

    # -- THE SAME 70 MINUTES WITH THE WORST VERSION OF THE OLD PREDICATE
    # INSTALLED (task 143 item 4). This half used to be the SEEN-TO-FAIL arm:
    # the shipped byte-counting `open_mics` held all 840 ticks and warmed 0
    # times. It is kept, inverted, as the proof that the guard is gone: the
    # predicate is still wrong in exactly the old way, and it no longer costs
    # a single warm, because `hold()` does not read it.
    INGEST.clear()
    clock = FakeClock()
    brain = FakeBrain(clock)
    was = loop_for(brain, clock)
    was.open_mics = lambda: sum(  # type: ignore[method-assign]
        1 for c in INGEST._open if c.bytes_)
    session = pi_socket()
    try:
        for _ in range(int(QUIET_S_TOTAL / was.tick_s)):
            clock.advance(was.tick_s)
            await was.tick()
        assert was.open_mics() == 0, "the old predicate still reads zero here"
    finally:
        INGEST.close(session.ingest)

    assert was.warms == 35, (
        "the struck predicate still gates the loop; the guard is not gone")
    assert was.held == {HELD_INTERVAL: 840 - 35}, was.held


# =====================================================================
# 2. no warm with a run in flight
# =====================================================================


@pytest.mark.asyncio
async def test_no_warm_with_a_run_in_flight():
    """Active and queued both count, and an unreadable engine counts as busy.

    This is the guard that makes the "it cannot delay a turn" argument start
    from something other than priority: the request is not issued at all while
    a run is live.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    open_mic()
    loop = loop_for(brain, clock)
    clock.advance(1_000)

    # NEGATIVE: a run is active.
    brain.engine.active["robot"] = "run-1"
    assert loop.runs_in_flight() == 1
    assert loop.hold() == HELD_RUN_IN_FLIGHT
    assert await loop.tick() is None
    assert brain.calls == 0

    # NEGATIVE: the active run is gone but its successor is queued behind it.
    brain.engine.active["robot"] = None
    brain.engine.queued["robot"] = "run-2"
    assert loop.runs_in_flight() == 1
    assert loop.hold() == HELD_RUN_IN_FLIGHT
    assert await loop.tick() is None

    # BRIEF 665: a run on ANOTHER session does NOT hold the warm of his
    # prefix (the inner voice's burst is what evicted it); his own does.
    brain.engine.queued["robot"] = None
    brain.config.session_id = "robot"
    brain.engine.active["probe-session"] = "run-3"
    assert loop.hold() is None
    brain.engine.active["robot"] = "run-4"
    assert loop.hold() == HELD_RUN_IN_FLIGHT
    assert await loop.tick() is None
    brain.engine.active["robot"] = None

    # NEGATIVE: the registry raised. The guard fails CLOSED.
    brain.engine.active.clear()
    brain.engine.raises = True
    assert loop.runs_in_flight() == 1
    assert loop.hold() == HELD_RUN_IN_FLIGHT
    assert await loop.tick() is None
    assert brain.calls == 0

    # POSITIVE: nothing active, nothing queued, the registry answers.
    brain.engine.raises = False
    brain.engine.active = {"robot": None, "probe-session": None}
    brain.engine.queued = {"robot": None}
    assert loop.runs_in_flight() == 0
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 1
    assert loop.held[HELD_RUN_IN_FLIGHT] == 4


def test_the_engine_still_exposes_the_two_methods_the_guard_reads():
    """`FakeEngine` stands for `RunEngine`; this is what stops it standing for
    a `RunEngine` that no longer has these names.

    The reader-with-no-writer fault, pointed at methods instead of row keys: a
    renamed `active_run_id` would make `runs_in_flight` raise, the guard fail
    closed, and the loop silently never warm again.
    """
    for name in ("sessions", "active_run_id", "queued_run_id"):
        assert callable(getattr(RunEngine, name)), name
        assert callable(getattr(FakeEngine, name)), name


# =====================================================================
# 3. the interval
# =====================================================================


@pytest.mark.asyncio
async def test_it_does_not_fire_early_and_not_within_n_s_of_another_warm():
    """The one number does both jobs the brief asks of it.

    Part I: the gain was intact at 101 s and gone by 757 s (n=2 pairs, one
    box, one prefix), so 120 s is the default and the test drives the boundary
    rather than a round number inside it.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    open_mic()
    loop = loop_for(brain, clock, period_s=120.0)

    # NEGATIVE: a fresh loop does not fire on its first tick.
    assert loop.hold() == HELD_INTERVAL
    assert await loop.tick() is None

    # NEGATIVE: one second short of the interval.
    clock.advance(119.0)
    assert loop.hold() == HELD_INTERVAL
    assert await loop.tick() is None
    assert brain.calls == 0

    # POSITIVE: the interval is up.
    clock.advance(1.0)
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 1

    # NEGATIVE: and the clock restarts from that warm.
    clock.advance(119.0)
    assert loop.hold() == HELD_INTERVAL
    assert await loop.tick() is None
    assert brain.calls == 1

    # THE SECOND HALF: A WARM OF ANY KIND RESETS IT. The fold's re-warm, the
    # 04:00 rebuild and a tools realign all stamp `_warm_last_at` because all
    # of them are `Brain.warm_prefix`; the loop must not pile onto one.
    clock.advance(1.0)               # the loop would be due here
    brain._warm_last_at = clock()    # ... but something else just warmed
    assert loop.hold() == HELD_INTERVAL
    assert await loop.tick() is None
    assert brain.calls == 1

    clock.advance(120.0)
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert brain.calls == 2


@pytest.mark.asyncio
async def test_a_failed_warm_still_holds_the_interval():
    """A warm that raised has still been sent. The gap is about the engine, not
    about success, so a broken tier cannot be hammered every tick."""
    clock = FakeClock()
    brain = FakeBrain(clock)
    open_mic()
    loop = loop_for(brain, clock, period_s=120.0)
    clock.advance(120.0)

    brain.raise_on_warm = RuntimeError("tier a is down")
    assert await loop.tick() is None
    assert brain.calls == 1
    assert loop.errors == 1

    brain.raise_on_warm = None
    clock.advance(119.0)
    assert loop.hold() == HELD_INTERVAL
    assert await loop.tick() is None
    assert brain.calls == 1


def test_the_period_is_env_tunable_and_zero_turns_the_loop_off():
    assert Config.from_env({}).prefix_warm_period_s == PREFIX_WARM_PERIOD_S == 60.0
    assert Config.from_env(
        {"BRAIN_PREFIX_WARM_PERIOD_S": "45"}).prefix_warm_period_s == 45.0
    assert Config.from_env(
        {"BRAIN_PREFIX_WARM_PERIOD_S": "0"}).prefix_warm_period_s == 0.0

    clock = FakeClock()
    brain = FakeBrain(clock)
    open_mic()
    off = loop_for(brain, clock, period_s=0.0)
    clock.advance(10_000)
    assert off.hold() == HELD_OFF
    # A loop that can never fire is never started, so `/health` can tell
    # "off" from "never due".
    assert off.start() is None
    assert asyncio.run(off.tick()) is None
    assert brain.calls == 0


# =====================================================================
# 4. the counters land on the row
# =====================================================================


class Counters:
    """`(queries_total, hits_total)` as the engine's `/metrics` publishes them,
    handed out one reading per call."""

    def __init__(self, *readings: tuple[float, float] | None) -> None:
        self.readings = list(readings)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.readings.pop(0) if self.readings else None


@pytest.mark.asyncio
async def test_the_uncached_count_and_the_terminal_usage_land_on_the_row():
    """`uncached = queries_delta - hits_delta`, read from the engine.

    `bench/46/gx10-1/sweep.py`'s own method, and the reason the periodic warm
    is also a probe: a warm COMPLETES, so its terminal `prompt_tokens` and
    `cached_tokens` are both available, unlike the aborted first call of
    2026-09-19T00:39:45Z from which the eviction could only be inferred.

    The numbers below are that night's: 16,300 prompt tokens of which 14,400
    were the seal, so 1,900 hits and 14,400 uncached is the shape of a fully
    evicted prefix.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    open_mic()
    counters = Counters((1_000.0, 500.0), (1_000.0 + PROMPT_TOKENS, 500.0 + 1_900.0))
    loop = loop_for(brain, clock, counters=counters)
    clock.advance(120.0)

    row = await loop.tick()
    assert row is not None
    # the probe
    assert row[WARM_CACHE_QUERIES] == PROMPT_TOKENS
    assert row[WARM_CACHE_HITS] == 1_900
    assert row[WARM_UNCACHED] == PROMPT_TOKENS - 1_900 == 14_400
    # the window was this call's alone: queries_delta == its own prompt_tokens
    assert row[WARM_UNCACHED_CLEAN] is True
    # the terminal usage, which an aborted call does not have
    assert row["prompt_tokens"] == PROMPT_TOKENS
    assert row["cached_tokens"] == CACHED_TOKENS
    assert row[WARM_PERIODIC] is True
    assert counters.calls == 2

    # and `/health` carries the same reading
    snap = loop.snapshot()
    assert snap["warms"] == 1
    assert snap["last"][WARM_UNCACHED] == 14_400
    assert snap["period_s"] == 120.0


@pytest.mark.asyncio
async def test_a_shared_window_is_flagged_not_dropped_and_a_dead_probe_is_absent():
    """Two negatives the row must be able to say.

    `uncached_clean: false` -- another consumer's request landed between the
    two scrapes, so the delta is not this call's. `appraiser` alone ran 156
    calls in a day against a different prefix on this engine, so this is the
    normal case and not the exotic one.

    No `uncached` key at all -- the scrape failed. Absent, never 0: a zero is
    a reading and this is not one, the same rule `mic_ingest`'s `null` follows.
    """
    clock = FakeClock()
    brain = FakeBrain(clock)
    open_mic()

    dirty = Counters((0.0, 0.0), (float(PROMPT_TOKENS + 4_000), 2_000.0))
    loop = loop_for(brain, clock, counters=dirty)
    clock.advance(120.0)
    row = await loop.tick()
    assert row[WARM_UNCACHED] == PROMPT_TOKENS + 4_000 - 2_000
    assert row[WARM_UNCACHED_CLEAN] is False

    blind = Counters(None, None)
    loop2 = loop_for(brain, clock, counters=blind)
    clock.advance(120.0)
    row2 = await loop2.tick()
    assert WARM_UNCACHED not in row2
    assert WARM_CACHE_QUERIES not in row2
    assert WARM_CACHE_HITS not in row2
    # the warm itself still happened and still carries its usage
    assert row2["prompt_tokens"] == PROMPT_TOKENS
    assert row2[WARM_PERIODIC] is True


def test_the_metrics_reader_parses_the_two_counters_and_nothing_near_them():
    """The scrape, against the page vLLM actually serves.

    `vllm:gpu_prefix_cache_queries_total` is a DIFFERENT metric some builds
    publish beside these two; a `startswith` match that swallowed it would
    report another pool's numbers. The parse is exact on the name.
    """
    import brain.context.align as align

    page = "\n".join([
        "# HELP vllm:prefix_cache_queries_total Prefix cache queries.",
        "# TYPE vllm:prefix_cache_queries_total counter",
        "vllm:gpu_prefix_cache_queries_total 999999.0",
        "vllm:gpu_prefix_cache_hits_total 888888.0",
        "vllm:prefix_cache_queries_total 123456.0",
        "vllm:prefix_cache_hits_total 100000.0",
        "vllm:num_requests_running 0.0",
        "",
    ])

    class Response:
        text = page

        def raise_for_status(self):
            return None

    class Client:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url):
            assert url.endswith("/metrics"), url
            Client.url = url
            return Response()

    import httpx

    original = httpx.Client
    httpx.Client = Client
    try:
        assert align.prefix_cache_totals("http://127.0.0.1:18300/v1") == (
            123456.0, 100000.0)
        assert Client.url == "http://127.0.0.1:18300/metrics"
    finally:
        httpx.Client = original


# =====================================================================
# the writer behind the reader: `Brain.warm_prefix` stamps the interval
# =====================================================================


@pytest.mark.asyncio
async def test_the_real_warm_stamps_the_field_the_interval_guard_reads():
    """`PeriodicWarm.hold` reads `Brain._warm_last_at`. This is its writer.

    Without this test the guard is a reader with no writer -- the fault
    `row_keys.py` exists for, and the one that passed silently for days five
    times in one week. The real `Brain.warm_prefix` runs here against the
    stubbed gateway `tests/test_prefix_warm.py` already uses.
    """
    from brain.app import Brain
    from brain.context import ContextAssembler
    from brain.gateway import UsageDelta

    class Gateway:
        def stream_turn(self, req):
            return self._run()

        async def _run(self):
            yield UsageDelta(prompt_tokens=PROMPT_TOKENS,
                             cached_tokens=CACHED_TOKENS, completion_tokens=3)

    brain = Brain(Config(prompts_root=str(REPO / "prompts"),
                         tier_a_url=OFFLINE_TIER_A))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = Gateway()

    assert brain._warm_last_at is None
    row = await brain.warm_prefix()
    assert row["ok"] is True
    assert brain._warm_last_at is not None

    # and a periodic loop reads exactly that field for its interval
    clock = FakeClock(at=brain._warm_last_at)
    loop = PeriodicWarm(brain, period_s=120.0, clock=clock)
    open_mic()
    brain.engine = FakeEngine()
    assert loop.hold() == HELD_INTERVAL
    # Past the boundary, never ON it: this clock starts at the REAL
    # `time.monotonic()`, and `(a + 120.0) - a` is one ulp short of 120.0 for
    # about a quarter of the values in [904, 1024) (the sum crosses 1024), so
    # an exact 120.0 read "within the interval" on a process whose clock sat
    # there (task 118's receipt; reproduced by pinning the clock at 957.939).
    clock.advance(120.0 + 1e-6)
    assert loop.hold() is None
