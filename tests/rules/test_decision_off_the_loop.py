"""TASK 166: the decision call comes off the brain's event loop, with a TOTAL budget.

**THE FAULT.** `brain/src/brain/decision/client.py` was synchronous `urllib`
called from two consumers that both run on the loop — `social/moment.py:2198`
is `decided = self.tick()` inside `async def _run`, and `social/bid.py:432`
calls `decider.verdict(...)` under it — so every decision call stalled the loop
that carries a turn in flight, the voice gateway and every HTTP route. And the
250 ms was PER SOCKET OPERATION, not total: urllib hands `timeout=` to the
connection, so connect got its own and each read got its own, and **a peer that
accepts and then dribbles bytes was bounded by nothing at all**. Found by gx10-1
while preparing Ryan's key (decision 64), verified at the lines on gx10-2.

**WHAT THIS FILE ASSERTS, AND THE ONE THAT IS THE ACCEPTANCE LINE.** The
loop-side wait is bounded by the budget against a peer that is deliberately
unbounded. Everything else here supports that: the abandoned worker is counted
and never joined (joining it would put the loop back inside the read it just
escaped), the loop keeps ticking across a slow call, the sync caller defers
instead of blocking, and no production path calls the blocking primitive.

**THE FAKE PEERS ARE REAL SOCKETS.** A monkeypatched opener would exercise every
branch and never the thing that fails in the field, which is the socket — task
50's dry run with a 32x32 PNG standing in for a video payload is what that
costs. Allowlisted in `tests/conftest.py` with its reason; `127.0.0.1` on an
ephemeral port, never `0.0.0.0`.
"""

from __future__ import annotations

import ast
import asyncio
import json
import pathlib
import socket
import threading
import time

import pytest
from brain.decision.client import (
    REASON_DEFERRED,
    REASON_TIMEOUT,
    DecisionClient,
)
from brain.decision.questions import RESPONSE, WORTH
from brain.row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")

#: Short, because every arm below waits on it at least once and the quantity
#: under test is a RATIO (the loop-side wait against the budget), not a
#: duration. The client's live value is 250 ms and is asserted unchanged by
#: `test_the_live_budget_is_still_the_one_results_157_sized`.
BUDGET_S = 0.05
#: The scheduling slack a loop-side bound is allowed beyond its own deadline.
#: `asyncio.wait_for` fires on the loop's next pass, so the bound is the budget
#: plus one pass, not the budget exactly -- asserting equality would be a flake
#: generator and asserting "under a second" would measure nothing.
SLACK_S = 0.25


