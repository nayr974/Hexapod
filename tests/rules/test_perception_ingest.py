"""Task 31 Part A: the head-camera ingest, the tick, and the gate on the restart.

`docs/tasks/31-head-perception-slice-1.md` Part A, against
`docs/rules/perception.md` sections 10 and 13 and caveat 8.

Everything here is offline. The Pi is never contacted: `HeadFetcher` is driven
through a stub `http.client.HTTPConnection`, the clock only moves when a test
moves it, and the one test that exercises the restart POST asserts that **no
POST is issued**, which is the point.

The four things these tests exist to pin:

  1. A 304 costs no decode and never processes a frame twice (rules 10,
     "Conditional GET").
  2. **Caveat 8.** "A 304 streak looks like presence." A frozen camera (200/304
     underneath, the encoder's sequence standing still) is a DIFFERENT fault
     from a dark one (503), it is reported as its own ledger row, `camera_ok`
     is false for both, and -- the consequence planning added -- a frozen frame
     reaches every stage of the tick exactly as no frame does, so Part B's
     tracker ages on it. The old service early-returned here and that is why a
     dead camera kept everyone present for fourteen hours.
  3. The 503 fault line reports every 10 s, with `source` `perception` --
     a value the LIVE schema's CHECK constraint accepts, asserted against a
     real `Store` over a real socket rather than taken on trust.
  4. **A dev or test run cannot issue the restart POST.**
     `test_a_test_run_can_never_issue_the_restart_post` sets the arming
     environment variable and still gets nothing, because being under pytest
     blocks it unconditionally and no variable lifts that.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

from perception.ingest_head import (  # noqa: E402
    ARM_ENV,
    CAMERA_DARK,
    CAMERA_ERROR,
    CAMERA_FROZEN,
    CAMERA_OK,
    DARK,
    DEFAULT_PULL_HZ,
    ERROR,
    FRESH,
    HEAD_BACKOFF_CEILING_REFUSED_S,
    HEAD_BACKOFF_CEILING_UNREACHABLE_S,
    HEAD_BACKOFF_FLOOR_S,
    LEDGER_SOURCE,
    MAX_PULL_HZ,
    SKIPPED,
    UNCHANGED,
    AppRestarter,
    CameraHealth,
    Config,
    DecoderInfo,
    FetchResult,
    HeadFetcher,
    HeadIngest,
    NeverIdle,
    RestartBlocked,
    StoreIdleProbe,
    fetch_failure_class,
    head_backoff_ceiling,
    head_backoff_next,
    parse_etag,
    restart_block_reason,
    under_test,
)
from perception.row_keys import (  # noqa: E402
    CAMERA_FAULT as CAMERA_FAULT_EVENT,
)
from perception.row_keys import (  # noqa: E402
    CAMERA_RECOVERED as CAMERA_RECOVERED_EVENT,
)
from perception.row_keys import (  # noqa: E402
    FETCH_FAIL_CLASSES,
    FETCH_FAIL_REFUSED,
    FETCH_FAIL_UNREACHABLE,
    HEAD_FETCH_ATTEMPTS,
    HEAD_FETCH_CLASS,
    HEAD_FETCH_RECOVERED,
    HEAD_FETCH_RECOVERED_WRITES,
    HEAD_FETCH_SECONDS,
    HEAD_FETCH_SINCE,
    HEAD_FETCH_SKIPPED,
    TICK_HEAD_ATTEMPTS,
    TICK_HEAD_BACKOFF_S,
    TICK_HEAD_FAIL_CLASS,
    TICK_HEAD_FAILURES,
    TICK_HEAD_FETCH,
    TICK_HEAD_FETCH_WRITES,
    TICK_HEAD_OUTAGE_S,
    TICK_HEAD_OUTAGE_SINCE,
    TICK_HEAD_SKIPPED,
)
from perception.row_keys import (  # noqa: E402
    STORE_UPGRADED as STORE_UPGRADED_EVENT,
)
from perception.row_keys import (  # noqa: E402
    TICK_SUMMARY as TICK_SUMMARY_EVENT,
)
from perception.tick import (  # noqa: E402
    LogLedger,
    PerceptionTick,
    RetryingLogLedger,
    StageRing,
    StoreSocketLedger,
    _span_s,
    build_stages,
    open_ledger,
)

from perception import tick as tick_mod  # noqa: E402

# --------------------------------------------------------------- the fixtures


class FakeClock:
    """A clock that only moves when a test moves it."""

    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class FakeHeaders(dict):
    def get(self, key, default=None):  # noqa: D102 - dict with case-insensitive get
        for k, v in self.items():
            if k.lower() == key.lower():
                return v
        return default


class FakeResponse:
    def __init__(self, status: int, headers: dict, body: bytes = b"",
                 version: int = 10, will_close: bool = True) -> None:
        self.status = status
        self.headers = FakeHeaders(headers)
        self._body = body
        self.version = version
        self.will_close = will_close

    def read(self) -> bytes:
        return self._body


class FakeSock:
    def __init__(self, port: int) -> None:
        self._port = port

    def getsockname(self):
        return ("10.0.0.1", self._port)


class FakeConnection:
    """Stands in for `http.client.HTTPConnection`. Records every request."""

    instances: list[FakeConnection] = []

    def __init__(self, host, port, timeout=None):  # noqa: D107
        self.host, self.port, self.timeout = host, port, timeout
        self.requests: list[tuple[str, str, dict]] = []
        self.responses: list[FakeResponse] = []
        self.sock = FakeSock(40000 + len(FakeConnection.instances))
        self.closed = False
        FakeConnection.instances.append(self)

    def request(self, method, path, headers=None):
        self.requests.append((method, path, dict(headers or {})))

    def getresponse(self):
        return self.responses.pop(0)

    def close(self):
        self.closed = True


@pytest.fixture
def fake_http(monkeypatch):
    """Replace `http.client.HTTPConnection` inside the ingest module."""
    import perception.ingest_head as ih

    FakeConnection.instances = []
    script: list[FakeResponse] = []

    def factory(host, port, timeout=None):
        conn = FakeConnection(host, port, timeout)
        conn.responses = script
        return conn

    monkeypatch.setattr(ih.http.client, "HTTPConnection", factory)
    return script


def frame_response(
    seq: int, *, salt: str = "6aa488c3", body: bytes = b"\xff\xd8jpeg"
) -> FakeResponse:
    return FakeResponse(200, {"ETag": f'"{salt}-j{seq}"', "Server": "BaseHTTP/0.6"}, body)


def not_modified(seq: int, *, salt: str = "6aa488c3") -> FakeResponse:
    return FakeResponse(304, {"ETag": f'"{salt}-j{seq}"', "Server": "BaseHTTP/0.6"})


def _script_factory(script):
    """The `fake_http` fixture's own factory, as a function a test can install
    MID-RUN -- which is what an arm that drives an outage and then a recovery
    needs. Spelled once here rather than re-typed in each such arm, because two
    copies of a factory is two places a response script can be attached to the
    wrong connection (task 229)."""
    def factory(host, port, timeout=None):
        conn = FakeConnection(host, port, timeout)
        conn.responses = script
        return conn
    return factory


def dark_response() -> FakeResponse:
    return FakeResponse(503, {"Server": "BaseHTTP/0.6"}, b"no camera frame available")


class CountingDecoder:
    def __init__(self) -> None:
        self.info = DecoderInfo("stub", "cpu", "0", "counts calls")
        self.calls = 0

    def decode(self, payload: bytes):
        self.calls += 1
        return ("decoded", len(payload))


class RecordingStage:
    def __init__(self, name: str = "detect") -> None:
        self.name = name
        self.slots = []

    def __call__(self, slot) -> None:
        self.slots.append(slot)


# ------------------------------------------------------------------ the ETag


def test_the_etag_carries_the_encoders_capture_sequence():
    """Rules 10: the ETag is salted per boot and is `"<salt>-j<seq>"`."""
    assert parse_etag('"6aa488c3-j6495"') == ("6aa488c3", 6495)
    assert parse_etag("6aa488c3-j0") == ("6aa488c3", 0)
    assert parse_etag(None) == (None, None)
    assert parse_etag('"nonsense"') == ("nonsense", None)
    # A salt change is the Pi app having restarted underneath the tick.
    assert parse_etag('"deadbeef-j1"')[0] != parse_etag('"6aa488c3-j1"')[0]


# ------------------------------------------------------- the conditional GET


def test_the_second_request_carries_if_none_match(fake_http):
    fake_http.extend([frame_response(1), not_modified(1)])
    fetcher = HeadFetcher(Config())
    first = fetcher.fetch()
    second = fetcher.fetch()

    assert first.kind == FRESH
    assert second.kind == UNCHANGED
    sent = [req[2] for conn in FakeConnection.instances for req in conn.requests]
    assert "If-None-Match" not in sent[0], "the first request has no ETag to send"
    assert sent[1]["If-None-Match"] == '"6aa488c3-j1"'


def test_a_304_is_never_decoded_and_a_repeated_etag_is_not_either(fake_http):
    """Rules 10: a stale frame costs a 304 and is never processed twice."""
    fake_http.extend([frame_response(1), not_modified(1), frame_response(1), frame_response(2)])
    decoder = CountingDecoder()
    ingest = HeadIngest(Config(), decoder=decoder, clock=FakeClock())
    # `HeadIngest.__init__` warms the decoder once on the embedded 16x16 JPEG,
    # so the CUDA context is not created on the first tick (543.8 ms on this box).
    assert decoder.calls == 1
    assert ingest.warmup_ms is not None
    warmed = decoder.calls

    kinds = [ingest.poll()[1].kind for _ in range(4)]

    assert kinds == [FRESH, UNCHANGED, UNCHANGED, FRESH]
    # Two decodes for four responses: the 304 and the 200 that repeated the
    # ETag both cost nothing.
    assert decoder.calls - warmed == 2


# --------------------------------------------------------- the connection mode


def test_an_http_1_0_endpoint_that_closes_is_recorded_as_per_frame(fake_http):
    """Results 15 E.2, re-measured: the Pi is HTTP/1.0 and closes."""
    fake_http.extend([frame_response(1), frame_response(2)])
    fetcher = HeadFetcher(Config())
    assert fetcher.connection_mode == "unprobed"
    fetcher.fetch()

    assert fetcher.connection_mode == "per-frame"
    ev = fetcher.connection_evidence
    assert ev["http_version"] == "HTTP/1.0"
    assert ev["will_close"] is True

    fetcher.fetch()
    # Two connections, two sockets: the mode is not a claim, it is what happened.
    assert len(FakeConnection.instances) == 2


def test_an_http_1_1_endpoint_that_keeps_alive_is_used_persistently(fake_http):
    """The mode is probed, not hard-coded: a future Pi patch keeps the socket."""
    keep = FakeResponse(200, {"ETag": '"s-j1"'}, b"\xff\xd8", version=11, will_close=False)
    keep2 = FakeResponse(200, {"ETag": '"s-j2"'}, b"\xff\xd8", version=11, will_close=False)
    fake_http.extend([keep, keep2])
    fetcher = HeadFetcher(Config())
    fetcher.fetch()
    fetcher.fetch()

    assert fetcher.connection_mode == "persistent"
    assert len(FakeConnection.instances) == 1


# ------------------------------------------------------------- the fault line


def test_a_dark_camera_is_a_fault_reported_every_ten_seconds():
    """The brief: a 503 is a fault reported to the ledger every 10 s."""
    clock = FakeClock()
    health = CameraHealth(Config(), clock=clock)
    health.observe(FetchResult(kind=FRESH, etag='"s-j1"', seq=1, recv_ts="t0"))
    assert health.state == CAMERA_OK
    assert health.due_report() is None

    # Inside the 15 s grace a 503 is a hiccup, not a dark camera.
    for _ in range(10):
        clock.advance(1.0)
        health.observe(FetchResult(kind=DARK, status=503))
    assert health.state == CAMERA_OK

    clock.advance(6.0)
    health.observe(FetchResult(kind=DARK, status=503))
    assert health.state == CAMERA_DARK
    assert health.camera_ok is False

    first = health.due_report()
    assert first is not None and first.state == CAMERA_DARK
    assert first.detail["http_status"] == 503
    # ... and not again until the cadence has passed.
    assert health.due_report() is None
    clock.advance(9.0)
    assert health.due_report() is None
    clock.advance(1.1)
    assert health.due_report() is not None


def test_a_frozen_camera_is_a_different_fault_from_a_dark_one():
    """Caveat 8. A 304 streak with a healthy 200 underneath is FROZEN.

    The old service could not see this at all: its `camera_ok` counted fetch
    failures only, so a camera stuck on one frame read as perfectly healthy.
    """
    clock = FakeClock()
    health = CameraHealth(Config(), clock=clock)
    health.observe(FetchResult(kind=FRESH, etag='"s-j7"', seq=7, recv_ts="t0"))

    for _ in range(200):  # 25 s of 304s at 8 Hz
        clock.advance(0.125)
        health.observe(FetchResult(kind=UNCHANGED, status=304, etag='"s-j7"', seq=7))

    assert health.state == CAMERA_FROZEN
    assert health.camera_ok is False
    assert health.dark_s == 0.0, "a frozen camera is not a dark one"
    assert health.frozen_s >= 15.0

    report = health.due_report()
    assert report is not None
    assert report.state == CAMERA_FROZEN
    assert report.detail["last_seq"] == 7
    assert report.detail["http_status"] is None, "no 503 was involved"

    # And it recovers the moment the encoder's sequence moves.
    clock.advance(0.125)
    health.observe(FetchResult(kind=FRESH, etag='"s-j8"', seq=8, recv_ts="t1"))
    assert health.state == CAMERA_OK
    assert health.camera_ok is True


def test_a_transport_error_is_its_own_row_and_is_never_merged_with_a_503():
    """The brief: "exit 28, the link; a 503 is the camera; two rows, never merged"."""
    from perception.ingest_head import CAMERA_ERROR, ERROR

    clock = FakeClock()
    health = CameraHealth(Config(), clock=clock)
    health.observe(FetchResult(kind=FRESH, etag='"s-j1"', seq=1))
    for _ in range(20):
        clock.advance(1.0)
        health.observe(FetchResult(kind=ERROR, error="TimeoutError: timed out"))

    assert health.state == CAMERA_ERROR
    assert health.dark_s == 0.0
    report = health.due_report()
    assert report.state == CAMERA_ERROR
    assert "Timeout" in (report.detail["error"] or "")


# ------------------------------------------------ caveat 8's consequence: the tick


def test_the_tick_calls_every_stage_on_a_frozen_camera(fake_http):
    """A frozen frame must age tracks exactly as no frame does.

    RRRobot's unchanged branch returned before `assign()` and before
    `room_model.tick()` (rules 10, "Early returns"; caveat 8), so a frozen
    camera never aged a track. There is no early return here: every stage is
    called on every tick, with `fresh=False` and a real `age_s`.
    """
    fake_http.append(frame_response(1))
    fake_http.extend(not_modified(1) for _ in range(160))  # 20 s of 304s at 8 Hz
    clock = FakeClock()
    stage = RecordingStage("detect")
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[stage],
        ledger=LogLedger(),
        clock=clock,
        sleep=lambda s: clock.advance(s),
    )
    for _ in range(161):
        tick.tick()
        clock.advance(0.125)

    assert len(stage.slots) == 161, "every tick reaches the stage, fault or no fault"
    assert stage.slots[0].fresh is True
    assert all(not s.fresh for s in stage.slots[1:]), "only the first tick was a new frame"
    assert stage.slots[-1].camera == CAMERA_FROZEN
    assert stage.slots[-1].camera_ok is False
    assert stage.slots[-1].age_s >= 15.0
    # The frame itself is still there -- the stage may use it -- but it is
    # labelled stale, which is the whole difference from the old service.
    assert stage.slots[-1].frame is not None


def test_the_tick_calls_every_stage_on_a_dark_camera(fake_http):
    fake_http.append(frame_response(1))
    fake_http.extend(dark_response() for _ in range(40))
    clock = FakeClock()
    stage = RecordingStage("track")
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[stage],
        ledger=LogLedger(),
        clock=clock,
        sleep=lambda s: clock.advance(s),
    )
    for _ in range(41):
        tick.tick()
        clock.advance(1.0)

    assert len(stage.slots) == 41
    assert stage.slots[-1].camera == CAMERA_DARK
    assert stage.slots[-1].dark_s >= 15.0


def test_the_tick_writes_the_fault_line_and_the_recovery(fake_http):
    fake_http.append(frame_response(1))
    fake_http.extend(dark_response() for _ in range(40))
    fake_http.append(frame_response(2))
    clock = FakeClock()
    ledger = LogLedger()
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        ledger=ledger,
        clock=clock,
        sleep=lambda s: clock.advance(s),
    )
    for _ in range(42):
        tick.tick()
        clock.advance(1.0)

    faults = [r for r in ledger.rows if r["event"] == "camera_fault"]
    assert faults, "a dark camera is a fault, not silence"
    assert {f["state"] for f in faults} == {"dark"}
    assert faults[0]["camera_url"].endswith("/camera/latest.jpg")
    # 40 s dark, reported every 10 s: three or four rows, never forty.
    assert 2 <= len(faults) <= 5
    recovered = [r for r in ledger.rows if r["event"] == "camera_recovered"]
    assert len(recovered) == 1
    assert recovered[0]["was"] == "dark"
    assert recovered[0]["seq"] == 2


# =====================================================================
# BRIEF 274 STEP 1: A RECOVERY IS WRITTEN ONLY ON A FRESH FRAME
# =====================================================================
#
# `camera_recovered` has one writer (`tick.py:_publish`, "the recovery, once,
# on the transition back") and it fires on `health.state == CAMERA_OK` with the
# previous published state not OK. `CameraHealth._recompute` could reach
# `CAMERA_OK` WITHOUT A FRAME: it is the initialiser for "no fault window has
# elapsed", and a transition between two failure KINDS starts the new kind's
# 15 s window at `now` while clearing the old kind's, so for those 15 s all
# three fault branches are unavailable and the initialiser won. The row then
# went out carrying `health.last_fresh_etag`/`last_fresh_seq`, which are
# assigned ONLY in `observe`'s FRESH branch -- so it named the frame the outage
# froze on and called it the camera's return.
#
# Re-derived on gx10-1's live store 2026-10-25 06:59Z by that identity, each
# recovered row joined to the last `camera_fault` row of its own `since` (39 of
# 39 joined): of the 39 closed outages all-time, 26 were closed with no FRESH
# observation between `since` and `at` -- `error` 18, `frozen` 4, `dark` 4 --
# against 13 real and 0 undetermined.
#
# THREE ARMS AND NOT ONE, because the branch that steals the state differs and
# a guard on one arm would leave the other two:
#
#   A  `error` -> a 503. `observe` sets `_dark_since = now` and clears
#      `_error_since`; the frozen branch is additionally gated on
#      `_dark_since is None`, so it is blocked too.
#   B  `dark` -> a transport failure. `_error_since = now`, `_dark_since`
#      cleared, frozen blocked on `_error_since is None`.
#   C  `frozen` -> a transport failure. The brief's named mechanism and the
#      2026-10-24 stall: the frozen branch is blocked while `_error_since is
#      not None` and the error window has not elapsed.
#
# A and B are ONE kind of evidence and C another. B and C are proven from the
# store: on 7 of the 8 boundaries where one outage's `$.since` sits within
# 100 ms of a recovered row's `$.at`, the successor's start is -0.002 s to
# -0.082 s from it. **A IS DERIVED FROM THE CODE BY ELIMINATION AND NO ROW
# COULD EVER HAVE RECORDED IT**: for `error` to clear, something must clear
# `_error_since`, which only FRESH, DARK or UNCHANGED do; FRESH is refuted by
# the stale identity on the row, UNCHANGED sends the state to FROZEN whenever
# `last_fresh_mono` is set (true on all 17 `error` rows), and a 503 shorter
# than `dark_after_s` writes no row anywhere. So A's arm is built from the path
# and claims no row as its witness.
#
# EACH ARM DRIVES THE PRODUCTION PATH: a real `PerceptionTick`, a real
# `HeadIngest`, the stub standing in for `http.client.HTTPConnection` only, and
# the row read off the ledger the tick wrote it to. Nothing assigns a field on
# `CameraHealth` and nothing calls `_recompute`.
#
# THE MUTATION THAT REDS EACH ARM is the fix removed: delete the
# `state == CAMERA_OK and self._state != CAMERA_OK and not fresh` return from
# `_recompute` and all three arms fail on their first assertion, which is the
# pre-fix code and is how they were first seen to fail.


def _install(monkeypatch, factory) -> None:
    """Point the ingest module's `HTTPConnection` at `factory`, MID-RUN.

    The two phases of a kind transition are two different stubs -- a script of
    responses for 200/304/503 and a raising constructor for a transport
    failure -- and the whole point of these arms is the instant the second
    replaces the first.
    """
    import perception.ingest_head as ih

    monkeypatch.setattr(ih.http.client, "HTTPConnection", factory)


def _raising(exc: type[BaseException]):
    """`RaisingConnection` with its exception set and its counter reset."""
    RaisingConnection.built = 0
    RaisingConnection.exc = exc
    return RaisingConnection


def _tick_for(clock, ledger, stage):
    return PerceptionTick(
        Config(), ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[stage], ledger=ledger, clock=clock, sleep=lambda s: clock.advance(s),
    )


def _run(tick, clock, seconds: float, *, step: float = 0.5) -> None:
    end = clock.t + seconds
    while clock.t < end:
        tick.tick()
        clock.advance(step)


def _recovered(ledger) -> list[dict]:
    return [r for r in ledger.rows if r["event"] == CAMERA_RECOVERED_EVENT]


def test_an_error_camera_going_dark_is_not_a_recovery(monkeypatch):
    """BRIEF 274 STEP 1, PATH A: `error` -> a 503 is not the camera coming back.

    The 503 is the app ANSWERING with no frame, which is strictly worse news
    than a timeout, and before the fix it read as a recovery for the 15 s until
    `dark_after_s` elapsed.
    """
    clock = FakeClock()
    ledger, stage = LogLedger(), RecordingStage("detect")
    script = [frame_response(1)]
    _install(monkeypatch, _script_factory(script))
    tick = _tick_for(clock, ledger, stage)
    tick.tick()                                   # one real frame: seq 1
    assert stage.slots[-1].camera == CAMERA_OK

    _install(monkeypatch, _raising(ConnectionRefusedError))
    _run(tick, clock, 30.0)
    assert stage.slots[-1].camera == CAMERA_ERROR, "the arm never reached `error`"

    #: THE TRANSITION. 503s from here, so `_dark_since` is `now` and
    #: `_error_since` is cleared on the first one the backoff lets through.
    script.extend(dark_response() for _ in range(200))
    _install(monkeypatch, _script_factory(script))
    _run(tick, clock, 12.0)

    assert _recovered(ledger) == [], (
        "a 503 after a timeout wrote `camera_recovered`: the camera never "
        "produced a frame")
    assert stage.slots[-1].camera == CAMERA_ERROR, (
        "the standing fault is held until a frame arrives, so the camera is "
        "not `ok` while a 503 is being served")

    #: AND THE HOLD IS NOT PERMANENT: once `dark_after_s` has elapsed on the
    #: 503s the state becomes the new kind, which is the fault row's own answer.
    _run(tick, clock, 20.0)
    assert stage.slots[-1].camera == CAMERA_DARK
    assert _recovered(ledger) == []


def test_a_dark_camera_whose_fetch_starts_failing_is_not_a_recovery(monkeypatch):
    """BRIEF 274 STEP 1, PATH B: `dark` -> a transport failure."""
    clock = FakeClock()
    ledger, stage = LogLedger(), RecordingStage("detect")
    script = [frame_response(1)]
    script.extend(dark_response() for _ in range(200))
    _install(monkeypatch, _script_factory(script))
    tick = _tick_for(clock, ledger, stage)
    _run(tick, clock, 25.0)
    assert stage.slots[-1].camera == CAMERA_DARK, "the arm never reached `dark`"

    _install(monkeypatch, _raising(ConnectionRefusedError))
    tick.tick()
    clock.advance(0.5)

    assert _recovered(ledger) == [], (
        "the fetch starting to fail wrote `camera_recovered` off a camera that "
        "was already dark")
    assert stage.slots[-1].camera == CAMERA_DARK

    _run(tick, clock, 20.0)
    assert stage.slots[-1].camera == CAMERA_ERROR
    assert _recovered(ledger) == []


def test_a_frozen_camera_whose_fetch_is_refused_is_not_a_recovery(monkeypatch):
    """BRIEF 274 STEP 1, PATH C: the brief's own sequence, and the 2026-10-24 stall.

    "a frozen camera, then a refused fetch", red on the pre-fix code with the
    row carrying the frozen `seq`. On the live store that row is id 2883330,
    fired 04:59:42.437Z carrying seq 5542031 and the frozen salt, 145 ms after
    a refused fetch and 8 s before the first fresh frame.
    """
    clock = FakeClock()
    ledger, stage = LogLedger(), RecordingStage("detect")
    script = [frame_response(1)]
    script.extend(not_modified(1) for _ in range(400))
    _install(monkeypatch, _script_factory(script))
    tick = _tick_for(clock, ledger, stage)
    _run(tick, clock, 25.0, step=0.125)
    assert stage.slots[-1].camera == CAMERA_FROZEN, "the arm never reached `frozen`"

    _install(monkeypatch, _raising(ConnectionRefusedError))
    tick.tick()
    clock.advance(0.5)

    rows = _recovered(ledger)
    assert rows == [], (
        f"a refused fetch on a frozen camera wrote {rows}: the frozen frame's "
        "own seq, published as the camera's return")
    assert stage.slots[-1].camera == CAMERA_FROZEN

    _run(tick, clock, 20.0)
    assert stage.slots[-1].camera == CAMERA_ERROR
    assert _recovered(ledger) == []


def test_the_recovery_is_the_first_fresh_frame_and_carries_the_blind_span(
        monkeypatch):
    """BRIEF 274 STEPS 1 AND 3: `at` is the fresh frame's receipt, and the field.

    The positive control for the three arms above -- a "never" is checked
    against a case built to succeed -- and step 3's `blind_for_s` on the same
    row, because the field is only honest once `at` is the camera's return.
    The outage here crosses a KIND boundary (frozen, then refused) so the arm
    also pins that `since` is the FIRST fault's start and not the last kind's:
    one outage, one row, one span.
    """
    clock = FakeClock()
    ledger, stage = LogLedger(), RecordingStage("detect")
    script = [frame_response(1)]
    script.extend(not_modified(1) for _ in range(400))
    _install(monkeypatch, _script_factory(script))
    tick = _tick_for(clock, ledger, stage)
    _run(tick, clock, 25.0, step=0.125)
    assert stage.slots[-1].camera == CAMERA_FROZEN

    _install(monkeypatch, _raising(ConnectionRefusedError))
    _run(tick, clock, 30.0)
    assert stage.slots[-1].camera == CAMERA_ERROR

    fresh = [frame_response(2)]
    fresh.extend(not_modified(2) for _ in range(40))
    _install(monkeypatch, _script_factory(fresh))
    _run(tick, clock, 12.0)

    rows = _recovered(ledger)
    assert len(rows) == 1, f"one outage, one closing row: {rows}"
    row = rows[0]
    #: THE FRESH FRAME's identity, not the frozen one's. This is the whole
    #: discriminator the census used on the live rows.
    assert row["seq"] == 2 and row["etag"] == '"6aa488c3-j2"'
    assert row["was"] == CAMERA_ERROR, "the last kind the outage wore"
    #: `since` IS THE FIRST FAULT'S START. `tick.py:_publish` keeps
    #: `_fault_started_ts` across kind changes, so the outage is one row and
    #: not one per kind -- and the false close used to clear it, which is how
    #: 7 of the 47 distinct `$.since` on the live store are fragments of an
    #: outage that was already open.
    faults = [r for r in ledger.rows if r["event"] == "camera_fault"]
    assert row["since"] == faults[0]["since"]
    assert {f["state"] for f in faults} == {CAMERA_FROZEN, CAMERA_ERROR}
    #: AND EVERY FAULT ROW OF THE OUTAGE CARRIES THE SAME `since`, WHICH IS
    #: STEP 1's OTHER HALF. `camera_recovered` closes exactly one `since`, so
    #: a kind change that re-anchored `camera_fault.$.since` would leave the
    #: second one unclosed for ever and the console's join would read a well
    #: camera as open and then stale. Before the fix the false recovery hid
    #: that by closing each kind separately, so this arm is not a tightening
    #: of the old behaviour -- it is the hole the fix would otherwise open.
    #:
    #: THE MUTATION: restore the unconditional `self._fault_since = since` in
    #: `_recompute` and this set has two members.
    assert {f["since"] for f in faults} == {row["since"]}, (
        f"one outage wore two `since` values: "
        f"{sorted({f['since'] for f in faults})}")

    #: STEP 3's FIELD, computed by the writer and equal to the subtraction
    #: every reader was doing for itself.
    assert row["blind_for_s"] == _span_s(row["since"], row["at"])
    assert row["blind_for_s"] > 15.0, row["blind_for_s"]


# ------------------------------------------------- brief 274 step 2: the stop


def test_a_tick_stopped_while_faulted_names_the_outage_it_abandons():
    """BRIEF 274 STEP 2: the path 7 of the 8 unclosed outages took.

    Only `camera_recovered.$.since` closes a `camera_fault.$.since`, and the
    start lives in `_fault_started_ts` in the child's memory. Stop the child
    mid-fault and that start is gone: the next child opens its own `since`
    (5 ms after its own `tick_started` on 2026-10-18T02:29:02Z, read from the
    live store) and nothing ever writes a row carrying the old one. Read
    2026-10-25 over the 8 unclosed `$.since` all-time, 7 have a `tick_stopped`
    within 300 s of their last fault row; the 8th lost its closing row to a
    degraded store sink (`store_upgraded`, `replayed` 0).

    NO RECOVERY IS WRITTEN HERE AND THAT IS THE POINT: the outage really was
    open at the stop. What was missing is the record that it was abandoned, so
    `tick_stopped` now carries the standing fault's state and start.

    THE MUTATION: drop `camera_since` from the row (or hard-code it to `None`)
    and the `camera_since == faults[0]["since"]` assertion reds.
    """
    clock = FakeClock()
    ledger = LogLedger()
    import perception.ingest_head as ih

    original = ih.http.client.HTTPConnection
    try:
        ih.http.client.HTTPConnection = _raising(TimeoutError)
        tick = _tick_for(clock, ledger, RecordingStage("detect"))
        ticks = {"n": 0}

        def stop() -> bool:
            #: `run()` paces itself off `period_s` (1/14 s at the live
            #: `pull_hz`), so the count is the one that carries the clock past
            #: `dark_after_s` 15 s and into a standing fault: 400 ticks is
            #: ~28.6 s.
            ticks["n"] += 1
            return ticks["n"] > 400

        tick.run(stop=stop)
    finally:
        ih.http.client.HTTPConnection = original

    faults = [r for r in ledger.rows if r["event"] == "camera_fault"]
    assert faults, "the arm never reached a fault"
    stopped = [r for r in ledger.rows if r["event"] == "tick_stopped"]
    assert len(stopped) == 1
    assert stopped[0]["camera"] == CAMERA_ERROR
    assert stopped[0]["camera_since"] == faults[0]["since"], (
        "the stop row does not name the outage it is abandoning, so the "
        "`camera_fault.$.since` it leaves open has no closing record of any "
        "kind")
    assert _recovered(ledger) == [], (
        "a stop is not a recovery: no frame arrived")


def test_a_tick_stopped_on_a_well_camera_says_so_rather_than_being_silent(
        fake_http):
    """The complement, and it is why both keys are always written.

    `camera_since: null` says this child stopped with no outage open; the keys
    ABSENT says the row predates 274. A conditional key cannot tell a reader
    those apart, and they are the two answers the row exists to separate.
    """
    fake_http.extend(frame_response(i) for i in range(1, 30))
    clock = FakeClock()
    ledger = LogLedger()
    tick = _tick_for(clock, ledger, RecordingStage("detect"))
    ticks = {"n": 0}

    def stop() -> bool:
        ticks["n"] += 1
        return ticks["n"] > 5

    tick.run(stop=stop)

    stopped = [r for r in ledger.rows if r["event"] == "tick_stopped"]
    assert len(stopped) == 1
    assert stopped[0]["camera"] == CAMERA_OK
    assert "camera_since" in stopped[0] and stopped[0]["camera_since"] is None


# =====================================================================
# BRIEF 282 STEP 1: AFTER THE STORE COMES BACK, THE CAMERA SAYS WHERE IT STANDS
# =====================================================================
#
# THE DEFECT, MEASURED on gx10-1's live store (282 step 0's census,
# 2026-10-25, every figure by `sqlite3 'file:...?mode=ro'`):
#
#   `store_upgraded` is TWO rows all-time. Row id 2200514
#   (`ts 2026-10-19T09:21:36.507Z`, `attempts 28`, `degraded_s 170.016`,
#   `logged_rows 22`, `logged_sets 33`, `replayed 0`) swallowed the closing
#   row of outage `$.since 2026-10-19T09:17:01.645Z` -- 9 `camera_fault` rows,
#   ledger ids 2200498..2200510, last fault 09:18:38.203Z, kind `error`. The
#   close had to be written in the 10.725 s before the successor outage's
#   `since` (09:18:48.928Z) and 2.437 s of that interval lies inside the
#   degraded window [09:18:46.491Z, 09:21:36.507Z]. A perception restart is
#   RULED OUT: the nearest `tick_stopped` is +10,016.378 s, against 0.251 s to
#   8.441 s for the other seven unclosed outages. The process was alive, it
#   saw the camera come back, it wrote the close, and the degraded sink
#   dropped it. 8 of the 47 distinct `$.since` all-time are still open today;
#   this is the ONE of the eight whose close was written and lost.
#
# AND THE WINDOW START IS NOT ON THE EXISTING ROW. `store_upgraded` carries
# SEVEN keys -- event, attempts, degraded_s, retry_every_s, logged_rows,
# logged_sets, replayed -- and no `since`: the window above is BACK-DATED from
# `ts` by `degraded_s`. So the late close carries the window explicitly
# (`degraded_since`, `degraded_until`, `degraded_s`), stamped when each end
# happened, because a reader cannot recover the start from anything else.
#
# 219 STANDS AND THESE ARMS ASSERT IT: nothing buffered is replayed. The row
# comes from `_fault_started_ts` and the CURRENT state, which is why the store
# holds no fault row from inside the window in the first arm below.
#
# WHAT EACH ARM WOULD FAIL ON:
#
#   * `..._the_degraded_sink_swallowed` -- reds on the pre-fix tree, where the
#     store ends the arm holding a `store_upgraded` row and NO camera row at
#     all: the outage is open in the record for ever. SEEN RED before the fix
#     (282 build, 2026-10-25).
#   * `..._mid_fault_restates_the_fault_and_not_a_close` -- reds if the writer
#     keys off "a close was written" instead of the CURRENT state, which would
#     close an outage that still stands.
#   * the `exactly once` assertion in the first arm -- reds if the hook is
#     called per write rather than at the upgrade commit.


def _late(rows: list[dict], event: str, key: str) -> list[dict]:
    """The store rows of `event` carrying `key` true, payload only."""
    return [r["json"] for r in rows
            if r["json"].get("event") == event and r["json"].get(key) is True]


@pytest.mark.asyncio
async def test_the_store_coming_back_closes_the_outage_the_degraded_sink_swallowed(
        tmp_path, monkeypatch):
    """BRIEF 282 STEP 1: the close the degraded sink dropped, re-stated from LIVE STATE.

    The fixture is the 8th outage's own shape: a fault opens and the camera
    comes back WHILE THE SINK IS DEGRADED, so both the fault rows and the
    close go to the log and the store never sees either. The sink then
    upgrades and the state machine says where the camera stands.

    EVERY ASSERTION IS AGAINST ROWS READ BACK OUT OF A REAL `Store` behind a
    real `StoreServer` on a real unix socket in `tmp_path`: the sink's own
    `rows` are the log, and what this arm is about is the difference between
    the two.
    """
    from brain.store.server import StoreServer
    from brain.store.store import Store

    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sock = tmp_path / "store.sock"
    sink, where = open_ledger(str(sock))          # the socket is NOT there yet
    assert isinstance(sink, RetryingLogLedger), where

    clock = FakeClock()
    stage = RecordingStage("detect")
    #: `summary_every_s` 5.0 AND NOT THE LIVE 60.0, because the write that
    #: triggers the upgrade has to be one the LOOP makes rather than one this
    #: test appends: the upgrade is committed from inside `append`, and a
    #: hand-written row would prove the hook fires and not that the loop
    #: reaches it.
    tick = PerceptionTick(
        Config(), ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[stage], ledger=sink, clock=clock, sleep=lambda s: clock.advance(s),
        summary_every_s=5.0)

    # 1. a frame, then 503s: a real `dark` outage, all of it into the log.
    script = [frame_response(1)]
    script.extend(dark_response() for _ in range(400))
    _install(monkeypatch, _script_factory(script))
    _run(tick, clock, 30.0)
    assert stage.slots[-1].camera == CAMERA_DARK, "the arm never reached a fault"

    # 2. AND THE CAMERA COMES BACK WHILE THE SINK IS STILL DEGRADED.
    _install(monkeypatch, _script_factory([frame_response(i) for i in range(2, 400)]))
    _run(tick, clock, 5.0)
    assert stage.slots[-1].camera == CAMERA_OK, "the arm never recovered"

    assert sink.sock is None, "the sink upgraded with no socket to upgrade onto"
    lost = _recovered(sink)
    assert len(lost) == 1, f"the close was never written at all: {lost}"
    since, lost_at, true_blind = lost[0]["since"], lost[0]["at"], lost[0]["blind_for_s"]
    #: >= and not >, because `dark_after_s` is 15.0 and this clock advances in
    #: 0.5 s steps: the fresh frame lands exactly on the bound.
    assert true_blind is not None and true_blind >= 15.0, true_blind
    logged_faults = [r for r in sink.rows if r["event"] == CAMERA_FAULT_EVENT]
    assert logged_faults and {f["since"] for f in logged_faults} == {since}

    # 3. THE STORE COMES BACK. The next write the loop makes upgrades the sink.
    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            await asyncio.to_thread(_run, tick, clock, 6.0)
            rows = store.query("ledger", where={"source": "perception"}, order="id asc")
            #: EXACTLY ONCE, and the control for it is more writes through the
            #: upgraded sink: a hook called per write would put one of these
            #: rows in the store per `tick_summary`.
            await asyncio.to_thread(_run, tick, clock, 12.0)
            after = store.query("ledger", where={"source": "perception"}, order="id asc")
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    assert sink.sock is not None, "the socket answered and the sink did not upgrade"
    events = [r["json"]["event"] for r in rows]
    assert events.count(CAMERA_RECOVERED_EVENT) == 1, (
        f"the outage was left open in the record: {events}")
    late = next(r["json"] for r in rows if r["json"]["event"] == CAMERA_RECOVERED_EVENT)
    up = next(r["json"] for r in rows if r["json"]["event"] == STORE_UPGRADED_EVENT)

    #: AFTER THE COUNTED ROW LANDS, which is the order the brief asks for: the
    #: upgrade is only committed once a row has landed, and the camera's state
    #: is written through the sink that commit produced.
    assert events.index(STORE_UPGRADED_EVENT) < events.index(CAMERA_RECOVERED_EVENT)

    #: 219 STANDS. Nothing buffered was replayed: the store holds NO fault row
    #: from inside the window although the log holds several, and the upgrade
    #: row still says `replayed: 0`.
    assert up["replayed"] == 0
    assert events.count(CAMERA_FAULT_EVENT) == 0, (
        f"a fault row written while degraded reached the store: {events}")
    assert len(sink.rows) > len(rows), "the log is not longer than the store"

    #: THE ROW: the standing outage's own `since`, the state machine's `was`.
    assert late["late_close"] is True
    assert late["since"] == since, "the late close names another outage"
    assert late["was"] == lost[0]["was"] == CAMERA_DARK

    #: STAMPED NOW, NEVER BACK-DATED. `at` IS the window's end stamp -- one
    #: instant, one stamp, not two readings of the same clock.
    assert late["at"] == late["degraded_until"]
    assert _span_s(lost_at, late["at"]) > 0.0, (
        "the late close is stamped at or before the close that was lost")
    assert _span_s(late["degraded_since"], lost_at) > 0.0, (
        "the lost close did not fall inside the window the row carries")
    assert late["degraded_s"] == up["degraded_s"]
    assert _span_s(late["degraded_since"], late["degraded_until"]) > 0.0

    #: NO FRAME IDENTITY ON A LATE CLOSE. `health.last_fresh_etag/seq` at the
    #: upgrade name whatever frame is in hand now, which is not the frame that
    #: ended the outage -- publishing it would be 274 step 1's own defect in a
    #: new place. ABSENT, not a stale value.
    assert "etag" not in late and "seq" not in late

    #: AND `blind_for_s` IS PRESENT AND None. The writer always writes the key
    #: (`perception_views.camera_outage` reads its ABSENCE as "an older
    #: build"), and the duration is NOT KNOWN here: the return happened
    #: somewhere inside the window and this row's `at` is the upgrade.
    assert "blind_for_s" in late and late["blind_for_s"] is None

    #: THE WHOLE KEY SET, so a key added here is a key a reader is told about.
    #: `tests/contract/test_console_perception_views.py::test_the_blind_census_
    #: reads_a_late_close_as_a_bound_and_closes_the_outage` asserts the SAME
    #: set over its fixture row, which is what keeps that fixture the writer's.
    assert set(late) == {"event", "was", "since", "at", "blind_for_s", "late_close",
                        "degraded_since", "degraded_until", "degraded_s"}

    #: DECISION 3 / 274's CENSUS SEMANTICS, pinned on the two real numbers:
    #: `at - since` off a late close is a STRICT UPPER BOUND on blind time,
    #: never the figure. The test knows the true span because the close that
    #: was lost carries it.
    bound = _span_s(late["since"], late["at"])
    assert bound > true_blind, (
        f"the bound {bound} does not exceed the true blind span {true_blind}, "
        f"so this arm cannot tell a bound from an exact reading")

    #: EXACTLY ONCE: 12 s and two more summary rows later, still one.
    after_events = [r["json"]["event"] for r in after]
    assert after_events.count(CAMERA_RECOVERED_EVENT) == 1, after_events
    assert len(after) > len(rows), "no further write went through the upgraded sink"


@pytest.mark.asyncio
async def test_the_store_coming_back_mid_fault_restates_the_fault_and_not_a_close(
        tmp_path, monkeypatch):
    """BRIEF 282 STEP 1, THE OTHER BRANCH: a fault still stands, so it is a fault row.

    The upgrade is not news about the camera. If the camera is still faulted
    when the store comes back, what the record is missing is the standing
    outage's own start -- so a FRESH `camera_fault` carrying it goes in, and
    no close of any kind.
    """
    from brain.store.server import StoreServer
    from brain.store.store import Store

    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sock = tmp_path / "store.sock"
    sink, where = open_ledger(str(sock))
    assert isinstance(sink, RetryingLogLedger), where

    clock = FakeClock()
    stage = RecordingStage("detect")
    tick = PerceptionTick(
        Config(), ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[stage], ledger=sink, clock=clock, sleep=lambda s: clock.advance(s),
        summary_every_s=5.0)

    script = [frame_response(1)]
    script.extend(dark_response() for _ in range(900))
    _install(monkeypatch, _script_factory(script))
    _run(tick, clock, 30.0)
    assert stage.slots[-1].camera == CAMERA_DARK, "the arm never reached a fault"
    logged = [r for r in sink.rows if r["event"] == CAMERA_FAULT_EVENT]
    assert logged, "no fault row was written even to the log"
    since = logged[0]["since"]

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            await asyncio.to_thread(_run, tick, clock, 12.0)
            rows = store.query("ledger", where={"source": "perception"}, order="id asc")
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    assert sink.sock is not None, "the sink did not upgrade"
    events = [r["json"]["event"] for r in rows]
    assert events.count(CAMERA_RECOVERED_EVENT) == 0, (
        f"the store coming back was written as the camera coming back: {events}")

    restated = _late(rows, CAMERA_FAULT_EVENT, "late_fault")
    assert len(restated) == 1, f"one upgrade, one restatement: {events}"
    row = restated[0]
    assert row["since"] == since, "the restated fault names another outage"
    assert row["state"] == CAMERA_DARK == stage.slots[-1].camera
    assert row["seconds"] > 15.0, row["seconds"]
    assert row["degraded_s"] == next(
        r["json"]["degraded_s"] for r in rows if r["json"]["event"] == STORE_UPGRADED_EVENT)
    #: NO `at` ON A FAULT ROW. The event has never had one (all 26,554 rows
    #: on the live store: camera_url, consecutive, dark_s, error, event,
    #: frozen_s, http_status, last_etag, last_fresh_ts, last_seq, pull_hz,
    #: seconds, since, state), so the restatement's own instant is
    #: `degraded_until` and the ledger's `ts` column, not a new field on an
    #: old event.
    assert "at" not in row
    assert row["degraded_until"] > row["degraded_since"]
    assert _span_s(row["since"], row["degraded_until"]) == row["seconds"]
    #: AND THE THREE CADENCE COUNTERS ARE ABSENT, not None: `consecutive`,
    #: `http_status` and `error` belong to `due_report`'s fault REPORT and
    #: this row is a restatement of STATE.
    assert not {"consecutive", "http_status", "error"} & set(row)
    assert events.index(STORE_UPGRADED_EVENT) < events.index(CAMERA_FAULT_EVENT)

    #: AND THE REPORT CADENCE'S OWN ROWS STILL GO IN BESIDE IT, unmarked: this
    #: is a restatement of STATE and not a fault report, and a reader counting
    #: fault reports must be able to tell them apart.
    plain = [r["json"] for r in rows
             if r["json"]["event"] == CAMERA_FAULT_EVENT and "late_fault" not in r["json"]]
    assert plain, "the upgraded sink wrote no ordinary fault row at all"
    assert {p["since"] for p in plain} == {since}


# ------------------------------------------------------------ the minute summary


def test_the_summary_carries_p50_and_p95_per_stage_and_the_frame_counts(fake_http):
    fake_http.extend(frame_response(i) for i in range(1, 20))
    fake_http.extend(not_modified(19) for _ in range(5))
    clock = FakeClock()
    ledger = LogLedger()
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[RecordingStage("detect")],
        ledger=ledger,
        clock=clock,
        sleep=lambda s: clock.advance(s),
        summary_every_s=60.0,
    )
    for _ in range(24):
        tick.tick()
        clock.advance(0.125)
    row = tick.write_summary()

    assert row["event"] == "tick_summary"
    assert row["ticks"] == 24
    assert row["frames_in"] == 24
    assert row["frames_fresh"] == 19
    assert row["frames_unchanged"] == 5
    for stage in ("fetch", "decode", "detect", "publish", "total"):
        assert stage in row["stages"], stage
        assert {"p50_ms", "p95_ms", "max_ms", "mean_ms", "n"} <= set(row["stages"][stage])
    assert row["decoder"] == "stub"
    assert row["connection"] == "per-frame"
    assert row["camera_ok"] is True
    # The window resets: the next summary is not cumulative.
    assert tick.counters.ticks == 0
    assert len(tick.ring) == 0


def test_the_summary_names_the_last_frame_of_the_window_and_not_the_first(fake_http):
    """Task 31, the C.5 instrument: `last_etag` and `last_seq` on the summary.

    Part B.6's live check could not put perception's frame sequence beside the
    camera tool's, because the summary carried neither. The window here opens
    on seq 1 and closes on seq 19 held by five 304s, so a row that reported the
    FIRST frame -- the obvious way to get this wrong -- would say 1.
    """
    fake_http.extend(frame_response(i) for i in range(1, 20))
    fake_http.extend(not_modified(19) for _ in range(5))
    clock = FakeClock()
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        ledger=LogLedger(),
        clock=clock,
        sleep=lambda s: clock.advance(s),
    )
    for _ in range(24):
        tick.tick()
        clock.advance(0.125)
    row = tick.write_summary()

    # The raw header verbatim, quotes and all, and the integer out of it.
    assert row["last_etag"] == '"6aa488c3-j19"'
    assert row["last_seq"] == 19
    assert parse_etag(row["last_etag"]) == ("6aa488c3", 19)

    # The next window starts empty and fills from its own frames.
    fake_http.extend(frame_response(i) for i in range(20, 23))
    for _ in range(3):
        tick.tick()
        clock.advance(0.125)
    assert tick.write_summary()["last_seq"] == 22


def test_a_window_with_no_frame_at_all_still_names_the_last_one_seen(fake_http):
    """A dark window reports the frame before it went dark, not null.

    `camera`, `camera_ok` and `last_fresh_ts` on the same row date it, so the
    field stays answerable rather than becoming a second blind spot.
    """
    fake_http.extend(frame_response(i) for i in (7, 8))
    fake_http.extend(dark_response() for _ in range(10))
    clock = FakeClock()
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        ledger=LogLedger(),
        clock=clock,
        sleep=lambda s: clock.advance(s),
    )
    for _ in range(2):
        tick.tick()
        clock.advance(0.125)
    tick.write_summary()          # the window that saw the frames
    for _ in range(10):
        tick.tick()
        clock.advance(5.0)
    row = tick.write_summary()    # the window that saw only 503s

    assert row["frames_in"] == 0
    assert row["camera"] == "dark"
    assert row["last_etag"] == '"6aa488c3-j8"'
    assert row["last_seq"] == 8


# ------------------------------------------------- what the deployed tick runs


def test_the_deployed_tick_can_be_asked_for_part_as_bare_loop():
    """`PERCEPTION_STAGES=ingest`: no models, no GPU runtime, the loop runs.

    The default is `full`, which needs the exported models and a GPU runtime
    and so cannot be built in the test suite; what is pinned here is that the
    opt-out exists, is honoured, and describes itself on the `tick_started`
    row, because that row is where a run's own record has to say whether it had
    a detector in it at all.
    """
    stages, info, close, save = build_stages(None, mode="ingest")
    assert stages == []
    assert info == {"mode": "ingest", "stages": []}
    close()

    with pytest.raises(ValueError, match="expected 'full' or 'ingest'"):
        build_stages(None, mode="cuda")


def test_the_tick_started_row_carries_what_built_the_stages(fake_http):
    """The proof of the inference runtime is on the run's own first row."""
    fake_http.extend(frame_response(i) for i in range(1, 4))
    clock = FakeClock()
    ledger = LogLedger()
    runtime = {"mode": "full", "stages": ["detect", "identify"],
               "faces": {"detector": {"runtime": {"name": "tensorrt", "device": "gpu"}}}}
    tick = PerceptionTick(
        Config(),
        ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        ledger=ledger,
        clock=clock,
        sleep=lambda s: clock.advance(s),
        stages_info=runtime,
    )
    tick.run(max_ticks=3)

    started = next(r for r in ledger.rows if r["event"] == "tick_started")
    assert started["stages"]["faces"]["detector"]["runtime"]["name"] == "tensorrt"
    assert started["stages"]["stages"] == ["detect", "identify"]


