"""**`_run_queue` distinguishes the clause's cancellation from its own.**

TASK 91. The serial clause loop (`gateway_voice/session.py`, `_run_queue`)
awaits each clause task inside a `contextlib.suppress(asyncio.CancelledError)`.
That suppress is for THE CLAUSE -- `tts_cancel` cancels `self._current` and the
loop must go on serving, which is every barge-in the robot has ever taken. But
a `CancelledError` delivered to `_run_queue`'s OWN task while it sits in that
await was swallowed by the same statement, so the loop returned to
`await self._queue.get()` and lived on: a worker cancelled from anywhere other
than `aclose` (which queues the `None` sentinel first) was a task that could
not be killed. It wedged a whole-tree run for eight minutes; task 84 Part B
found it and left it, because editing the hunk would have broken the
byte-identity its archive-diff receipt existed to certify.

It survived a year of the offline suite because a bare `VoiceConfig()` used to
default `clause_lookahead` to 1, so every helper in the tree drove task 71's
producer/sender pipeline and **nothing offline ever spawned `_run_queue`**.
That field is gone, so these helpers drive the serial loop -- and `Reply`
asserts the worker task exists rather than assuming it, because the fixture
that hid the defect looked exactly like one that exercised it.

THE THREE ARE SEQUENCE TESTS in CLAUDE.md's sense: a test per predicate cannot
see a fault in their composition, which is how this survived. Each drives a
state ORDER through the production entry points (`on_json`'s `tts` and
`tts_cancel` frames, and `aclose`) against the REAL `_run_queue` task -- never
a stand-in loop -- and asserts on what the loop did next.

  (a) the worker cancelled while awaiting a clause DIES, and serves nothing
      more.  Before the fix this hangs, which is the defect itself, so the
      wait is BOUNDED and the timeout is read as the failure.
  (b) a clause cancelled by `tts_cancel` while the worker is healthy leaves
      the worker alive and serving the next clause.  The regression guard: a
      fix that re-raised on every cancel would pass (a) and break every barge.
  (c) the composition -- (b)'s clause cancel, then the next clause served to
      the end, then `aclose`'s `None` sentinel still ending the worker without
      cancelling it.

Offline, with fakes: no engine, no TTS endpoint, no Pi.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import shape_text

asyncio_test = pytest.mark.asyncio

RATE = 24000
MS_PER_CHAR = 60.0
#: One 20 ms frame at `RATE`, in bytes -- `_send_frames`' own arithmetic.
FRAME_BYTES = RATE * 2 * 20 // 1000

DELTA_ONE = "One two three four five. "
DELTA_TWO = "Six seven eight nine ten."
CLAUSE_ONE = shape_text("One two three four five.")
CLAUSE_TWO = shape_text("Six seven eight nine ten.")

#: How long a fixed loop is given to die after its own cancellation. The fix
#: needs one tick; this is three orders of magnitude of slack, so a timeout
#: here is a wedge and not a slow box. `alive_because` prints the difference.
DEATH_BOUND_S = 2.0


class Sink:
    """The socket, with a gate that holds a clause in flight.

    `hold_after` stops the socket dead once that many bytes have been taken --
    the stalled Pi -- which is what keeps `_run_queue` parked in
    `await self._current` while a test cancels something.
    """

    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.total = 0
        self.hold_after: int | None = None
        self.gate = asyncio.Event()

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        if self.hold_after is not None and self.total >= self.hold_after:
            await self.gate.wait()
        self.total += len(data)

    def release(self) -> None:
        self.gate.set()

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]


class Reply:
    """A `VoiceSession` on the Pi's **v1 per-reply socket**, worker and all.

    v1 and not the driven shape on purpose. `_cancel_tts` sets `_driven_done`
    on a DRIVEN socket -- a barge detaches that socket from its run and the
    next reply arrives on a fresh `{"driven": true}` attachment -- so on the
    driven path "the worker is still serving after a barge" cannot be shown
    with one more delta; it needs a second attachment, and the second
    attachment would re-enter `_start_worker` and blur which worker answered.
    The v1 socket takes `tts` frames straight through `_enqueue`, which has no
    such flag, so one session, one worker and two clauses across the cancel is
    the whole sequence.
    """

    def __init__(self, *, session_id: str = "reachy", run_id: str = "r91cancel") -> None:
        self.sink = Sink()
        self.tts = StubTtsEngine(sample_rate=RATE, ms_per_char=MS_PER_CHAR)
        self.rows: list[dict] = []
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=VoiceConfig(),
            stt_engine=StubSttEngine(),
            tts_engine=self.tts,
            ledger=self.rows.append,
            session_id=session_id,
            trace=False,
        )
        self.session._turn_run_id = run_id

    @property
    def texts(self) -> list[str]:
        return [text for text, _ in self.tts.requests]

    async def deliver(self, *deltas: str) -> None:
        """One `tts` frame per delta, through `on_json` -- the production
        entry point the Pi uses, not `_enqueue` reached behind its back."""
        for text in deltas:
            await self.session.on_json(
                {"type": "tts", "text": text, "flush": True}
            )

    def worker(self) -> asyncio.Task:
        """**The pre-flight, not an assumption.** Task 84 B's rule: the helper
        asserts the serial loop is actually running, because the fixture that
        hid this defect was one that silently never spawned it."""
        task = self.session._worker
        assert task is not None, (
            "no `_worker` task: this helper is not driving `_run_queue` at "
            "all, which is exactly the fixture trap that hid task 91 for a "
            "year. Nothing below measures the serial loop."
        )
        assert task.get_name() == "voice:tts", task.get_name()
        return task

    async def clause_in_flight(self) -> asyncio.Task:
        """Wait until a clause task is running and its first frames are out."""
        await until(
            lambda: (self.session._current is not None
                     and not self.session._current.done()
                     and self.sink.total > 0),
            what=lambda: (
                "no clause ever reached the socket: "
                f"current={self.session._current!r} bytes={self.sink.total} "
                f"requests={self.texts}"
            ),
        )
        current = self.session._current
        assert current is not None
        return current

    def alive_because(self, worker: asyncio.Task) -> str:
        """Why a still-running worker is WEDGED and not merely slow.

        A slow loop is one still inside its await; a swallowed cancellation is
        a loop that came out the other side, cleared `_current`, and parked on
        `queue.get()` again. The second is what this prints.
        """
        return (
            f"worker.done()={worker.done()} "
            f"cancelling()={worker.cancelling()} "
            f"_current={self.session._current!r} "
            f"queue_empty={self.session._queue.empty()} "
            f"pending={self.session._speech_pending()} "
            f"requests={self.texts} bytes={self.sink.total}"
        )

    async def close(self) -> None:
        self.sink.release()
        await self.session.aclose()


async def until(predicate, timeout_s: float = 5.0, what="") -> None:
    for _ in range(int(timeout_s * 1000)):
        if predicate():
            return
        await asyncio.sleep(0.001)
    text = what() if callable(what) else what
    raise AssertionError(text or "the condition never became true")


async def settle(seconds: float = 0.3) -> None:
    """Task 67's settle: "nothing more happened" is a measurement only if
    something more had the time to."""
    await asyncio.sleep(seconds)


async def wait_for_death(worker: asyncio.Task, bound_s: float = DEATH_BOUND_S) -> None:
    """**Bounded**, because the unfixed loop does not end and a test that
    awaited it would be the eight-minute wedge itself. The timeout is not an
    error here; it is the reading the caller then asserts on."""
    await asyncio.wait({worker}, timeout=bound_s)


@pytest.fixture(autouse=True)
def _clean_registries():
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    ANCHORS.clear()
    PLAYBACK.clear()


@asyncio_test
async def test_the_worker_cancelled_while_awaiting_a_clause_dies_and_serves_no_more():
    """**(a) A `_worker` cancelled from outside is a task that can be killed.**

    The sequence: a clause is in flight on a stalled socket, so `_run_queue`
    is parked in `await self._current`; the worker's own task is cancelled
    bare, the way `aclose`'s `_tasks` sweep and its `wait_for` timeout do it
    and the way any future task group would; and then MORE TEXT ARRIVES.

    Three things are asserted, and the third is the one that names the defect:
    the worker ends, the clause it was awaiting is cancelled with it, and the
    text delivered afterwards is never synthesised -- because a dead worker
    serves nothing, and `_enqueue` does not respawn one (it guards on
    `_worker is None`, and a finished task is not `None`).

    BEFORE THE FIX the `contextlib.suppress` ate the worker's own cancellation,
    the loop returned to `queue.get()`, and this test read `worker.done()`
    False after the bound with `_current` cleared and the queue parked -- and
    then watched the "dead" worker synthesise clause two.
    """
    reply = Reply()
    reply.sink.hold_after = FRAME_BYTES
    try:
        await reply.deliver(DELTA_ONE)
        worker = reply.worker()
        clause = await reply.clause_in_flight()
        assert not worker.done(), "the worker was already over before the cancel"

        worker.cancel()
        await wait_for_death(worker)

        assert worker.done(), (
            "the worker survived its own cancellation: it is not slow, it is "
            "past the await and parked on the queue again -- "
            + reply.alive_because(worker)
        )
        assert worker.cancelled(), (
            "the worker ended, but not as a cancellation: "
            f"exception={worker.exception()!r}"
        )
        assert clause.done(), (
            "the worker died and left its clause task running: " + repr(clause)
        )

        # A dead worker serves nothing more. `_enqueue` will not spawn a second
        # one (`_worker is None` is its guard, and this one is merely finished),
        # so the text queues and stays there.
        before = list(reply.texts)
        await reply.deliver(DELTA_TWO)
        await settle()
        assert reply.texts == before, (
            "a cancelled worker went on serving the queue, which is the whole "
            f"defect: {reply.texts} against {before}"
        )
    finally:
        await reply.close()


@asyncio_test
async def test_a_clause_cancelled_by_tts_cancel_leaves_the_worker_serving_the_next():
    """**(b) The regression guard: a barge must not kill the speaker.**

    `tts_cancel` cancels `self._current` and nothing else, and the loop has to
    absorb that exactly as it always has -- otherwise every barge-in on the
    robot ends the socket's ability to speak, and the next reply is silent.

    The sequence is the barge: clause one in flight, the Pi's `tts_cancel`
    frame through `on_json` (the production entry point, not `_cancel_tts`
    reached behind its back), the socket reading again, then the next reply's
    text, and the assertion is that THE SAME worker task synthesised it.
    """
    reply = Reply()
    reply.sink.hold_after = FRAME_BYTES
    try:
        await reply.deliver(DELTA_ONE)
        worker = reply.worker()
        clause = await reply.clause_in_flight()

        await reply.session.on_json({"type": "tts_cancel"})
        reply.sink.release()
        await until(lambda: clause.done(),
                    what="the cancelled clause task never ended")
        # The clause is over and the worker is not: `_run_queue` swallowed the
        # clause's cancellation, which is what the suppress is FOR.
        await settle(0.1)
        assert not worker.done(), (
            "the worker died on a clause cancellation -- every barge-in would "
            "leave the socket mute: " + reply.alive_because(worker)
        )

        # And it is not merely alive, it is serving: the next reply's clause
        # goes out on the same task.
        await reply.deliver(DELTA_TWO)
        await until(lambda: not reply.session._speech_pending(), timeout_s=20.0,
                    what=lambda: ("the next clause was never spoken: "
                                  + reply.alive_because(worker)))
        assert CLAUSE_TWO in reply.texts, reply.texts
        assert reply.session._worker is worker, (
            "a SECOND worker served the next clause; the first was replaced, "
            "not kept"
        )
        assert not worker.done(), reply.alive_because(worker)
    finally:
        await reply.close()


@asyncio_test
async def test_the_barge_then_the_sentinel_still_ends_the_worker_without_cancelling_it():
    """**(c) The composition, which is the only place this fault lives.**

    Each of (a) and (b) is one predicate. The state order that the robot
    actually runs is both of them and then the close, and a loop that gets the
    two cancels right one at a time can still get their sequence wrong, so
    this drives all three through one session and one worker:

      1. clause one in flight, `tts_cancel` -- the clause dies, the loop does
         not (the suppress doing its job);
      2. clause two delivered and spoken to the end -- the loop is not merely
         alive after step 1, its bookkeeping (`_current` cleared,
         `_maybe_finish_turn` run) is intact enough to finish a reply;
      3. `aclose` -- which queues the `None` sentinel BEFORE anything cancels
         anything, so the worker must end by RETURNING, not by being
         cancelled, and `aclose` must not block on it.

    Step 3's assertion is `not worker.cancelled()`. That is the one a fix which
    re-raises unconditionally cannot pass: under such a fix the worker is
    already dead at step 1 and `cancelled()` is True at step 3.
    """
    reply = Reply()
    reply.sink.hold_after = FRAME_BYTES
    closed = False
    try:
        # 1. the barge
        await reply.deliver(DELTA_ONE)
        worker = reply.worker()
        clause = await reply.clause_in_flight()
        await reply.session.on_json({"type": "tts_cancel"})
        reply.sink.release()
        await until(lambda: clause.done(), what="the barged clause never ended")
        assert "audio.cancelled" in reply.sink.kinds(), reply.sink.kinds()

        # 2. the next reply, spoken to the end on the same worker
        await reply.deliver(DELTA_TWO)
        await until(lambda: not reply.session._speech_pending(), timeout_s=20.0,
                    what=lambda: ("the reply after the barge never drained: "
                                  + reply.alive_because(worker)))
        assert reply.texts == [CLAUSE_ONE, CLAUSE_TWO], reply.texts
        assert reply.session._worker is worker
        assert not worker.done(), reply.alive_because(worker)

        # 3. the close, by the sentinel
        await asyncio.wait_for(reply.session.aclose(), timeout=DEATH_BOUND_S)
        closed = True
        assert worker.done(), (
            "`aclose` returned with its worker still running: "
            + reply.alive_because(worker)
        )
        assert not worker.cancelled(), (
            "the worker was CANCELLED out of `aclose` instead of returning on "
            "the `None` sentinel; the sentinel path is what keeps a close from "
            "cutting a clause that was about to finish"
        )
        assert worker.exception() is None, repr(worker.exception())
        assert not reply.session._speech_pending()
    finally:
        reply.sink.release()
        if not closed:
            await reply.session.aclose()


@asyncio_test
async def test_the_worker_cancelled_while_parked_on_the_queue_ends_as_it_always_did():
    """**The task file's A.2 (3): the other place the cancel can land.**

    `_run_queue` spends almost all of its life suspended in
    `await self._queue.get()`, not in a clause, so the common cancellation is
    the one that arrives there -- and it has always worked, because nothing
    has ever caught it. The fix must not change that, and the reading is the
    one the two arms above share: the worker ends, and it ends CANCELLED.

    It is here because it is the arm a careless fix widens: a `try/except`
    reaching one statement further up, or a `suppress` around the loop body
    instead of around the await, makes the worker unkillable at the state it
    is in for 99 % of a conversation and the two tests above would both still
    pass.
    """
    reply = Reply()
    try:
        await reply.deliver(DELTA_ONE)
        worker = reply.worker()
        await until(lambda: not reply.session._speech_pending(),
                    what=lambda: "the first clause never drained: "
                                 + reply.alive_because(worker))
        # Parked: nothing in flight and nothing queued.
        assert reply.session._current is None
        assert reply.session._queue.empty()
        assert not worker.done()

        worker.cancel()
        await wait_for_death(worker)
        assert worker.done(), (
            "the worker survived a cancellation taken at `queue.get()`, where "
            "it spends almost all of its life: " + reply.alive_because(worker)
        )
        assert worker.cancelled(), repr(worker.exception())
    finally:
        await reply.close()