class _Peer:
    """A real listening socket with a chosen pathology.

    `mode="dribble"` accepts, sends one header byte every 20 ms and never
    finishes -- which is the case urllib's per-operation timeout cannot bound,
    because every byte resets it. `mode="slow"` answers correctly after
    `delay_s`. `mode="silent"` accepts and sends nothing.
    """

    def __init__(self, mode: str, *, delay_s: float = 0.0,
                 answer: str | None = None) -> None:
        self.mode, self.delay_s = mode, delay_s
        #: Which option gets the probability mass. Default is the first one
        #: sent; a test that needs the engine's answer to DISAGREE with the
        #: live verdict names its own (see the production-collects arm).
        self.answer = answer
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.accepted = 0
        #: Set once the peer has ACCEPTED, read the whole request and sent its
        #: first reply byte -- i.e. the worker is now inside the read. The
        #: dribble arms start their budget on this event, never on the wall
        #: clock (see `_dribble_client`).
        self.reading = threading.Event()
        #: Requests this peer could not parse. Asserted 0 by every arm that
        #: depends on the answer, so a partial read can never again pass as a
        #: decision (the 2026-10-14 orders failure).
        self.unparsed = 0
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)

    @property
    def url(self) -> str:
        host, port = self.sock.getsockname()[:2]
        return f"http://{host}:{port}"

    def _body(self, request: bytes = b"") -> bytes:
        """The answer to THE QUESTION THAT WAS ASKED, parsed from the request.

        The first version hardcoded `WORTH.kind` and so answered a different
        question than a `RESPONSE` call had sent — which `_probabilities`
        correctly refuses (the option set must be exactly the one sent), so the
        arm read a fallback and blamed the deferral. A fake peer that cannot
        answer both questions is a fake peer that tests one of them.
        """
        #: **AN UNPARSED REQUEST ANSWERS NOTHING.** The first version fell
        #: back to `WORTH`'s first option, which is a valid-looking answer to
        #: a question that may not have been asked -- and in the response
        #: question that option maps to the same verdict the live path
        #: produces, so a lost request read as a collected answer. Now the
        #: parse failure becomes a 400 the client counts as `http`, which no
        #: arm here can mistake for a decision.
        try:
            asked = json.loads(request.split(b"\r\n\r\n", 1)[1].decode())
            (kind, spec), = asked["questions"].items()
            options = tuple(spec["criteria"])
        except Exception:  # noqa: BLE001 - loud, not plausible
            self.unparsed += 1
            return (b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n"
                    b"Connection: close\r\n\r\n")
        want = self.answer if self.answer in options else options[0]
        payload = {"answers": {kind: {"probabilities": {
            opt: (1.0 if opt == want else 0.0) for opt in options}}}}
        raw = json.dumps(payload).encode()
        return (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                b"Content-Length: " + str(len(raw)).encode() + b"\r\n\r\n" + raw)

    def _serve(self) -> None:
        self.sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except (TimeoutError, OSError):
                continue
            self.accepted += 1
            threading.Thread(target=self._handle, args=(conn,),
                             daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(0.5)
            #: **READ UNTIL THE BODY IS COMPLETE, NOT ONE `recv`.** A single
            #: `recv` returned the headers alone under load -- the suite's
            #: third order, with the whole tree running beside it -- so the
            #: JSON parse failed, the `except` below answered the FIRST option,
            #: and `engaged` maps to `positive`, which is also the live
            #: verdict. The arm then could not tell "the answer was collected"
            #: from "the answer was lost": a fake peer whose error path
            #: produces a plausible answer is the where-a-wrong-reader-and-a-
            #: right-one-agree fault wearing a socket's clothes. Found by
            #: `make test-orders` at 2026-10-14T01:03:43Z, which is the gate's
            #: whole purpose.
            request = b""
            try:
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    request += chunk
                    head, _, body = request.partition(b"\r\n\r\n")
                    if not _:
                        continue
                    want = 0
                    for line in head.split(b"\r\n"):
                        if line.lower().startswith(b"content-length:"):
                            want = int(line.split(b":", 1)[1].strip())
                    if len(body) >= want:
                        break
            except (TimeoutError, OSError):
                pass
            if self.mode == "silent":
                self._stop.wait(5.0)
            elif self.mode == "dribble":
                #: ONE BYTE AT A TIME, FOR EVER. Each one resets urllib's
                #: per-operation timeout, which is why the old client had no
                #: bound here at all.
                for byte in b"HTTP/1.1 200 OK\r\n":
                    if self._stop.is_set():
                        break
                    try:
                        conn.sendall(bytes([byte]))
                    except OSError:
                        return
                    self.reading.set()
                    self._stop.wait(0.02)
                while not self._stop.is_set():
                    try:
                        conn.sendall(b"X-Pad: 1\r\n")
                    except OSError:
                        return
                    self._stop.wait(0.02)
            else:
                self._stop.wait(self.delay_s)
                try:
                    conn.sendall(self._body(request))
                except OSError:
                    return
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def __enter__(self) -> _Peer:
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass
        self.thread.join(timeout=3.0)


def _client(peer: _Peer, **kw) -> DecisionClient:
    kw.setdefault("budget_s", BUDGET_S)
    return DecisionClient(peer.url, "test-key", **kw)


#: How long a dribble arm will wait for its peer to be reading, and the
#: worker's per-socket-operation timeout meanwhile. Generous on purpose: it is
#: a hang guard, never the thing that decides an order.
HOLD_S = 10.0


def _dribble_client(peer: _Peer) -> tuple[DecisionClient, dict]:
    """A client whose BUDGET STARTS ONLY AFTER THE PEER IS READING (task 891).

    The old arms gave the whole call 50 ms from submit, so under load (12
    shards beside a live brain) the budget could expire before the peer had
    accepted, or the worker's own 50 ms socket timeout could end the read
    first; either way `abandoned` read 0 and a wall deadline had decided the
    order. Here the worker opens its socket with `HOLD_S` (so the dribble, not
    a timeout, keeps it in the read), the submit waits on the peer's own
    `reading` event, and only then is `budget_s` set to `BUDGET_S` -- which
    `decide_async` reads for its `wait_for` after `_submit` returns. The order
    accepted -> budget expires -> loop returns with the worker still reading is
    decided by events. `released["t"]` is when the budget started.
    """
    client = _client(peer, budget_s=HOLD_S)
    submit = client._submit
    released: dict = {}

    def gated(state, question):
        future = submit(state, question)
        assert peer.reading.wait(HOLD_S), (
            "the dribbling peer never accepted and answered a byte")
        client.budget_s = BUDGET_S
        released["t"] = time.monotonic()
        return future

    client._submit = gated
    return client, released


# ------------------------------------------- the acceptance line: the bound


def test_THE_LOOP_SIDE_WAIT_IS_BOUNDED_AGAINST_A_PEER_THAT_IS_NOT():
    """**THE ACCEPTANCE LINE.** A dribbling peer is unbounded by the budget; the
    loop is not.

    Under the pre-166 client this call never returns: every byte resets
    urllib's per-operation timeout, so `open(req, timeout=...)` waits for ever
    on a peer that keeps sending one header byte. `decide_async` bounds the
    LOOP's wait with one deadline on the monotonic clock and leaves the worker
    where it is.
    """
    async def run(client, released):
        answer = await client.decide_async("state", WORTH)
        #: Measured from the moment the budget started (the peer reading),
        #: so the bound is on the loop's wait, not on the peer's accept.
        return answer, time.monotonic() - released["t"]

    with _Peer("dribble") as peer:
        client, released = _dribble_client(peer)
        try:
            answer, elapsed = asyncio.run(run(client, released))
        finally:
            client.close()

    assert answer is None, answer
    assert elapsed < BUDGET_S + SLACK_S, (
        f"the loop waited {elapsed * 1000:.0f} ms against a budget of "
        f"{BUDGET_S * 1000:.0f} ms on a peer that dribbles for ever -- the "
        f"deadline is not bounding the loop")
    assert client.fallbacks.get(REASON_TIMEOUT) == 1, client.fallbacks
    #: **COUNTED, NOT JOINED.** The worker is still inside the read; a
    #: `future.result()` here would be the stall this task removes.
    assert client.abandoned == 1, (
        f"abandoned={client.abandoned}: an abandoned worker must be counted, "
        f"because a non-zero here is a reading about the SERVICE being slower "
        f"than the budget and the only place it is visible")


def test_THE_WORKER_IS_NOT_JOINED_SO_THE_LOOP_RETURNS_WHILE_IT_RUNS():
    """The discriminator for "counted, not joined": the loop comes back while
    the worker is demonstrably still in the socket, and the peer says so."""
    async def run(client):
        await client.decide_async("state", WORTH)
        return client

    with _Peer("dribble") as peer:
        client, _ = _dribble_client(peer)
        try:
            asyncio.run(run(client))
            #: The peer accepted and is still being read by the worker: the
            #: loop did not wait for it to finish, which is the whole point.
            assert peer.accepted >= 1, peer.accepted
            assert client.abandoned == 1
            live = [t for t in threading.enumerate()
                    if t.name.startswith("decision")]
            assert live, (
                "no worker thread is alive, so the call completed and this arm "
                "measured a fast peer rather than an abandoned worker")
        finally:
            client.close()


def test_A_SLOW_BUT_CORRECT_PEER_INSIDE_THE_BUDGET_STILL_DECIDES():
    """The control. A bound that refused everything would pass the arm above.

    Task 891: the budget here is `HOLD_S`, not `BUDGET_S`. At 50 ms a loaded
    box let the wall clock decide whether a correct peer answered in time
    (3 of 10 failed under a CPU load); the control's point is that the bound
    still lets a correct answer through, which a generous bound shows without
    racing the scheduler.
    """
    async def run(client):
        return await client.decide_async("state", WORTH)

    with _Peer("slow", delay_s=0.0) as peer:
        client = _client(peer, budget_s=HOLD_S)
        try:
            answer = asyncio.run(run(client))
        finally:
            client.close()
    assert answer is not None, "a correct peer inside the budget did not decide"
    assert answer.kind == WORTH.kind
    assert answer.chosen in WORTH.options
    assert client.abandoned == 0 and not client.fallbacks, client.fallbacks


# --------------------------------------- the loop keeps running (step 2)


def test_A_TEN_MS_TICKER_MISSES_AT_MOST_ONE_TICK_ACROSS_A_SLOW_CALL():
    """Brief step 2's probe: the loop is not merely unblocked, it is RUNNING.

    A coroutine ticking at 10 ms beside a call against a peer slower than the
    budget. Under the pre-fix client the ticker stops dead for the length of
    the socket work; here it must keep its cadence to within one tick.
    """
    async def run(client):
        ticks: list[float] = []
        stop = asyncio.Event()

        async def ticker():
            while not stop.is_set():
                ticks.append(time.monotonic())
                await asyncio.sleep(0.01)

        task = asyncio.ensure_future(ticker())
        await asyncio.sleep(0.02)
        await client.decide_async("state", WORTH)
        stop.set()
        await task
        return ticks

    with _Peer("dribble") as peer:
        client = _client(peer)
        try:
            ticks = asyncio.run(run(client))
        finally:
            client.close()

    gaps = [b - a for a, b in zip(ticks, ticks[1:], strict=False)]
    assert gaps, "the ticker never ran"
    worst = max(gaps)
    assert worst < 0.05, (
        f"the worst tick gap was {worst * 1000:.1f} ms across a call the loop "
        f"should not have been inside at all; the ticker's own period is 10 ms "
        f"and a stall shows up here as a gap of the call's length")


def test_THE_FOREIGN_THREAD_WAKES_AN_IDLE_LOOP_THE_131_SHAPE():
    """TASK 131's discriminating shape, applied to this seam.

    131: `asyncio.to_thread` MASKS a missed wakeup, because the loop holds the
    executor future and wakes when the THREAD ENDS, so a broken
    `call_soon_threadsafe` still looks fine. The discriminator is a plain
    `threading.Thread` completing the future while the loop is OTHERWISE IDLE
    — if the wakeup is lost the loop sits in `select` until its own timeout
    rather than resuming when the answer is ready.

    Here the worker IS a foreign thread (a `ThreadPoolExecutor`, not
    `to_thread`), and `wrap_future` is what must wake the loop. The loop is
    given nothing else to do and the answer is asserted to arrive in far less
    than the budget.
    """
    async def run(client):
        t0 = time.monotonic()
        answer = await client.decide_async("state", WORTH)
        return answer, time.monotonic() - t0

    with _Peer("slow", delay_s=0.0) as peer:
        client = _client(peer, budget_s=2.0)
        try:
            answer, elapsed = asyncio.run(run(client))
        finally:
            client.close()
    assert answer is not None, "the idle loop never got the worker's answer"
    assert elapsed < 0.5, (
        f"the loop took {elapsed * 1000:.0f} ms to notice an answer that was "
        f"ready at once, with nothing else to do: the wakeup from the worker's "
        f"thread is being missed and only the budget is ending the wait")


# ------------------------------------------- the sync caller (step 4)


def test_THE_SYNC_CALLER_DEFERS_AND_DOES_NOT_WAIT():
    """`decide_nowait` submits and returns at once, counted as `deferred`."""
    with _Peer("slow", delay_s=1.0) as peer:
        client = _client(peer)
        try:
            t0 = time.monotonic()
            first = client.decide_nowait("state", WORTH, key="act-1")
            elapsed = time.monotonic() - t0
        finally:
            client.close()
    assert first is None
    assert elapsed < 0.05, (
        f"the sync caller waited {elapsed * 1000:.0f} ms; it must not wait at "
        f"all, because it is reached from the run loop with no await on the way")
    assert client.fallbacks.get(REASON_DEFERRED) == 1, client.fallbacks
    assert client.deferred == 1


def test_A_DEFERRED_ANSWER_IS_COLLECTED_BY_THE_NEXT_ASK_FOR_THE_SAME_ACT():
    """The other half: the key is the act's, so a late answer is not lost to
    the next act's question. Polled here because the test has no loop to be
    woken; production asks again on its next tick."""
    with _Peer("slow", delay_s=0.0) as peer:
        client = _client(peer)
        try:
            assert client.decide_nowait("state", WORTH, key="act-1") is None
            answer = None
            for _ in range(200):
                time.sleep(0.01)
                answer = client.decide_nowait("state", WORTH, key="act-1")
                if answer is not None:
                    break
            assert answer is not None, (
                "the answer never arrived through the same key; a deferred "
                "call that cannot be collected is a call whose result is lost")
            assert answer.chosen in WORTH.options
            #: AND A DIFFERENT ACT DOES NOT GET THIS ACT'S ANSWER.
            other = client.decide_nowait("state", WORTH, key="act-2")
            assert other is None, (
                "act-2 was handed act-1's answer: the key is not separating "
                "the acts and a posterior would be scored on another act's "
                "verdict")
        finally:
            client.close()


# ------------------------------------------------------- the pins


#: **EMPTY AGAIN FROM TASK 314, AND THE ASSERTION BELOW IS WHAT MADE IT
#: LEAVE.** Task 300 put `mind_loop/taste_verdict.py` here with its reason:
#: the verdict miner ran inside `asyncio.to_thread`, so the blocking primitive
#: had no loop under it to stall. 314 moved that ask off the decision service
#: altogether -- a target in the robot's own words is generated text, which
#: `client.Question`'s 2-to-6 closed options cannot carry -- so the miner now
#: calls the model gateway through `taste_verdict.gateway_ask` and this file
#: calls `decide` nowhere.
#:
#: The allowlist is asserted LIVE below, which is why this is empty rather
#: than left naming a path that no longer calls it: a name that no longer
#: means anything is a hiding place for the next real caller.
ALLOWED_BLOCKING_CALLERS: frozenset[str] = frozenset()


def test_NO_PRODUCTION_PATH_CALLS_THE_BLOCKING_PRIMITIVE():
    """`decide(` is the worker's body; a production caller would be the fault
    back. By AST, with the denominator asserted so an empty walk cannot pass."""
    found: list[tuple[str, int]] = []
    scanned = 0
    for prefix in ("brain/src", "mind/src", "perception/src", "body/src"):
        for path in sorted((REPO / prefix).rglob("*.py")):
            scanned += 1
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "decide"
                        and isinstance(node.func.value, ast.Attribute)
                        and node.func.value.attr == "_client"):
                    found.append((str(path.relative_to(REPO)), node.lineno))
    assert scanned > 100, f"the walk scanned only {scanned} files"
    #: The allowlist is asserted LIVE rather than trusted: a path that stops
    #: calling the primitive must leave the set, or the next real caller hides
    #: behind a name that no longer means anything.
    excused = {path for path, _line in found if path in ALLOWED_BLOCKING_CALLERS}
    assert excused == set(ALLOWED_BLOCKING_CALLERS), (
        f"the allowlist names paths that no longer call it: "
        f"{sorted(set(ALLOWED_BLOCKING_CALLERS) - excused)}")
    found = [hit for hit in found if hit[0] not in ALLOWED_BLOCKING_CALLERS]
    assert found == [], (
        f"these production paths call the BLOCKING `_client.decide(`: {found}. "
        f"The async caller uses `decide_async`, the sync caller "
        f"`decide_nowait`; a direct call is the loop stall task 166 removed")