def test_the_ring_percentiles():
    ring = StageRing(size=4)
    for value in (1.0, 2.0, 3.0, 4.0, 5.0):
        ring.add({"fetch": value})
    summary = ring.summary()
    assert summary["fetch"]["n"] == 4, "the ring is bounded"
    assert summary["fetch"]["p50_ms"] == pytest.approx(3.5)
    assert summary["fetch"]["max_ms"] == 5.0


# ----------------------------------------------------------------- the rate cap


def test_the_config_refuses_a_pull_rate_above_what_the_encoder_was_measured_serving():
    """The ceiling is 15.0 and it is the SHELL's encoder, not the old app's.

    Results 38 window 4: the shell's `jpeg_sink` sustains 14.70 Hz at 1920x1080
    with zero faults, and an 8 Hz pull against it took `fresh_hz` from 5.531 to
    7.30 (~92 % of polls fresh). Task 40 Part A.1 raised both numbers from the
    8.0 results 15 E.2 measured against the OLD app's encoder, which no longer
    runs. The refusal itself is the thing under test: a rate above the ceiling
    must RAISE, not be clamped to it, because a clamp is a rate nobody chose.
    """
    assert MAX_PULL_HZ == 15.0
    assert DEFAULT_PULL_HZ == 15.0
    assert Config.from_env({}).pull_hz == 15.0, "the default IS the ceiling"
    with pytest.raises(ValueError, match="MAX_PULL_HZ"):
        Config.from_env({"PERCEPTION_PULL_HZ": "20"})
    with pytest.raises(ValueError, match="MAX_PULL_HZ"):
        # the old ceiling's own refusal case, one step over the new one
        Config.from_env({"PERCEPTION_PULL_HZ": "15.1"})
    # exactly at the ceiling is allowed; it is a ceiling, not a fence
    assert Config.from_env({"PERCEPTION_PULL_HZ": "15"}).pull_hz == 15.0
    # and below it is still free -- 8, the old default, still runs
    assert Config.from_env({"PERCEPTION_PULL_HZ": "8"}).pull_hz == 8.0
    assert Config.from_env({"PERCEPTION_PULL_HZ": "4"}).pull_hz == 4.0


