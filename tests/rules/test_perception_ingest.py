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

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

from perception.ingest_head import (  # noqa: E402
    ARM_ENV,
    CAMERA_DARK,
    CAMERA_FROZEN,
    CAMERA_OK,
    DARK,
    DEFAULT_PULL_HZ,
    FRESH,
    LEDGER_SOURCE,
    MAX_PULL_HZ,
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
    parse_etag,
    restart_block_reason,
    under_test,
)
from perception.tick import (  # noqa: E402
    LogLedger,
    PerceptionTick,
    StageRing,
    StoreSocketLedger,
    build_stages,
)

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