def test_the_live_budget_is_still_the_one_results_157_sized():
    """The arms above use 50 ms so they are quick; the ROBOT's budget is the
    one results 157 sized against the measured p95, and it is asserted here so
    a test constant cannot drift into the live one."""
    from brain.decision.client import DECISION_BUDGET_S

    assert DECISION_BUDGET_S == 0.250, DECISION_BUDGET_S
    assert BUDGET_S < DECISION_BUDGET_S, "the test budget must be the short one"


def test_deferred_is_in_the_closed_reason_set():
    """A free string would make the fallback census unreadable, which is why
    the set is closed; `deferred` is task 166's addition to it."""
    from brain.decision.client import FALLBACK_REASONS

    assert REASON_DEFERRED in FALLBACK_REASONS
    assert len(set(FALLBACK_REASONS)) == len(FALLBACK_REASONS)


# ------------------- production collects, through the real tick cadence
#
# **THE MECHANISM THAT MADE THIS NECESSARY.** `bid.py:422-423` selected the
# acts whose window had closed and REMOVED them from `_pending` in the same
# breath, then asked the decider once, wrote the outcome row and dropped the
# act. With the call off the loop that is fatal rather than merely late: a
# deferred answer has nothing left to receive it, so every row would read
# `fallback_reason: deferred` and D2 would be consulted-but-never-consumed --
# on in the knobs and off in effect. Ruled by the planning session
# (2026-10-13, option 1): the act stays pending for the next tick, the row is
# still written exactly once per act, and `rows.DEFER_MAX_ASKS` bounds it so a
# dead service cannot hold a posterior open.