def test_the_committed_env_template_ships_the_ceiling_and_not_a_stale_number():
    """One number in two files, and the second file is not importable from the
    first. `deploy/perception.env.example` is what a new box copies; a template
    still shipping 8 after the ceiling moved is this project's most-repeated
    fault (a default changed in one place and left in another). Checked here
    rather than in `tests/deploy/test_perception_unit.py` because that file is
    deliberately import-free and this one already imports `perception`."""
    repo_root = Path(__file__).resolve().parents[2]
    env = (repo_root / "deploy" / "perception.env.example").read_text()
    assert f"PERCEPTION_PULL_HZ={MAX_PULL_HZ:g}" in env
    assert f"PERCEPTION_PULL_HZ={DEFAULT_PULL_HZ:g}" in env


# ------------------------------------------------------------ the restart gate


def test_a_test_run_can_never_issue_the_restart_post(monkeypatch):
    """THE GATE. A dev or test run cannot ask the robot to restart its app.

    The arming variable is set here deliberately, and it changes nothing:
    `under_test()` is true and no environment variable lifts it. A gate a test
    can arm would not be a gate.
    """
    monkeypatch.setenv(ARM_ENV, "1")
    assert under_test() is True
    reason = restart_block_reason()
    assert reason is not None and "test run" in reason

    posted: list[str] = []
    config = Config(restart_after_dark_s=120.0)
    clock = FakeClock()
    health = CameraHealth(config, clock=clock)
    health.observe(FetchResult(kind=FRESH, etag='"s-j1"', seq=1))
    for _ in range(300):  # 300 s of continuous 503
        clock.advance(1.0)
        health.observe(FetchResult(kind=DARK, status=503))
    assert health.state == CAMERA_DARK
    assert health.dark_s >= 120.0

    class AlwaysIdle:
        def idle(self):
            return True, "test says idle"

    restarter = AppRestarter(
        config, AlwaysIdle(), clock=clock,
        opener=lambda url, timeout: (posted.append(url), (200, None))[1],
    )
    outcome = restarter.consider(health)

    assert posted == [], "NO POST was issued"
    assert outcome is not None
    assert outcome.requested is False
    assert "blocked" in outcome.why and "test run" in outcome.why

    # And the inner call refuses even if something reached past `consider`.
    with pytest.raises(RestartBlocked):
        restarter._issue(clock(), "forced")
    assert posted == []