def _answerer_with(store, tmp_path, decider_client):
    """A real `Answerer` with a real `ResponseDecider` over the given client."""
    from brain.social import decide as decide_mod

    from .test_rearm_sequence import Rig

    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    decider = decide_mod.ResponseDecider(
        client=decider_client,
        get=lambda name, default="": (
            "1" if name == decide_mod.KNOB_RESPONSE else default),
        store=store)
    return rig, decider


def _one_pending_act(rig):
    """An act through the production path, plus the utterance the decider needs.

    **WITHOUT A TURN IN THE WINDOW THE DECIDER NEVER REACHES THE CLIENT** and
    returns the live verdict on its documented `no_utterance` path — which is
    how the first version of this test "passed" tick one by writing a row for a
    reason that had nothing to do with deferral. The turn is written the way the
    turn writer writes one (no caller-supplied `ts`: the store owns that
    column, and `source` from the TRIGGER, which task 220 made load-bearing:
    `first_utterance_in_window` now reads HIS turns only, so a row with no
    `source` is nobody's and this helper would take the very `no_utterance`
    path the paragraph above exists to avoid), and the answerer's `wall` is
    real time, which is what puts the act's stamp and the turn's in the SAME
    clock domain —
    `first_utterance_in_window` ages one against the other, and a fixture clock
    here would have put them decades apart and read every window empty
    (`test_social_decide_response._said`'s own warning).
    """
    from brain.social import rows as social_rows

    row = rig.answerer.initiate(rung=social_rows.RUNG_COMPOSED, who="id:Ryan",
                                why="gate")
    assert row is not None and rig.answerer._pending, "no act went pending"
    rig.store.append("turns", {"session_id": "reachy", "turn_seq": 1,
                               "role": TURN_ROLE_HIS,
                               "text": "that is interesting",
                               "source": HIS_TURN_SOURCES[0]},
                     writer="brain.turn.engine")
    return row


def test_PRODUCTION_COLLECTS_THE_ENGINES_VERDICT_ON_THE_NEXT_TICK(store, tmp_path):
    """Tick one defers and writes NO row; tick two carries the engine's answer.

    This is the arm that says the path works, and it is driven through
    `Answerer.score` at the real cadence rather than by asking the decider
    twice -- an asks-twice test would prove the decider's logic reachable and
    say nothing about whether production ever collects.
    """
    from brain.decision.questions import RESPONSE_BRUSH_OFF, RESPONSE_TO_VERDICT
    from brain.social import rows as social_rows
    from brain.social.bid import verdict_for

    #: **THE DISCRIMINATING FIXTURE.** The row carries a MAPPED verdict, not
    #: the chosen option: `engaged` maps to `positive`, which is also
    #: `verdict_for(attentive_after=True)` -- so an engine answering `engaged`
    #: beside an attentive person writes the same word whether it was consumed
    #: or ignored, and the first version of this arm asserted a value both
    #: readers agree on. `brush_off` maps to `negative`, which the live path
    #: cannot produce for an attentive person, so the row's word now says
    #: WHICH path wrote it (CLAUDE.md: the fixture goes where a wrong reader
    #: and a right one disagree).
    live = verdict_for(attentive_after=True)
    engine = RESPONSE_TO_VERDICT[RESPONSE_BRUSH_OFF]
    assert engine != live, (engine, live)

    with _Peer("slow", delay_s=0.0, answer=RESPONSE_BRUSH_OFF) as peer:
        client = _client(peer, budget_s=2.0)
        rig, decider = _answerer_with(store, tmp_path, client)
        try:
            _one_pending_act(rig)
            rig.clock.advance(social_rows.OUTCOME_WINDOW_S + 0.1)

            #: TICK ONE: the answer is not back yet, so the act is HELD.
            first = rig.answerer.score(attentive={"id:Ryan": True},
                                       decider=decider)
            assert first == [], (
                f"tick one wrote {len(first)} outcome row(s); a deferred act "
                f"must be held, or the row is written on the fallback and the "
                f"engine's verdict has nowhere to land")
            assert rig.answerer._pending, "the act was dropped, not held"
            assert decider.fallbacks.get(REASON_DEFERRED) == 1, decider.fallbacks

            #: The worker finishes between the ticks, as it does in production.
            #: `_inflight` EMPTY would make `and` short-circuit false and
            #: spin the full 2 s for nothing, so the emptiness is the loop's
            #: own precondition rather than part of its test.
            assert client._inflight, "tick one submitted nothing to wait for"
            for _ in range(200):
                time.sleep(0.01)
                if all(f.done() for f in client._inflight.values()):
                    break

            #: TICK TWO: the answer is collected and the row is written once.
            second = rig.answerer.score(attentive={"id:Ryan": True},
                                        decider=decider)
            assert len(second) == 1, (
                f"tick two wrote {len(second)} rows; exactly one per act is "
                f"the contract the holding must not break")
            assert rig.answerer.verdict_deferred == 1, (
                f"verdict_deferred={rig.answerer.verdict_deferred}: the arrival "
                f"of a late answer is counted, and it is the only place a "
                f"reader can see that the holding did any work")
            assert rig.answerer.verdict_gave_up == 0
            assert not rig.answerer._pending, "the act is still pending"
            #: AND THE ROW CARRIES THE ENGINE'S VERDICT, which is the point:
            #: the first option of the question is what this peer always picks.
            assert peer.unparsed == 0, (
                f"the fake peer failed to parse {peer.unparsed} request(s), so "
                f"it answered 400 rather than a decision -- the arm below "
                f"would be measuring the peer and not the collection")
            assert second[0]["verdict"] == engine, (
                f"the row's verdict is {second[0]['verdict']!r}, not the "
                f"engine's {engine!r} -- the answer arrived on tick two and "
                f"was not used. {live!r} here means the live verdict won, "
                f"which is the deferral being dropped rather than collected")
        finally:
            client.close()