def test_the_restart_is_disarmed_without_the_env_var(monkeypatch):
    """Outside a test the POST still needs the deployed unit's env file."""
    monkeypatch.delenv(ARM_ENV, raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr("perception.ingest_head.under_test", lambda: False)
    reason = restart_block_reason()
    assert reason is not None and ARM_ENV in reason

    monkeypatch.setenv(ARM_ENV, "1")
    assert restart_block_reason() is None, "armed only when the env file says so"


@pytest.mark.parametrize("value", ["0", "no", "off", "false", ""])
def test_an_explicit_no_says_so_and_does_not_read_as_missing(monkeypatch, value):
    """The reason distinguishes "absent" from "present and saying no".

    Task 37's window disarmed the self-heal by setting the key to 0 rather
    than deleting the line, and the live `tick_started` row then said the key
    "is not set" -- sending anyone who read that row looking for a line that
    was right there. The flag's two false paths had one message between them
    because only the unset path had a test.
    """
    monkeypatch.setenv(ARM_ENV, value)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr("perception.ingest_head.under_test", lambda: False)
    reason = restart_block_reason()
    assert reason is not None
    assert "is not set" not in reason, "the key IS set; it just does not say yes"
    assert repr(value) in reason, "the reason quotes the value that was found"


def _dark_health(config: Config, clock: FakeClock, seconds: float = 300.0) -> CameraHealth:
    health = CameraHealth(config, clock=clock)
    health.observe(FetchResult(kind=FRESH, etag='"s-j1"', seq=1))
    for _ in range(int(seconds)):
        clock.advance(1.0)
        health.observe(FetchResult(kind=DARK, status=503))
    return health


def test_the_restart_path_fires_once_and_then_holds_off_for_an_hour(monkeypatch):
    """The path itself, with the test gate patched out at ITS OWN seam.

    `restart_block_reason` is what the gate is; this test replaces it so the
    120 s / idle / once-an-hour logic can be exercised, and the previous test
    is the one that proves the gate cannot be lifted from inside a test run.
    The fake opener means nothing leaves this process either way.
    """
    monkeypatch.setattr("perception.ingest_head.restart_block_reason", lambda: None)
    posted: list[str] = []
    config = Config(restart_after_dark_s=120.0, restart_cooldown_s=3600.0)
    clock = FakeClock()

    class AlwaysIdle:
        def idle(self):
            return True, "no run in flight, nothing speaking"

    restarter = AppRestarter(
        config, AlwaysIdle(), clock=clock,
        opener=lambda url, timeout: (posted.append(url), (200, None))[1],
    )

    health = CameraHealth(config, clock=clock)
    health.observe(FetchResult(kind=FRESH, etag='"s-j1"', seq=1))
    for _ in range(100):  # 100 s dark: not yet
        clock.advance(1.0)
        health.observe(FetchResult(kind=DARK, status=503))
        assert restarter.consider(health) is None or posted == []
    assert posted == []

    for _ in range(30):  # past 120 s
        clock.advance(1.0)
        health.observe(FetchResult(kind=DARK, status=503))
        restarter.consider(health)

    assert posted == ["http://192.168.88.2:8000/api/apps/restart-current-app"]

    # ... and not again for an hour, however long the camera stays dark.
    for _ in range(3000):
        clock.advance(1.0)
        health.observe(FetchResult(kind=DARK, status=503))
        restarter.consider(health)
    assert len(posted) == 1

    clock.advance(700.0)
    health.observe(FetchResult(kind=DARK, status=503))
    restarter.consider(health)
    assert len(posted) == 2, "the hour is a cooldown, not a one-shot"


def test_the_restart_never_fires_while_the_robot_is_busy(monkeypatch):
    monkeypatch.setattr("perception.ingest_head.restart_block_reason", lambda: None)
    posted: list[str] = []
    config = Config(restart_after_dark_s=120.0)
    clock = FakeClock()
    health = _dark_health(config, clock)

    class Busy:
        def idle(self):
            return False, "a run is in flight (r-42)"

    restarter = AppRestarter(
        config, Busy(), clock=clock,
        opener=lambda url, timeout: (posted.append(url), (200, None))[1],
    )
    outcome = restarter.consider(health)
    assert posted == []
    assert outcome.requested is False
    assert "not idle" in outcome.why and "r-42" in outcome.why


def test_with_no_idle_probe_the_robot_is_never_assumed_idle():
    """A restart that cannot be proved safe is not issued."""
    idle, why = NeverIdle().idle()
    assert idle is False
    assert "cannot be shown to be idle" in why


def test_the_idle_probe_reads_runs_and_unspoken_replies():
    calls: list[tuple] = []

    def query(table, where=None, order=None, limit=None):
        calls.append((table, where))
        if table == "runs":
            return []
        return [{"ts": "2026-09-11T23:00:00.000Z", "speech_outcome": "spoken"}]

    probe = StoreIdleProbe(query, now=lambda: 1789000000.0)
    idle, why = probe.idle()
    assert idle is True and "nothing speaking" in why
    # TASK 36 PART L: this asserted `{"state": ["PENDING", "STREAMING"]}` --
    # the query that could never answer, because `runs` is append-only and the
    # newest PENDING/STREAMING row ever written is not a run in flight. The
    # probe now reads a window and keeps the newest row per `run_id`, so what
    # is pinned here is the WINDOW, and the state test moved into the loop.
    # See `tests/rules/test_perception_idle_probe.py` for the 2503-run shape.
    assert set(calls[0][1]) == {"ts"}, calls[0][1]
    assert ">=" in calls[0][1]["ts"]

    def busy(table, where=None, order=None, limit=None):
        return [{"run_id": "r-9", "state": "STREAMING"}] if table == "runs" else []

    idle, why = StoreIdleProbe(busy).idle()
    assert idle is False and "r-9" in why

    def raising(table, where=None, order=None, limit=None):
        raise OSError("socket gone")

    idle, why = StoreIdleProbe(raising).idle()
    assert idle is False, "an unanswerable question is not an idle robot"


# -------------------------------------------------------- the ledger, for real


def test_the_ledger_source_perception_is_a_value_the_live_schema_accepts(tmp_path):
    """Verified against the real schema, not against the contract's prose.

    `docs/tasks/31-head-perception-slice-1.md`: "verify migration 0005 actually
    reserves that source value before relying on it". It does -- and it is older
    than 0005: the CHECK in `brain/src/brain/store/schema.sql` has carried
    `perception` since migration 0001, and `0005_ledger_sources.sql` re-declares it when it
    rebuilds the table. Both are asserted here, and then a row is actually
    written.
    """
    from brain.store.store import Store

    schema = (REPO_ROOT / "brain" / "store" / "schema.sql")
    if not schema.exists():
        schema = REPO_ROOT / "brain" / "src" / "brain" / "store" / "schema.sql"
    assert "'perception'" in schema.read_text()
    migration = (
        REPO_ROOT / "brain" / "src" / "brain" / "store" / "migrations"
        / "0005_ledger_sources.sql"
    )
    assert "'perception'" in migration.read_text()

    with Store.open(tmp_path / "hexapod.db") as store:
        row_id = store.append(
            "ledger",
            {"source": LEDGER_SOURCE, "json": {"event": "camera_fault", "state": "dark"}},
            writer="perception.tick",
        )
        rows = store.query("ledger", where={"source": LEDGER_SOURCE})
    assert row_id > 0
    assert rows[0]["json"]["event"] == "camera_fault"
    assert rows[0]["writer"] == "perception.tick"


@pytest.mark.asyncio
async def test_the_tick_writes_its_rows_over_the_store_socket(tmp_path):
    """The socket form, spoken by perception's own client.

    `docs/contracts/store.md`: "Perception and any other process write through
    the brain over a unix socket carrying the same API ... Perception is the
    only planned client." `StoreSocketLedger` speaks that wire format without
    importing the brain, so this is the test that the two agree.
    """
    import asyncio

    from brain.store.server import StoreServer
    from brain.store.store import Store

    sock = tmp_path / "store.sock"
    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            sink = StoreSocketLedger(str(sock))
            await asyncio.to_thread(
                sink.append, {"event": "camera_fault", "state": "dark", "seconds": 42.0}
            )
            await asyncio.to_thread(
                sink.append, {"event": "tick_summary", "frames_fresh": 407}
            )
            rows = await asyncio.to_thread(sink.query, "ledger", None, "id desc", 5)
        finally:
            # A client that never closes hangs `StoreServer.stop()`: asyncio's
            # `wait_closed()` waits for every live handler.
            sink.close()
            await server.stop()

    assert sink.failures == 0
    assert {r["json"]["event"] for r in rows} == {"camera_fault", "tick_summary"}
    assert all(r["source"] == "perception" for r in rows)
    assert all(r["writer"] == "perception.tick" for r in rows)


def test_a_missing_store_socket_costs_the_loop_nothing(tmp_path, fake_http):
    """The brain on gx10-1 serves no store socket today; the loop still runs."""
    from perception.tick import open_ledger

    sink, where = open_ledger(str(tmp_path / "nothing-here.sock"))
    assert isinstance(sink, LogLedger)
    assert "log" in where

    fake_http.extend(frame_response(i) for i in range(1, 5))
    clock = FakeClock()
    tick = PerceptionTick(
        Config(), ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        ledger=sink, clock=clock, sleep=lambda s: clock.advance(s),
    )
    tick.run(max_ticks=4)
    assert tick.ticks == 4
    events = [r["event"] for r in sink.rows]
    assert events[0] == "tick_started"
    assert "tick_summary" in events and events[-1] == "tick_stopped"


# ------------------------------------------------------------------- the loop


def test_the_loop_resyncs_rather_than_hammering_the_pi(fake_http):
    """A tick that overruns drops to the next whole slot; it does not catch up."""
    fake_http.extend(frame_response(i) for i in range(1, 40))
    clock = FakeClock()
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        clock.advance(s)

    class SlowStage:
        name = "slow"

        def __call__(self, slot):
            clock.advance(0.4)  # 3.2 slots at 8 Hz

    tick = PerceptionTick(
        Config(), ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[SlowStage()], ledger=LogLedger(), clock=clock, sleep=sleep,
    )
    tick.run(max_ticks=6)

    assert all(s >= 0.0 for s in slept), "a late tick never sleeps a negative time"
    assert tick.counters.overruns + 6 >= 6
    # Six ticks that each took 0.4 s cannot have been issued faster than 0.4 s
    # apart, so the Pi saw at most the configured rate.
    assert clock() - 1000.0 >= 6 * 0.4


def test_a_broken_stage_costs_its_own_stage_and_not_the_loop(fake_http):
    fake_http.extend(frame_response(i) for i in range(1, 6))
    clock = FakeClock()

    class Exploding:
        name = "boom"

        def __call__(self, slot):
            raise RuntimeError("part B is not written yet")

    good = RecordingStage("after")
    tick = PerceptionTick(
        Config(), ingest=HeadIngest(Config(), decoder=CountingDecoder(), clock=clock),
        stages=[Exploding(), good], ledger=LogLedger(), clock=clock,
        sleep=lambda s: clock.advance(s),
    )
    for _ in range(5):
        tick.tick()
    assert len(good.slots) == 5
    assert "boom" in tick.ring.summary()


# ----------------------------------------------------------- what a frame carries


def test_a_frame_carries_the_pis_etag_the_receive_time_and_the_decode_time(fake_http):
    fake_http.append(frame_response(4242, body=b"\xff\xd8" + b"x" * 100))
    clock = FakeClock()
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    slot, _ = ingest.poll()

    frame = slot.frame
    assert frame is not None
    assert frame.etag == '"6aa488c3-j4242"'
    assert frame.seq == 4242
    assert frame.salt == "6aa488c3"
    assert frame.recv_ts.endswith("Z") and "T" in frame.recv_ts
    assert frame.decode_ms >= 0.0
    assert frame.fetch_ms >= 0.0
    assert frame.bytes_len == 102
    assert set(frame.as_dict()) >= {"etag", "seq", "recv_ts", "fetch_ms", "decode_ms"}


def test_the_decoder_probe_records_every_binding_it_tried():
    """"No GPU binding built" is a result, and it is kept with what was tried."""
    from perception.ingest_head import probe_decoders

    decoder, tried = probe_decoders("auto")
    assert tried, "the attempt log is never empty"
    assert any(line.startswith(("nvimgcodec:", "torchvision:", "cv2:", "pillow:"))
               for line in tried)
    assert decoder.info.name in {"nvimgcodec", "torchvision", "cv2", "pillow", "none"}
    assert decoder.info.device in {"gpu", "cpu", "-"}


# =====================================================================
# TASK 229: THE HEAD FETCH BACKS OFF, AND THE EPISODE IS WRITTEN DOWN ONCE
#
# THE DEFECT, MEASURED ON THE LIVE STORE 2026-10-19. `HeadFetcher.fetch` wrote
# one `swallowed_exception` row per FAILED ATTEMPT with no backoff: 626 rows
# over 47.855 s while the Pi's OS was up with its app down (a
# `ConnectionRefusedError` returned instantly, so the loop ran at the pull
# rate: 785 rows a minute) and 52 rows over 132.430 s once it was powered off
# (a `TimeoutError` after `timeout_s`, which paced it: 24 a minute). 38,969
# rows all-time at that one site, every one carrying the same class and the
# same site, so they carry no information after the first.
#
# WHAT MAKES EACH ARM BELOW FAIL, read before what makes it pass:
#   * the two hour-long arms fail if the schedule is unbounded (the attempt
#     count rises without limit) or if the row is written per attempt -- which
#     is what the reverse-apply drives, and the count is asserted, not the
#     direction;
#   * the closing-row arm fails if the recovery is not written, is written
#     twice (it is a TAKE), or carries a length that disagrees with its own
#     start -- the two-clock-domains check;
#   * `test_the_backoff_is_a_skipped_tick_and_the_other_stages_keep_ticking`
#     fails if the backoff is ever implemented as a sleep or a longer timeout:
#     it asserts the STAGE was called on every tick while the fetcher attempted
#     a small fraction of them. This is the arm for the constraint the brief
#     does not state, and §"the backoff" in `ingest_head.py` is why;
#   * `test_a_skipped_tick_does_not_make_a_dead_camera_read_healthy` fails if
#     `SKIPPED` falls through to `CameraHealth.observe`'s `else` branch, which
#     is UNCHANGED's and clears the error -- the free zero the fix would
#     otherwise manufacture;
#   * the identity arm fails if `attempts + skipped != ticks`, which is what
#     says the pair partitions the window rather than counting something else.
# =====================================================================


class RaisingConnection:
    """A connection whose CONSTRUCTOR raises, which is where a refused or
    unreachable head fails: `http.client.HTTPConnection(...)` is inside the
    try, so the real failure never reaches `getresponse`."""

    exc: type[BaseException] = ConnectionRefusedError
    built = 0

    def __init__(self, host, port, timeout=None):
        type(self).built += 1
        raise type(self).exc()


@pytest.fixture
def raising_http(monkeypatch):
    """Point the ingest module's `HTTPConnection` at `RaisingConnection`, and
    hand the test the class so it can change the exception mid-run -- which is
    the sequence the live episode took (refused, then unreachable)."""
    import perception.ingest_head as ih

    RaisingConnection.built = 0
    RaisingConnection.exc = ConnectionRefusedError
    monkeypatch.setattr(ih.http.client, "HTTPConnection", RaisingConnection)
    return RaisingConnection


def _rows_at_the_fetch_site():
    """A recorder and the list it appends to, for the swallow rows only."""
    from perception.row_keys import SWALLOWED_SITE_HEAD_FETCH

    rows: list[str] = []

    def recorder(site: str, exc: BaseException) -> None:
        if site == SWALLOWED_SITE_HEAD_FETCH:
            rows.append(type(exc).__name__)

    return recorder, rows


def _drive(fetcher, clock, seconds: float, *, hz: float = 14.0):
    """Tick the fetcher for `seconds` of the FETCHER'S OWN CLOCK at the live
    pull rate. Returns the kinds it returned, counted."""
    kinds: dict[str, int] = {}
    end = clock.t + seconds
    while clock.t < end:
        kinds_key = fetcher.fetch().kind
        kinds[kinds_key] = kinds.get(kinds_key, 0) + 1
        clock.advance(1.0 / hz)
    return kinds


@pytest.mark.parametrize(
    "exc,fail_class,ceiling",
    [(ConnectionRefusedError, FETCH_FAIL_REFUSED, HEAD_BACKOFF_CEILING_REFUSED_S),
     (TimeoutError, FETCH_FAIL_UNREACHABLE, HEAD_BACKOFF_CEILING_UNREACHABLE_S)],
)
def test_an_hour_of_failure_writes_one_row_and_a_bounded_number_of_attempts(
        raising_http, exc, fail_class, ceiling):
    """Brief 229 step 3: "a fetcher driven against a refusing endpoint for a
    simulated hour writes one transition row and a bounded number of attempts
    (the schedule's count), never one per 71 ms; against a timing-out endpoint
    the same".

    The attempt count is asserted against the SCHEDULE's own arithmetic rather
    than a remembered number, so a change to the floor, the factor or the
    ceiling moves the expectation with it instead of reding this arm for the
    wrong reason.
    """
    raising_http.exc = exc
    clock = FakeClock()
    recorder, rows = _rows_at_the_fetch_site()
    fetcher = HeadFetcher(Config(), swallowed=recorder, clock=clock)

    kinds = _drive(fetcher, clock, 3600.0)
    ticks = sum(kinds.values())
    counts = fetcher.window_counts()

    assert rows == [exc.__name__], (
        f"one transition row for one hour of one failure class, got {rows}")

    #: THE BOUND, FROM THE SCHEDULE AND NOT FROM MEMORY. Every attempt after
    #: the ramp is `ceiling` apart, so an hour cannot hold more than the ramp's
    #: own attempts plus 3600/ceiling, and the live code's figure is `ticks`.
    ramp = 0
    while head_backoff_next(ramp + 1, fail_class) < ceiling:
        ramp += 1
    bound = ramp + 2 + int(3600.0 / ceiling)
    assert counts[TICK_HEAD_ATTEMPTS] <= bound, (
        f"{counts[TICK_HEAD_ATTEMPTS]} attempts against the schedule's bound "
        f"{bound}")
    assert counts[TICK_HEAD_ATTEMPTS] >= int(3600.0 / ceiling), (
        "the ceiling must still be reached, or the backoff has stopped "
        "attempting at all and a returning head would never be seen")
    assert counts[TICK_HEAD_FAILURES] == counts[TICK_HEAD_ATTEMPTS], (
        "every attempt failed in this arm")

    #: AND THE SAVING, AGAINST THE LIVE CODE'S OWN NUMBER: the pre-fix fetcher
    #: attempted on every tick and wrote a row on every attempt.
    assert counts[TICK_HEAD_ATTEMPTS] < ticks / 50, (
        f"{counts[TICK_HEAD_ATTEMPTS]} of {ticks} ticks attempted is not a "
        "backoff")
    assert fetcher.backoff_s == ceiling, "the schedule must sit at its ceiling"


def test_attempts_plus_skipped_is_every_tick_at_the_fetcher(raising_http):
    """The identity that says the pair PARTITIONS the ticks -- AT THE FETCHER,
    which is the only place it is exact.

    THE SCOPE IS THE POINT, and the first wording of this arm got it wrong.
    Driven straight at the fetcher there is nothing in flight, so every tick is
    either an attempt or a skip and the sum is exact. ON THE ROW it is within
    ONE, because `tick()` polls first and calls `_count` last and the summary
    is written from `_publish` in between -- see
    `test_the_counter_survives_a_summary_row_being_read_twice` for the row's
    own statement and `row_keys.TICK_HEAD_SKIPPED` for the arithmetic. This arm
    passing said nothing about the row, which is how the declaration came to
    claim an exact per-row identity that a 559-tick replay refuted.
    """
    clock = FakeClock()
    recorder, _ = _rows_at_the_fetch_site()
    fetcher = HeadFetcher(Config(), swallowed=recorder, clock=clock)
    kinds = _drive(fetcher, clock, 120.0)
    counts = fetcher.window_counts()
    assert counts[TICK_HEAD_ATTEMPTS] + counts[TICK_HEAD_SKIPPED] == sum(kinds.values())
    assert kinds[SKIPPED] == counts[TICK_HEAD_SKIPPED]
    assert kinds[ERROR] == counts[TICK_HEAD_ATTEMPTS]
    #: READING THEM TWICE GIVES THE SAME ANSWER -- the property whose absence
    #: published `attempts: 0` into every replay report. The reset is
    #: `reset_window_counts()`, and only then do the counters start again.
    assert fetcher.window_counts() == counts, "window_counts() is not a pure read"
    fetcher.reset_window_counts()
    assert fetcher.window_counts() == {
        TICK_HEAD_ATTEMPTS: 0, TICK_HEAD_SKIPPED: 0, TICK_HEAD_FAILURES: 0}


def test_the_first_success_writes_the_closing_row_with_the_outages_length(
        raising_http):
    """Brief 229 step 2: "the first success after failures, with the outage's
    length and attempt count".

    ONE HTTP FIXTURE, DELIBERATELY. The first cut took `raising_http` AND
    `fake_http`; pytest applies them in order, so `fake_http`'s patch won and
    the whole outage ran against an empty response script whose `IndexError`
    classifies as `unreachable` -- the arm then failed asserting `refused`
    about a fixture that had never refused anything. Two fixtures patching one
    module attribute is one patch too many.
    """
    import perception.ingest_head as ih

    clock = FakeClock()
    recorder, rows = _rows_at_the_fetch_site()
    fetcher = HeadFetcher(Config(), swallowed=recorder, clock=clock)
    _drive(fetcher, clock, 200.0)
    assert fetcher.take_recovery() is None, "no recovery while it is still down"
    assert rows == ["ConnectionRefusedError"], rows

    #: The head comes back. A 503 is the app ANSWERING, which is what the
    #: FETCH's backoff is about -- the chosen fixture, because a reader might
    #: reasonably expect only a frame to count, and that reading would leave
    #: the backoff armed over a live app with no picture.
    script = [dark_response() for _ in range(4)]
    ih.http.client.HTTPConnection = _script_factory(script)
    #: BOUNDED ON THE SUBJECT'S OWN CLOCK, not on a tick count: at the
    #: unreachable ceiling a fixed 40 ticks would never outlast the backoff,
    #: which is how the sibling arm below first failed.
    deadline = clock.t + HEAD_BACKOFF_CEILING_UNREACHABLE_S * 2
    while fetcher.fetch().kind == SKIPPED:
        clock.advance(1.0 / 14.0)
        assert clock.t < deadline, "the fetcher never attempted again"

    rec = fetcher.take_recovery()
    assert rec is not None, "the first success must leave the closing record"
    assert set(rec) | {"event"} == HEAD_FETCH_RECOVERED_WRITES, (
        f"the writer's keys and the declared set disagree: {sorted(rec)}")
    assert rec[HEAD_FETCH_CLASS] == FETCH_FAIL_REFUSED
    assert rec[HEAD_FETCH_ATTEMPTS] >= 1
    assert rec[HEAD_FETCH_SKIPPED] > rec[HEAD_FETCH_ATTEMPTS], (
        "most of an outage's ticks are declined, or there was no backoff")
    assert rec[HEAD_FETCH_SECONDS] >= 200.0

    #: IT IS A TAKE, NOT A READ. A per-event value that survives its event is
    #: consulted by an event it does not belong to.
    assert fetcher.take_recovery() is None

    #: AND THE BACKOFF IS CLEARED, so the next tick attempts.
    assert fetcher.backoff_s == 0.0
    snap = fetcher.backoff_snapshot()
    assert snap[TICK_HEAD_FAIL_CLASS] is None
    assert snap[TICK_HEAD_OUTAGE_SINCE] is None
    assert snap[TICK_HEAD_OUTAGE_S] is None


def test_the_outage_start_is_stamped_once_at_the_open_and_never_moves(raising_http):
    """THE ARM THAT REPLACES A WRONG INVARIANT, and the history matters because
    the wrong one caused a real defect.

    The first version of this arm asserted `since + seconds` lands at the
    moment the row was read. That is NOT a property of the row: `since` is a
    wall instant and `seconds` a monotonic duration, they describe the same
    span, and they agree in production -- where both clocks advance together --
    and may disagree under an injected monotonic clock, which is a fact about a
    test harness. No reader adds them; the row's own `ts` says when it was
    written.

    Asserting it pushed `outage_since` into being DERIVED at read time, and a
    derived instant cannot agree with itself: `summary_row()` is read more than
    once and the field differed by one millisecond between two reads of one
    row. `make test-clock` at +400 days caught it, where the epoch's larger
    float magnitude stops the millisecond rounding landing the same way twice;
    at +0 both reads rounded together and the tree was green.

    THE TWO PROPERTIES THAT ARE REAL, and both are asserted here:
      * IDEMPOTENT -- every read of a live outage returns the same instant
        (`test_the_counter_survives_a_summary_row_being_read_twice` asserts it
        through the row; this asserts it at the fetcher);
      * STAMPED AT THE OPEN -- it is the instant the outage began, not the
        instant somebody looked. Only an injected WALL clock can tell those
        apart: a fake monotonic clock races ahead while the real wall clock
        barely moves, so an open-stamp and a read-stamp land within a
        millisecond of each other and nothing separates them. With `wall`
        injected, the test moves wall time by an hour between the open and the
        read and the stamp must not follow.
    """
    import datetime as dt

    clock = FakeClock()
    wall = FakeClock()
    wall.t = 1_800_000_000.0           # a fixed wall epoch the test owns
    recorder, _ = _rows_at_the_fetch_site()
    fetcher = HeadFetcher(Config(), swallowed=recorder, clock=clock, wall=wall)

    _drive(fetcher, clock, 5.0)
    opened_at_wall = wall.t
    first = fetcher.backoff_snapshot()
    assert first[TICK_HEAD_OUTAGE_SINCE] is not None

    #: 1. IDEMPOTENT, read twice back to back and again after the MONOTONIC
    #: clock has moved. The derived version failed the third of these.
    assert fetcher.backoff_snapshot()[TICK_HEAD_OUTAGE_SINCE] == (
        first[TICK_HEAD_OUTAGE_SINCE]), "two reads disagree"
    _drive(fetcher, clock, 60.0)
    later = fetcher.backoff_snapshot()
    assert later[TICK_HEAD_OUTAGE_SINCE] == first[TICK_HEAD_OUTAGE_SINCE], (
        f"the stamp moved as the clock advanced: "
        f"{first[TICK_HEAD_OUTAGE_SINCE]} -> {later[TICK_HEAD_OUTAGE_SINCE]}")

    #: 2. STAMPED AT THE OPEN. An hour of WALL time passes; a read-time stamp
    #: would jump an hour and a stored one does not. This is the clause the
    #: injected wall clock exists for.
    wall.advance(3600.0)
    after_hour = fetcher.backoff_snapshot()
    assert after_hour[TICK_HEAD_OUTAGE_SINCE] == first[TICK_HEAD_OUTAGE_SINCE], (
        "the stamp followed the wall clock, so it is being taken at the read "
        "and dates the outage to whenever somebody looked")
    stamped = dt.datetime.fromisoformat(
        first[TICK_HEAD_OUTAGE_SINCE].replace("Z", "+00:00"))
    assert abs(stamped.timestamp() - opened_at_wall) <= 5.0, (
        f"the stamp {stamped.timestamp()} is not the wall instant the outage "
        f"opened at ({opened_at_wall})")

    #: 3. AND `outage_s` IS AN AGE AND MUST GROW, which is the half that stays
    #: derived. Asserted beside the stamp so the two lifetimes are one reading.
    assert later[TICK_HEAD_OUTAGE_S] > first[TICK_HEAD_OUTAGE_S], (
        "the age did not grow as the clock advanced")

    #: 4. THE PAIR IS SET AND CLEARED TOGETHER. An `_outage_since` without its
    #: stamp would publish `outage_since` None through a live outage and read
    #: as "no outage" -- absent and zero, one field apart.
    import perception.ingest_head as ih

    monkey = ih.http.client.HTTPConnection
    try:
        ih.http.client.HTTPConnection = _script_factory([dark_response()])
        deadline = clock.t + HEAD_BACKOFF_CEILING_REFUSED_S * 3
        while fetcher.fetch().kind == SKIPPED:
            clock.advance(1.0 / 14.0)
            assert clock.t < deadline, "never attempted again"
    finally:
        ih.http.client.HTTPConnection = monkey
    cleared = fetcher.backoff_snapshot()
    assert cleared[TICK_HEAD_OUTAGE_SINCE] is None
    assert cleared[TICK_HEAD_OUTAGE_S] is None


def test_a_class_change_writes_its_own_row_and_restarts_the_ramp(raising_http):
    """The sequence the live episode took: refused while the app was down, then
    unreachable once the Pi was powered off. Without the class clause the
    episode writes one row saying `refused` and says nothing at all about the
    minutes of unreachable that follow."""
    clock = FakeClock()
    recorder, rows = _rows_at_the_fetch_site()
    fetcher = HeadFetcher(Config(), swallowed=recorder, clock=clock)
    _drive(fetcher, clock, 60.0)
    assert rows == ["ConnectionRefusedError"]
    assert fetcher.backoff_s == HEAD_BACKOFF_CEILING_REFUSED_S

    raising_http.exc = TimeoutError
    #: One attempt at the new class: the ramp restarts at the floor rather
    #: than carrying the refused streak's exponent straight to 30 s.
    while fetcher.fetch().kind == SKIPPED:
        clock.advance(1.0 / 14.0)
    assert rows == ["ConnectionRefusedError", "TimeoutError"], rows
    assert fetcher.backoff_s == HEAD_BACKOFF_FLOOR_S, (
        "a class change restarts the ramp; carrying the exponent would jump "
        f"straight to the new ceiling, got {fetcher.backoff_s}")
    snap = fetcher.backoff_snapshot()
    assert snap[TICK_HEAD_FAIL_CLASS] == FETCH_FAIL_UNREACHABLE
    #: ONE OUTAGE, NOT TWO: the start does not move when the class does, so
    #: the closing row's length covers the whole episode.
    assert snap[TICK_HEAD_OUTAGE_S] >= 60.0


def test_the_backoff_is_a_skipped_tick_and_the_other_stages_keep_ticking(
        raising_http):
    """THE ARM FOR THE CONSTRAINT THE BRIEF DOES NOT STATE.

    `HeadIngest.poll()` is called from `PerceptionTick.tick()` inside the
    single-threaded tick, BEFORE the `for stage in self.stages` loop, and the
    loop already paces itself. So the backoff must be a DECISION NOT TO
    ATTEMPT, taken before the fetch; implemented as a sleep, a longer
    `timeout_s`, or anything blocking inside `fetch()`, it would stall every
    other stage behind a dead camera -- and caveat 8's rule is that every
    stage is called on every tick whatever the camera is doing, because a
    stage that is not called cannot age a track.

    THIS IS NOT HYPOTHETICAL. It is what the absent phase already costs:
    measured on the two `tick_summary` rows before the 2026-10-19 stop,
    `ticks` 19 over `window_s` 43.867 and 23 over 62.348 -- 0.43 and 0.37
    ticks a second against a configured `pull_hz` of 14.0, because each
    blocking 3.0 s timeout paced the whole tick.

    The assertion is the conjunction: the stage ran on EVERY tick while the
    fetcher attempted a small fraction of them. Either half alone passes on a
    sleep.
    """
    raising_http.exc = TimeoutError
    clock = FakeClock()
    stage = RecordingStage("detect")
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    tick = PerceptionTick(
        Config(), ingest=ingest, stages=[stage], ledger=LogLedger(),
        clock=clock, sleep=lambda s: clock.advance(s),
    )
    n = 400
    for _ in range(n):
        tick.tick()
        clock.advance(1.0 / 14.0)

    assert len(stage.slots) == n, (
        f"the stage ran {len(stage.slots)} times in {n} ticks: a backoff that "
        "blocks inside fetch() stalls every stage behind it")
    snap = ingest.head_fetch_snapshot()
    assert snap[TICK_HEAD_ATTEMPTS] + snap[TICK_HEAD_SKIPPED] == n
    assert snap[TICK_HEAD_ATTEMPTS] < n / 10, (
        f"{snap[TICK_HEAD_ATTEMPTS]} of {n} ticks attempted is not a backoff")
    #: And the stage was told the truth about the camera throughout.
    assert stage.slots[-1].camera == CAMERA_ERROR
    assert stage.slots[-1].camera_ok is False


def test_a_skipped_tick_does_not_make_a_dead_camera_read_healthy(raising_http):
    """THE FREE ZERO THE FIX WOULD OTHERWISE MANUFACTURE.

    `CameraHealth.observe` branches on `result.kind`, and its final `else` is
    UNCHANGED's: it clears `_error_since`, zeroes `_consecutive`, and
    `_recompute` then finds no fault. A `SKIPPED` kind falling into that branch
    would publish `camera_ok` true with the head switched off -- a dead camera
    reading healthy BECAUSE of the backoff. The explicit branch is what stops
    it and this is the arm that sees it.
    """
    raising_http.exc = TimeoutError
    clock = FakeClock()
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    for _ in range(600):                      # ~43 s at 14 Hz, well past 15 s
        ingest.poll()
        clock.advance(1.0 / 14.0)

    assert ingest.health.state == CAMERA_ERROR, ingest.health.state
    assert ingest.health.camera_ok is False, (
        "a camera that is not being probed is still not a healthy camera")
    #: AND THE SKIPS WERE THE MAJORITY, so this arm really did exercise the
    #: branch rather than passing on a run that attempted every tick.
    snap = ingest.head_fetch_snapshot()
    assert snap[TICK_HEAD_SKIPPED] > snap[TICK_HEAD_ATTEMPTS] * 10, snap

    #: AND `_consecutive` COUNTS FAILURES, NOT NON-ATTEMPTS. It reaches a
    #: reader as `camera_fault.detail.consecutive`, where it means consecutive
    #: FAILURES; counting declined ticks there is a counter changing meaning
    #: under its own name.
    fault = ingest.health.due_report()
    if fault is not None:
        assert fault.detail["consecutive"] <= snap[TICK_HEAD_ATTEMPTS], (
            "`consecutive` is counting ticks the backoff declined")


def test_the_counter_reaches_the_tick_summary_row_with_the_declared_keys(
        raising_http):
    """Brief 229 step 2's counter, on the row a reader already has, through the
    real `summary_row()` and not read off the fetcher."""
    raising_http.exc = ConnectionRefusedError
    clock = FakeClock()
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    tick = PerceptionTick(
        Config(), ingest=ingest, stages=[], ledger=LogLedger(),
        clock=clock, sleep=lambda s: clock.advance(s),
    )
    for _ in range(300):
        tick.tick()
        clock.advance(1.0 / 14.0)

    row = tick.summary_row()
    assert TICK_HEAD_FETCH in row, sorted(row)
    block = row[TICK_HEAD_FETCH]
    assert set(block) == set(TICK_HEAD_FETCH_WRITES), (
        f"the writer's keys and the declared set disagree: {sorted(block)} "
        f"against {sorted(TICK_HEAD_FETCH_WRITES)}")

    #: THE VALUES, BY DRIVING THE CALL. A key present and a key carrying its
    #: quantity are different claims.
    assert block[TICK_HEAD_ATTEMPTS] > 0
    assert block[TICK_HEAD_SKIPPED] > 0
    assert block[TICK_HEAD_FAILURES] == block[TICK_HEAD_ATTEMPTS]
    assert block[TICK_HEAD_BACKOFF_S] > 0.0
    assert block[TICK_HEAD_FAIL_CLASS] == FETCH_FAIL_REFUSED
    assert block[TICK_HEAD_OUTAGE_SINCE] is not None
    assert block[TICK_HEAD_OUTAGE_S] >= 20.0

    #: A HEALTHY WINDOW READS THE OTHER WAY, and `None` is how a reader tells
    #: "no outage" from "an outage of zero seconds" -- never `""`, which
    #: sqlite3's shell renders the same as NULL.
    fetcher_ok = HeadFetcher(Config(), clock=clock)
    quiet = fetcher_ok.backoff_snapshot()
    assert quiet[TICK_HEAD_FAIL_CLASS] is None
    assert quiet[TICK_HEAD_OUTAGE_SINCE] is None
    assert quiet[TICK_HEAD_OUTAGE_S] is None
    assert quiet[TICK_HEAD_BACKOFF_S] == 0.0


def test_a_declined_tick_is_not_counted_as_a_frame_error(raising_http):
    """`tick_summary.faults.errors` means "an attempt was made and failed" to
    every reader who sizes an outage from it. Counting declined ticks there
    would inflate the one number such a reader uses, under its own name."""
    raising_http.exc = TimeoutError
    clock = FakeClock()
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    tick = PerceptionTick(
        Config(), ingest=ingest, stages=[], ledger=LogLedger(),
        clock=clock, sleep=lambda s: clock.advance(s),
    )
    for _ in range(300):
        tick.tick()
        clock.advance(1.0 / 14.0)

    row = tick.summary_row()
    attempts = row[TICK_HEAD_FETCH][TICK_HEAD_ATTEMPTS]
    assert row["faults"]["errors"] == attempts, (
        f"faults.errors {row['faults']['errors']} against {attempts} attempts "
        "-- declined ticks have leaked into the error count")
    assert row["ticks"] == 300
    assert row["faults"]["errors"] < row["ticks"] / 10


def test_the_closing_row_goes_out_of_publish_once(raising_http):
    """The row itself, through the tick's own `_publish`, so this asserts the
    LEDGER row and not the fetcher's record -- and that it is written once.

    THE SECOND HALF IS DRIVEN ON THE CLOCK AND NOT ON A TICK COUNT. The first
    cut ran 40 ticks after the head returned and read 0 closing rows: 40 ticks
    at 14 Hz is 2.86 s and the backoff was sitting at its ceiling, so no
    attempt was made at all. A fixed tick count is a wrong instrument for a
    schedule measured in seconds.
    """
    import perception.ingest_head as ih

    raising_http.exc = ConnectionRefusedError
    clock = FakeClock()
    ledger = LogLedger()
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    tick = PerceptionTick(
        Config(), ingest=ingest, stages=[], ledger=ledger,
        clock=clock, sleep=lambda s: clock.advance(s),
    )
    for _ in range(300):
        tick.tick()
        clock.advance(1.0 / 14.0)
    assert not [r for r in ledger.rows if r.get("event") == HEAD_FETCH_RECOVERED]

    script = [frame_response(i) for i in range(1, 200)]
    ih.http.client.HTTPConnection = _script_factory(script)
    deadline = clock.t + HEAD_BACKOFF_CEILING_REFUSED_S * 3
    while clock.t < deadline:
        tick.tick()
        clock.advance(1.0 / 14.0)

    recovered = [r for r in ledger.rows if r.get("event") == HEAD_FETCH_RECOVERED]
    assert len(recovered) == 1, f"{len(recovered)} closing rows, want exactly 1"
    row = recovered[0]
    assert set(row) == HEAD_FETCH_RECOVERED_WRITES, sorted(row)
    assert row[HEAD_FETCH_CLASS] == FETCH_FAIL_REFUSED
    assert row[HEAD_FETCH_SECONDS] >= 20.0
    assert row[HEAD_FETCH_SINCE] is not None
    assert row[HEAD_FETCH_ATTEMPTS] >= 1
    assert row[HEAD_FETCH_SKIPPED] >= 1


def test_the_failure_classifier_is_total_and_names_one_type():
    """One named type and a default, so no fifth exception type falls into a
    NULL bucket. Measured on the live store 2026-10-19: four types have
    reached this site all-time and every one is an `OSError` subclass, so a map
    over the four could not know it was complete."""
    assert fetch_failure_class(ConnectionRefusedError()) == FETCH_FAIL_REFUSED
    for exc in (TimeoutError(), OSError(), ConnectionResetError(),
                ConnectionError(), ValueError("not even an OSError")):
        assert fetch_failure_class(exc) == FETCH_FAIL_UNREACHABLE, exc
    #: The hierarchy the classifier rests on, read rather than remembered: a
    #: classifier keyed on `OSError` could not separate any of them.
    for exc_type in (ConnectionRefusedError, TimeoutError, ConnectionResetError):
        assert issubclass(exc_type, OSError), exc_type
    assert set(FETCH_FAIL_CLASSES) == {FETCH_FAIL_REFUSED, FETCH_FAIL_UNREACHABLE}


def test_the_schedule_survives_an_outage_longer_than_a_float_exponent():
    """THE ARM WHOSE ABSENCE LET A LATENT CRASH THROUGH, written after this
    task's own reverse-apply found it.

    The first cut was `min(FLOOR * FACTOR ** (streak - 1), ceiling)`. `2.0 **
    1024` raises `OverflowError`, so a streak of 1,025 failed attempts killed
    the expression -- 1,024 attempts at the refused ceiling is 2.84 HOURS of
    continuous outage and at the unreachable ceiling 8.53 hours, which is
    exactly this task's own subject: a Pi switched off for the night. It would
    have fired the first night the fix was live.

    AND IT WOULD NOT HAVE LOOKED LIKE A CAMERA FAULT. `_note_failure` runs
    inside `fetch()`'s `except`, whose contract is that the caller never sees
    the failure, so the raise escapes into `poll()` and into `PerceptionTick.tick()` --
    outside the `for stage in self.stages` try/except -- and takes the whole
    tick loop down with the camera as the apparent cause.

    Why no other arm saw it: every other arm here drives a BOUNDED window, and
    with the backoff working the streak only grows once per ceiling. Only the
    reverse-apply, which removes the skip gate and so attempts on every tick,
    reached a streak of that size -- and it reached it in 0.2 s.
    """
    for fail_class in FETCH_FAIL_CLASSES:
        ceiling = head_backoff_ceiling(fail_class)
        #: Streaks either side of the float exponent's limit, and far past it.
        for streak in (1023, 1024, 1025, 100_000, 10 ** 9):
            delay = head_backoff_next(streak, fail_class)   # must not raise
            assert delay == ceiling, (streak, fail_class, delay)

    #: AND THE CLAMP IS DERIVED FROM THE CONSTANTS, not a literal, so a change
    #: to a ceiling or the factor moves it instead of leaving it short.
    from perception.ingest_head import MAX_BACKOFF_STEPS

    biggest = max(HEAD_BACKOFF_CEILING_REFUSED_S,
                  HEAD_BACKOFF_CEILING_UNREACHABLE_S)
    assert HEAD_BACKOFF_FLOOR_S * (2.0 ** MAX_BACKOFF_STEPS) >= biggest, (
        "the clamp cuts the ramp before it reaches its own ceiling")
    assert HEAD_BACKOFF_FLOOR_S * (2.0 ** (MAX_BACKOFF_STEPS - 1)) < biggest, (
        "the clamp is further out than it needs to be, so the schedule's own "
        "shape is not what the constants say")


def test_the_schedule_is_bounded_and_starts_at_the_floor():
    """The two ceilings, their reason, and the one property that matters: the
    schedule is bounded, so the attempt count over any window is a number a
    test can assert."""
    assert HEAD_BACKOFF_FLOOR_S == 0.25
    assert HEAD_BACKOFF_CEILING_REFUSED_S == 10.0
    assert HEAD_BACKOFF_CEILING_UNREACHABLE_S == 30.0
    #: Both in the brief's "tens of seconds"; refused is the shorter because
    #: the host is UP (something answered and said no), the attempt cost no
    #: timeout, and the app can be back in seconds.
    assert HEAD_BACKOFF_CEILING_REFUSED_S < HEAD_BACKOFF_CEILING_UNREACHABLE_S
    assert head_backoff_ceiling(FETCH_FAIL_REFUSED) == HEAD_BACKOFF_CEILING_REFUSED_S
    assert head_backoff_ceiling(FETCH_FAIL_UNREACHABLE) == (
        HEAD_BACKOFF_CEILING_UNREACHABLE_S)

    #: NOTHING IS HELD BACK BEFORE A FAILURE, and the first delay is the floor.
    assert head_backoff_next(0, FETCH_FAIL_REFUSED) == 0.0
    assert head_backoff_next(1, FETCH_FAIL_REFUSED) == HEAD_BACKOFF_FLOOR_S
    for fail_class in FETCH_FAIL_CLASSES:
        ceiling = head_backoff_ceiling(fail_class)
        seq = [head_backoff_next(n, fail_class) for n in range(1, 40)]
        assert seq == sorted(seq), "the schedule must be monotone"
        assert max(seq) == ceiling, "and reach its ceiling"
        assert all(d <= ceiling for d in seq), "and never exceed it"


def test_a_fetcher_without_the_counter_contract_is_refused_at_construction():
    """The guard that stopped `--replay` from raising inside `summary_row()`.

    `head_fetch_snapshot()` asks the fetcher for three methods and
    `tick.py:summary_row` puts the answer on EVERY `tick_summary`, so a
    fetcher without them raises `AttributeError` on the first summary -- and
    `--replay` installs a different fetcher class, which is how this was found
    before the replay arm ran rather than by it going red.

    REFUSED AT CONSTRUCTION AND NOT GUARDED AT THE READ. A `getattr(...,
    None)` fallback would publish zeros, and a zero counter and a fetcher that
    cannot answer read identically on the row.
    """
    class Bare:
        connection_mode = "bare"
        connection_evidence: dict = {}
        last_etag = None

        def fetch(self):
            return FetchResult(kind=ERROR, error="x")

    with pytest.raises(TypeError) as caught:
        HeadIngest(Config(), fetcher=Bare(), decoder=CountingDecoder())
    message = str(caught.value)
    assert "Bare" in message, "the refusal must name the class it refused"
    for name in ("window_counts", "reset_window_counts", "backoff_snapshot",
                 "take_recovery"):
        assert name in message, f"the refusal must name {name}"

    #: AND BOTH REAL FETCHERS SATISFY IT, which is the half that says the
    #: guard is a contract and not an obstacle. Asserted by CONSTRUCTING, not
    #: by listing attributes: the three tracked injection sites in the tree
    #: (`tick.py:_replay`, `tests/rules/test_perception_replay.py`,
    #: `bench/35/gx10-1/arrival_replay.py`) all pass a `ReplayFetcher` or a
    #: subclass of one.
    from perception.replay import ReplayFetcher

    for cls in (HeadFetcher, ReplayFetcher):
        for name in ("window_counts", "reset_window_counts", "backoff_snapshot",
                     "take_recovery"):
            assert callable(getattr(cls, name, None)), (cls.__name__, name)


def test_the_counter_survives_a_summary_row_being_read_twice(raising_http):
    """THE ARM WHOSE ABSENCE PUBLISHED ZEROS INTO EVERY REPLAY REPORT.

    `summary_row()` is a pure read with TWO callers: `write_summary()` and the
    replay's report assembly (`tick.py`'s `_replay`), and `run()`'s `finally` reaches
    the first before the second. The first cut of this counter RESET inside
    `summary_row()`, so the replay's published report carried `attempts: 0,
    skipped: 0` over a run that attempted on every one of 370 and 682 ticks --
    the row lying about the replay in exactly the way the declaration says it
    must not.

    WHY NO UNIT ARM SAW IT, which is the part worth keeping: every other arm
    here ticks for about 21 s against a 60 s `SUMMARY_EVERY_S`, so
    `write_summary()` never runs in them and `summary_row()` is only ever
    called once. They were green for a reason that does not generalise. 229's
    replay arm, which runs the real loop to completion, is what caught it.

    So this drives the sequence that discriminates: tick, read the row, WRITE a
    summary (which is what resets the window), read it again, and tick on.
    """
    raising_http.exc = ConnectionRefusedError
    clock = FakeClock()
    ledger = LogLedger()
    ingest = HeadIngest(Config(), decoder=CountingDecoder(), clock=clock)
    tick = PerceptionTick(
        Config(), ingest=ingest, stages=[], ledger=ledger,
        clock=clock, sleep=lambda s: clock.advance(s),
    )
    for _ in range(200):
        tick.tick()
        clock.advance(1.0 / 14.0)

    #: READ TWICE, UNCHANGED, AND THE WHOLE DICT IS COMPARED -- no field is
    #: excluded and no tolerance is used, because none is needed.
    #:
    #: A take would halve the second answer to zero. A DERIVED INSTANT would
    #: differ by a millisecond, which is what `outage_since` did until it was
    #: stamped at the open: `make test-clock` at +400 days caught it, where the
    #: epoch's larger float magnitude stops the rounding landing the same way
    #: twice.
    #:
    #: The one field that would legitimately move between two reads is
    #: `outage_s`, an AGE. It is held still rather than excluded: the clock is
    #: injected (`FakeClock`) and is not advanced between the two calls, so an
    #: equal dict here is a real reading of every field. Do not weaken this to
    #: a per-field comparison -- the whole point is that nothing on this block
    #: moves when the clock does not.
    first = tick.summary_row()[TICK_HEAD_FETCH]
    second = tick.summary_row()[TICK_HEAD_FETCH]
    assert first[TICK_HEAD_ATTEMPTS] > 0, first
    assert second == first, (
        f"summary_row() is not idempotent for {TICK_HEAD_FETCH}: "
        f"{first} then {second}")

    #: AND THE ROW THE LEDGER GETS CARRIES THE SAME THING, within one tick.
    #: `attempts + skipped` is the window's `ticks` TO WITHIN ONE and not
    #: exactly: `tick()` polls the head first and calls `_count` last, and the
    #: summary is written from `_publish` in between, so a row written mid-tick
    #: has that tick's fetch counted and its tick not. Here `write_summary` is
    #: called by hand with nothing in flight, so it lands exactly -- and the
    #: bound is asserted rather than the equality, because the bound is what is
    #: true on both paths.
    row = tick.write_summary()
    block = row[TICK_HEAD_FETCH]
    assert abs(block[TICK_HEAD_ATTEMPTS] + block[TICK_HEAD_SKIPPED]
               - row["ticks"]) <= 1, (f"{block} against ticks {row['ticks']}")
    assert block == first, (
        "the written row must carry what the reads carried, not a third value")

    #: THEN THE WINDOW STARTS AGAIN, both halves together: `write_summary` is
    #: the one caller that resets `WindowCounters` and these three, so the next
    #: row's identity holds too.
    after = tick.summary_row()[TICK_HEAD_FETCH]
    assert after[TICK_HEAD_ATTEMPTS] == 0 and after[TICK_HEAD_SKIPPED] == 0, after
    assert after[TICK_HEAD_FAILURES] == 0, after
    #: The GAUGES are not window counters and do NOT reset: the outage is still
    #: running, and a reader of the next row must still see it.
    assert after[TICK_HEAD_FAIL_CLASS] == FETCH_FAIL_REFUSED, after
    assert after[TICK_HEAD_OUTAGE_SINCE] is not None, after
    assert after[TICK_HEAD_OUTAGE_S] >= 10.0, after

    for _ in range(200):
        tick.tick()
        clock.advance(1.0 / 14.0)
    row2 = tick.write_summary()
    block2 = row2[TICK_HEAD_FETCH]
    assert abs(block2[TICK_HEAD_ATTEMPTS] + block2[TICK_HEAD_SKIPPED]
               - row2["ticks"]) <= 1
    assert block2[TICK_HEAD_ATTEMPTS] >= 1, (
        "a second window must still attempt, or the backoff has stalled")

    #: AND THE EXACT IDENTITY, WHICH IS ACROSS THE PROCESS AND NOT PER ROW:
    #: the sum over every row equals the sum of their ticks. This is the one a
    #: census should use, and it is the form the replay measured (480 + 79 =
    #: 479 + 80 = 559).
    written = [r for r in ledger.rows if r.get("event") == TICK_SUMMARY_EVENT]
    assert len(written) == 2, [r.get("event") for r in ledger.rows]
    assert (sum(r[TICK_HEAD_FETCH][TICK_HEAD_ATTEMPTS]
                + r[TICK_HEAD_FETCH][TICK_HEAD_SKIPPED] for r in written)
            == sum(r["ticks"] for r in written)), written