def test_THE_BOUND_SCORES_ON_THE_LIVE_VERDICT_AND_COUNTS_GIVING_UP(store, tmp_path):
    """A service that never answers cannot hold a posterior open for ever.

    `DEFER_MAX_ASKS` asks, then the live verdict and one counter. Driven
    against the dribbling peer, which is the shape of a service that accepts
    and never finishes -- the one the old client could not bound at all.
    """
    from brain.social import rows as social_rows

    assert social_rows.DEFER_MAX_ASKS >= 2, social_rows.DEFER_MAX_ASKS
    with _Peer("dribble") as peer:
        client = _client(peer)
        rig, decider = _answerer_with(store, tmp_path, client)
        try:
            _one_pending_act(rig)
            rig.clock.advance(social_rows.OUTCOME_WINDOW_S + 0.1)
            written: list = []
            for _ in range(social_rows.DEFER_MAX_ASKS):
                written = rig.answerer.score(attentive={"id:Ryan": True},
                                             decider=decider)
            assert len(written) == 1, (
                f"after {social_rows.DEFER_MAX_ASKS} asks the row was not "
                f"written: a dead service is holding the posterior open")
            assert rig.answerer.verdict_gave_up == 1, (
                f"verdict_gave_up={rig.answerer.verdict_gave_up}; giving up "
                f"must be counted or a service that never answers is invisible")
            assert rig.answerer.verdict_deferred == 0
            assert not rig.answerer._pending
            #: The LIVE verdict, which is the writer's own class for an
            #: attentive person, not the engine's and not a blank.
            from brain.social.bid import verdict_for

            assert written[0]["verdict"] == verdict_for(attentive_after=True)
        finally:
            client.close()


def test_THE_FAKE_PEER_SURVIVES_A_REQUEST_SPLIT_ACROSS_TWO_SEGMENTS():
    """**THE 2026-10-14 ORDERS FAILURE, REPRODUCED DETERMINISTICALLY.**

    The third order failed with the row carrying `positive` where the engine
    had answered `brush_off`/`negative`, and the cause was in this file's own
    fake peer: `conn.recv(65536)` once, which under load returned the headers
    alone, so the JSON parse failed and the peer answered the FIRST option --
    `engaged`, which maps to the same verdict the live path produces. A lost
    request read as a collected answer.

    A race that cannot be summoned is not a control (task 112 C.9), so the
    MECHANISM is proved instead: the request is split by hand into headers and
    body with a gap between them, which is what a loaded box does by itself.
    Under the one-`recv` peer this answers the wrong question; under the fixed
    one it answers the question that was asked.
    """
    body = json.dumps({"state": "s", "questions": {RESPONSE.kind: {
        "type": "choice", "instructions": "i",
        "criteria": {opt: None for opt in RESPONSE.options}}}}).encode()
    head = (b"POST /v1/systemone HTTP/1.1\r\nHost: x\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n")

    with _Peer("slow", delay_s=0.0, answer=RESPONSE.options[1]) as peer:
        host, port = peer.sock.getsockname()[:2]
        sock = socket.create_connection((host, port), timeout=5.0)
        try:
            sock.sendall(head)          # the headers alone...
            time.sleep(0.05)            # ...a gap, as a loaded box produces
            sock.sendall(body)          # ...then the body
            got = b""
            sock.settimeout(5.0)
            while b"\r\n\r\n" not in got:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                got += chunk
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                got += chunk
        finally:
            sock.close()

    assert peer.unparsed == 0, (
        "the peer could not parse a request split across two segments, which "
        "is what the orders gate caught: one `recv` is not a request")
    assert b"200 OK" in got, got[:80]
    answered = json.loads(got.split(b"\r\n\r\n", 1)[1].decode())
    probs = answered["answers"][RESPONSE.kind]["probabilities"]
    #: THE QUESTION THAT WAS ASKED, and the option that was requested -- not
    #: `WORTH`'s, and not the first option, which is what the old fallback
    #: produced and which collides with the live verdict.
    assert set(probs) == set(RESPONSE.options), probs
    assert probs[RESPONSE.options[1]] == 1.0, probs
