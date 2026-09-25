"""Task 54 Part C: SEV's hold and SEV's abort, as SEQUENCES.

The other three of the task's seven sequences, plus the two halves of
sequence 5 and 7 that only SEV can answer. The four in
`tests/rules/test_speech_onset.py` are the channel; these are what the
detector does with it.

  3. an onset arriving with a `complete()` IN FLIGHT aborts it, writes the
     row, and never counts a failure                             (section 3)
  4. an onset with no describe in flight HOLDS the next clip and writes the
     row -- at both read points, which cost different things     (section 2)
  5. the busy state clearing and a clip after it being SENT      (section 4)
  7. the switch off restoring today's behaviour, including the OLD
     `SpeechProbe` gate still being consulted at assembly        (section 5)

THE ENGINE IS A STAND-IN ON AN EPHEMERAL LOOPBACK PORT and nothing here
reaches `127.0.0.1:18300`, the live brain, the live perception, the Pi or
gx10-2. The server binds `127.0.0.1` explicitly -- a bench is a server and a
publish flag is read for its address.

THE CONTROL THAT MAKES SECTION 3 MEAN ANYTHING is `section 3.4`: a real
engine failure, with no onset anywhere, must still count `calls_failed`, set
`last_error` and write a `call_failed` drop. Results 54 A.3: an aborted
`complete()` raises an ordinary socket error into the SAME `except` as a dead
engine, so "an abort never counts `calls_failed`" is only a claim if nothing
in the file has been seen to count it.

THE CV2 OVERLAY. `build_clip` is `cv2.VideoWriter`, so the tests that drive a
real clip through `_do` need perception's overlay and are skipped without it,
naming the command. The tests that do not need a clip -- the assembly hold,
the client's abort seam, the switch -- run in the bare venv and are in the
whole tree's count:

    uv run --with opencv-python-headless==5.0.0.93 pytest \\
        tests/rules/test_sev_speech_onset.py

Each assertion here was run once against an input or a mutant that must fail
it; `bench/54/gx10-1/C/seen-to-fail.md` records what was broken and what the
failure said.
"""

from __future__ import annotations

import http.server
import importlib.util
import json
import os
import socket
import threading
import time

import pytest
from brain.row_keys import ONSET_FILENAME
from brain.speech_onset import (
    PATH_ENV as BRAIN_ONSET_PATH_ENV,
)
from brain.speech_onset import (
    OnsetWriter,
)
from brain.speech_onset import (
    default_state_path as brain_default_state_path,
)
from perception.row_keys import (
    ONSET_BUSY,
    ONSET_FIRST_VOICED_WALL,
    ONSET_PID,
    ONSET_REASON,
    ONSET_SEQ,
    ONSET_SESSION_ID,
    SEV_ABORTED,
    SEV_DROPPED,
    SEV_EVENT,
    SEV_HELD,
)
from perception.sev import (
    ABORT_REGIME_ADMISSION,
    ABORT_REGIME_POST_ADMISSION,
    ADMISSION_S,
    DROP_ABORTED,
    DROP_HELD,
    HOLD_AT_ASSEMBLE,
    HOLD_AT_SEND,
    ONSET_WATCH_S,
    DescribeAborted,
    MotionScore,
    SevStage,
    TierAClient,
)
from perception.sev import (
    ONSET_PATH_ENV as SEV_ONSET_PATH_ENV,
)
from perception.speech_onset import (
    NOT_BUSY_OFF,
    OnsetReader,
    OnsetState,
)
from perception.speech_onset import (
    default_state_path as perception_default_state_path,
)

HAVE_CV2 = importlib.util.find_spec("cv2") is not None
needs_cv2 = pytest.mark.skipif(
    not HAVE_CV2,
    reason="perception's overlay: uv run --with "
           "opencv-python-headless==5.0.0.93 pytest")

#: How long a test waits for a thread to do its work before failing. Long
#: enough that a loaded box does not produce a red run, short enough that a
#: real hang is a failure and not a hung suite.
SETTLE_S = 10.0


# =====================================================================
# section 0: the doubles, the stand-in engine, and the harness
# =====================================================================


class _Store:
    def __init__(self) -> None:
        self.appended: list[dict] = []

    def append(self, value, *, writer=""):
        self.appended.append(value)

    def rows(self, event: str) -> list[dict]:
        return [r for r in self.appended if r.get("event") == event]


class _Faces:
    def __init__(self) -> None:
        self.last = type("L", (), {"fresh": True, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


class _Probe:
    """`gist.SpeechProbe`'s shape, counting the calls.

    Sequence 7 is not "the new code is off"; it is "today's behaviour is
    back", and today's behaviour is this gate being asked at assembly. A test
    that only asserted the absence of the new rows would pass against a build
    that had quietly dropped the old gate as well.
    """

    def __init__(self, busy: bool = False) -> None:
        self.busy_value = busy
        self.calls = 0

    def busy(self):
        self.calls += 1
        if self.busy_value:
            return True, "streaming", {"run_id": "r-old"}
        return False, "", {}

    def describe(self):
        return {"enabled": True}


class _Handler(http.server.BaseHTTPRequestHandler):
    """One `POST /v1/chat/completions`, scripted by the server object."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:  # pragma: no cover - quiet
        pass

    def do_POST(self) -> None:  # noqa: N802 -- BaseHTTPRequestHandler's name
        length = int(self.headers.get("Content-Length") or 0)
        script = self.server.script            # type: ignore[attr-defined]
        if script.stall_before_read_s:
            # The socket buffers fill and the CLIENT blocks inside
            # `conn.request()`. That is the only way to reach regime 1.
            script.headers_seen.set()
            time.sleep(script.stall_before_read_s)
        try:
            self.rfile.read(length)
        except OSError:
            script.write_failed += 1
            return
        script.received_bytes = length
        script.received.set()
        if script.hold_s:
            time.sleep(script.hold_s)
        try:
            if script.status != 200:
                body = b'{"error":"the engine is unwell"}'
                self.send_response(script.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = json.dumps({
                # TASK 106 PART D.1: the stub engine answers with a
                # `finish_reason`, because the real one always does and a
                # stub that omits it would make the new row's field read
                # None in every test that never asked about it.
                "choices": [{"message": {"content": script.text},
                             "finish_reason": script.finish_reason}],
                "usage": {"prompt_tokens": 3615, "completion_tokens": 21},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            # The client shut its socket down mid-reply. That IS the abort,
            # and on this side it is not an error.
            script.write_failed += 1


class _Engine:
    """A stand-in engine on an ephemeral 127.0.0.1 port.

    `127.0.0.1` and never `0.0.0.0`: a bench is a server, and a publish flag
    is read for its address (CLAUDE.md, task 50 Part H).
    """

    def __init__(self, *, text: str = "DOING: sitting at a desk\n"
                                      "EVENT: stands up\nSIGNIFICANCE: 0.9",
                 hold_s: float = 0.0, status: int = 200,
                 stall_before_read_s: float = 0.0,
                 finish_reason: str = "stop") -> None:
        self.text = text
        self.finish_reason = finish_reason
        self.hold_s = hold_s
        self.status = status
        self.stall_before_read_s = stall_before_read_s
        self.headers_seen = threading.Event()
        self.received = threading.Event()
        self.received_bytes = 0
        self.write_failed = 0
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.script = self                # type: ignore[attr-defined]
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       kwargs={"poll_interval": 0.01},
                                       daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        host, port = self.httpd.server_address[:2]
        return f"http://{host}:{port}"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2.0)


@pytest.fixture
def engine():
    one = _Engine()
    try:
        yield one
    finally:
        one.close()


@pytest.fixture
def state_path(tmp_path):
    """The channel, under the test's own directory, NEVER the runtime dir."""
    return str(tmp_path / ONSET_FILENAME)


@pytest.fixture
def writer(state_path):
    """The gateway's real writer, standing in for the gateway."""
    return OnsetWriter(state_path)


def onset_stage(tmp_path, state_path, *, client=None, store=None,
                speech=None, **kw) -> SevStage:
    """A `SevStage` whose onset reader is the REAL one on the test's file.

    `onset=` is given explicitly rather than left to the environment so the
    stage cannot fall back to `PERCEPTION_SEV_ONSET_PATH` and so a reader
    built here can never be the live one.
    """
    reader = kw.pop("onset", OnsetReader(state_path))
    return SevStage(
        _Faces(), client=client, store=store if store is not None else _Store(),
        pose=None, keyframe_dir=str(tmp_path / "kf"),
        speech=speech, yield_to_speech=speech is not None,
        onset=reader, onset_watch_s=kw.pop("onset_watch_s", 0.005), **kw)


def wait_until(predicate, *, what: str, timeout: float = SETTLE_S) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.005)
    raise AssertionError(f"timed out waiting for {what}")


def _canvas(w: int = 640, h: int = 200, seed: int = 7):
    import numpy as np

    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, (h, w), dtype=np.uint8)


def person_moves(n: int = 5, step: int = 16):
    """The world moves and the camera does not -- a clip that must SURVIVE
    the ego guard, so that a drop in these tests is the onset's doing and
    never the guard's."""
    from perception.sev import GRAY_H, GRAY_W, SAMPLE_HZ

    background = _canvas()[:GRAY_H, :GRAY_W].copy()
    out = []
    for i in range(n):
        frame = background.copy()
        x = 8 + i * step
        frame[25:75, x:x + 22] = 250
        out.append((i / SAMPLE_HZ, frame))
    return out


def jpegs_of(grays, *, scale: int = 4):
    import cv2
    from perception.sev import GRAY_H, GRAY_W

    out = []
    for ts, gray in grays:
        big = cv2.resize(gray, (GRAY_W * scale, GRAY_H * scale),
                         interpolation=cv2.INTER_NEAREST)
        bgr = cv2.cvtColor(big, cv2.COLOR_GRAY2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
        assert ok
        out.append((ts, bytes(buf)))
    return out


def a_job(*, trigger: str = "motion", fire_at: float = 1.0) -> dict:
    from perception.sev import score_sequence

    grays = person_moves()
    return {"fire_at": fire_at, "trigger": trigger, "gate": MotionScore(),
            "jpegs": jpegs_of(grays), "clip_score": score_sequence(grays),
            "at": "2026-09-20T21:00:00.000Z"}


def an_onset(writer: OnsetWriter, *, session_id: str = "reachy") -> float:
    at = time.time()
    writer.note_onset(first_voiced_wall=at, open_wall=at, session_id=session_id)
    return at


# =====================================================================
# section 1: the channel reaches the stage at all
# =====================================================================


def test_the_stages_reader_answers_from_the_gateways_file(tmp_path, state_path,
                                                          writer):
    """The premise for everything below: the two ends are on one file, and
    the file is not the live one."""
    stage = onset_stage(tmp_path, state_path, start=False)
    assert stage.onset.path == state_path
    assert stage.onset.path != os.path.join(
        os.environ.get("XDG_RUNTIME_DIR", "/run/user/1000"), "hexapod",
        ONSET_FILENAME)
    writer.start()
    assert stage._onset_read().busy is False
    an_onset(writer)
    assert stage._onset_read().busy is True
    assert stage.counters.onset_reads == 2 and stage.counters.onset_busy == 1
    assert stage.counters.onset_watch_reads == 0, (
        "the tick's reads and the watcher's are separate populations")


# =====================================================================
# section 2: SEQUENCE 4 -- an onset with no describe in flight HOLDS
# =====================================================================


def test_an_onset_holds_the_clip_at_assembly_and_it_is_never_encoded(
        tmp_path, state_path, writer):
    """READ POINT ONE. The clip is not encoded at all, which is the expensive
    half of the tick thread, and the row says so."""
    store = _Store()
    stage = onset_stage(tmp_path, state_path, store=store, start=False)
    writer.start()
    an_onset(writer)

    stage._armed = (1.0, "motion", MotionScore(motion=0.9))
    stage._assemble(now=1.5)

    assert stage._pending is None, "a held clip must not reach the worker"
    assert stage.counters.held_assemble == 1
    assert stage.counters.held_send == 0
    # A clip never encoded is a SKIP, not a drop: nothing was paid for it.
    assert stage.counters.clips_dropped == 0
    assert stage.counters.by_drop.get(DROP_HELD, 0) == 0

    assert store.appended == [], (
        "`sev_held` must go through `_queue_row`, not `_append_row`: the "
        "store socket has no lock and a second thread writing to it "
        "interleaves two JSON lines")
    stage._drain_rows()
    rows = store.rows(SEV_HELD)
    assert len(rows) == 1
    row = rows[0]
    assert row["where"] == HOLD_AT_ASSEMBLE
    assert row["trigger"] == "motion"
    assert row["fire_at"] == 1.0
    assert row["clip"] is None and row["frames"] is None
    assert row["clip_at"], "the clip's own stamp is on the row"
    assert row["onset"][ONSET_BUSY] is True
    assert row["onset"][ONSET_SESSION_ID] == "reachy"
    assert row["onset"][ONSET_FIRST_VOICED_WALL] is not None
    assert row["onset"][ONSET_PID] == os.getpid()
    assert row["onset"]["onset_to_read_ms"] is not None
    assert stage.counters.onset_to_read_ms, "the per-event latency is kept"


def test_a_quiet_channel_lets_the_same_clip_through_assembly(tmp_path,
                                                             state_path, writer):
    """THE CONTROL. Same stage, same armed clip, one thing different."""
    store = _Store()
    stage = onset_stage(tmp_path, state_path, store=store, start=False)
    writer.start()

    stage._armed = (1.0, "motion", MotionScore(motion=0.9))
    stage._assemble(now=1.5)

    assert stage._pending is not None, "a quiet channel must not hold a clip"
    assert stage.counters.held_assemble == 0
    stage._drain_rows()
    assert store.rows(SEV_HELD) == []


@needs_cv2
def test_an_onset_holds_the_clip_before_the_post_and_the_engine_never_hears(
        tmp_path, state_path, writer, engine):
    """READ POINT TWO, which did not exist in any form: results 54 A.3
    records nothing at all between the worker taking the job and the POST
    leaving. The clip IS encoded here and thrown away, so it is a drop."""
    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    stage = onset_stage(tmp_path, state_path, client=client, store=store,
                        start=False)
    writer.start()
    an_onset(writer)

    stage._do(a_job())

    assert engine.received.is_set() is False, "the engine was paid for a held clip"
    assert stage.counters.held_send == 1
    assert stage.counters.held_assemble == 0
    assert stage.counters.clips_dropped == 1
    assert stage.counters.by_drop.get(DROP_HELD, 0) == 1
    assert stage.counters.described == 0
    assert stage.counters.calls_failed == 0
    assert stage.last_error is None

    assert store.appended == [], "`sev_held` must go through `_queue_row`"
    stage._drain_rows()
    rows = store.rows(SEV_HELD)
    assert len(rows) == 1
    assert rows[0]["where"] == HOLD_AT_SEND
    assert rows[0]["frames"] == 5
    assert rows[0]["clip"]["bytes"] > 0, "the clip was built and thrown away"
    assert store.rows(SEV_EVENT) == []


@needs_cv2
def test_the_same_clip_reaches_the_engine_with_the_channel_quiet(
        tmp_path, state_path, writer, engine):
    """THE CONTROL for read point two."""
    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    stage = onset_stage(tmp_path, state_path, client=client, store=store,
                        start=False)
    writer.start()

    stage._do(a_job())

    assert engine.received.is_set(), "the clip never reached the engine"
    assert stage.counters.held_send == 0
    assert stage.counters.described == 1
    stage._drain_rows()
    assert store.rows(SEV_HELD) == []
    assert len(store.rows(SEV_EVENT)) == 1


# =====================================================================
# section 3: SEQUENCE 3 -- an onset with a `complete()` IN FLIGHT
# =====================================================================


def _run_abort_arm(tmp_path, state_path, writer, *, hold_s: float,
                   wait_before_onset: float):
    """One abort, end to end, through the stage's own threads.

    The worker takes the job, the stand-in engine holds the reply, the test
    publishes the onset at a chosen moment, and the WATCHER -- a third thread
    that reads nothing while SEV is idle -- shuts the socket down.
    """
    engine = _Engine(hold_s=hold_s)
    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    stage = onset_stage(tmp_path, state_path, client=client, store=store,
                        start=True)
    try:
        writer.start()
        job = a_job()
        with stage._lock:
            stage._pending = job
        stage._event.set()
        wait_until(engine.received.is_set, what="the POST to reach the engine")
        if wait_before_onset:
            time.sleep(wait_before_onset)
        an_onset(writer)
        wait_until(lambda: stage.counters.aborted == 1, what="the abort")
        wait_until(lambda: stage._flight is None, what="the flight to clear")
        stage._drain_rows()
        return stage, store, client, engine
    finally:
        stage.close()
        engine.close()


@needs_cv2
def test_an_onset_in_flight_aborts_the_describe_and_writes_the_row(
        tmp_path, state_path, writer):
    """SEQUENCE 3. The socket is shut down, the row is written, and the
    describe is counted as a drop and not as a describe."""
    stage, store, client, engine = _run_abort_arm(
        tmp_path, state_path, writer, hold_s=5.0, wait_before_onset=0.0)

    assert client.aborts == 1, "the client never shut a socket down"
    assert stage.counters.aborted == 1
    assert stage.counters.clips_dropped == 1
    assert stage.counters.by_drop.get(DROP_ABORTED, 0) == 1
    assert stage.counters.described == 0, "an aborted describe is not a describe"
    assert stage.counters.onset_watch_reads >= 1, (
        "the watcher is what saw the onset; a tick-thread read would be a "
        "different mechanism with a different latency")

    rows = store.rows(SEV_ABORTED)
    assert len(rows) == 1
    row = rows[0]
    assert row["onset"][ONSET_BUSY] is True
    assert row["onset"][ONSET_SEQ] == 1
    assert row["onset"][ONSET_FIRST_VOICED_WALL] is not None
    assert row["onset"]["onset_to_read_ms"] is not None
    assert row["posted_at"], "the POST's own stamp"
    assert row["elapsed_since_post_ms"] > 0.0
    assert row["frames"] == 5 and row["clip"]["bytes"] > 0
    assert "DescribeAborted" in row["error"]
    assert store.rows(SEV_EVENT) == []


@needs_cv2
def test_the_abort_never_counts_a_failure_and_never_sets_last_error(
        tmp_path, state_path, writer):
    """THE BRANCH THE WHOLE PATH RESTS ON, asserted as three ABSENCES.

    Results 54 A.3: an aborted `complete()` raises an ordinary socket error
    into the same `except` as a dead engine, and that handler sets
    `last_error`, counts `calls_failed` and drops with `"call_failed"` --
    and `calls_failed` is on the `tick_summary` fault surface. Without the
    attribution, the better this feature worked the more broken the engine
    would look.

    `aborts_unattributed` is here because it exists precisely so a wrong
    branch reports itself: a zero on it is only worth asserting beside a case
    that would move it.
    """
    stage, store, _client, _engine = _run_abort_arm(
        tmp_path, state_path, writer, hold_s=5.0, wait_before_onset=0.0)

    assert stage.counters.calls_failed == 0, "an abort was counted as a failure"
    assert stage.last_error is None, "an abort set the fault surface's last_error"
    assert stage.counters.aborts_unattributed == 0, (
        "the raise was not attributed to the abort that caused it")
    assert store.rows(SEV_DROPPED) == [], (
        "an abort must not reach the `call_failed` drop")
    assert stage.counters.by_drop.get("call_failed", 0) == 0
    assert stage.counters.aborts_missed == 0, (
        "a clean abort must not report itself as one that found no socket")


@needs_cv2
@pytest.mark.parametrize("wait_s,regime", [
    (0.0, ABORT_REGIME_ADMISSION),
    (4 * ADMISSION_S, ABORT_REGIME_POST_ADMISSION),
])
def test_the_row_names_the_regime_against_send_completion(
        tmp_path, state_path, writer, wait_s, regime):
    """TWO REGIMES, and they are two different costs.

    Results 54 A.4: an abort inside the admission window is DEFERRED rather
    than lost, because `with_cancellation` is not armed until the body is
    parsed; one after admission costs a scheduler step. Timed from the POST's
    start the two are the same number, which is why `on_sent` exists and why
    the row's elapsed is against SEND COMPLETION.

    The regime is asserted against the elapsed figure ON THE SAME ROW as well
    as against the arm, so the label can never drift from the number a reader
    of one row would reclassify from.
    """
    stage, store, _client, _engine = _run_abort_arm(
        tmp_path, state_path, writer, hold_s=5.0, wait_before_onset=wait_s)

    row = store.rows(SEV_ABORTED)[0]
    since_send = row["elapsed_since_send_ms"]
    assert since_send is not None, "the body went out, so this is not pre_send"
    assert row["regime"] == regime, (
        f"arm waited {wait_s} s; the row read {since_send} ms since send")
    expected = (ABORT_REGIME_ADMISSION if since_send <= ADMISSION_S * 1000.0
                else ABORT_REGIME_POST_ADMISSION)
    assert row["regime"] == expected, "the label disagrees with its own number"
    assert row["elapsed_since_post_ms"] >= since_send


@needs_cv2
def test_an_unattributable_raise_is_counted_rather_than_reasoned_about(
        tmp_path, state_path, writer, monkeypatch):
    """`aborts_unattributed` MUST BE ABLE TO MOVE, or it is the sixth fault.

    This repo produced "an abort counter nothing increments" in one day, and a
    counter that can only ever read zero is not evidence that the branch is
    unreached -- it is no evidence at all. So the attribution is deliberately
    broken here: the socket is shut down and the call is NOT marked. The raise
    then arrives as an ordinary engine failure, which is precisely what the
    counter exists to report, and the zero the test above asserts becomes a
    one.
    """
    import socket as socketlib

    def unattributed_abort(self) -> bool:
        with self._abort_lock:
            conn, token = self._conn, self._token
            if conn is None or token is None:
                self.aborts_missed += 1
                return False
            sock = getattr(conn, "sock", None)
            if sock is None:
                self.aborts += 1
                return False
            self.aborts += 1          # and NOT self._aborted_token = token
        try:
            sock.shutdown(socketlib.SHUT_RDWR)
        except OSError:
            return False
        return True

    monkeypatch.setattr(TierAClient, "abort", unattributed_abort)
    engine = _Engine(hold_s=5.0)
    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    stage = onset_stage(tmp_path, state_path, client=client, store=store,
                        start=True)
    try:
        writer.start()
        with stage._lock:
            stage._pending = a_job()
        stage._event.set()
        wait_until(engine.received.is_set, what="the POST to reach the engine")
        an_onset(writer)
        wait_until(lambda: stage.counters.calls_failed == 1,
                   what="the unattributed raise")
        stage._drain_rows()
    finally:
        stage.close()
        engine.close()

    assert stage.counters.aborts_unattributed == 1, (
        "the counter that reports a wrong branch cannot itself move")
    assert stage.counters.aborted == 0
    assert stage.last_error is not None
    assert store.rows(SEV_ABORTED) == []
    assert [r["reason"] for r in store.rows(SEV_DROPPED)] == ["call_failed"]


@needs_cv2
def test_a_real_engine_failure_is_still_a_failure(tmp_path, state_path, writer,
                                                  engine):
    """THE CONTROL FOR THE WHOLE OF SECTION 3.

    No onset anywhere. The engine answers HTTP 503. Everything the abort must
    not touch must move here, or the three absences above are absences of a
    branch that never fires rather than of a branch that fires correctly.
    """
    engine.status = 503
    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    stage = onset_stage(tmp_path, state_path, client=client, store=store,
                        start=False)
    writer.start()

    stage._do(a_job())
    stage._drain_rows()

    assert stage.counters.calls_failed == 1
    assert stage.last_error is not None and "503" in stage.last_error
    assert stage.counters.aborted == 0
    assert stage.counters.aborts_unattributed == 0, (
        "a plain failure is not an unattributed abort")
    assert client.aborts == 0
    dropped = store.rows(SEV_DROPPED)
    assert [r["reason"] for r in dropped] == ["call_failed"]
    assert store.rows(SEV_ABORTED) == []


# =====================================================================
# section 3b: the cancel seam itself, without a clip
# =====================================================================


def test_the_client_returns_a_describe_when_nothing_aborts_it(engine):
    """The control for the seam: an ordinary call still works, and `on_sent`
    fires once, the instant the body is out."""
    client = TierAClient(url=engine.url, model="test")
    sent: list[float] = []
    # TASK 106 PART D.1: `complete()` returns THREE values now, the third
    # `finish_reason` off the engine's own choice -- `gist.TierBClient`'s
    # shape (task 88 A). It is the field that tells a reply truncated by
    # `MAX_TOKENS` from one that drifted out of the asked-for shape, and both
    # land in `non_event_reason='no_event_line'` without it.
    text, usage, finish_reason = client.complete(
        [{"role": "user", "content": "hello"}],
        on_sent=lambda: sent.append(time.perf_counter()))
    assert "stands up" in text
    assert usage["prompt_tokens"] == 3615
    assert finish_reason == "stop"
    assert len(sent) == 1
    assert client.aborts == 0 and client.aborts_missed == 0
    assert client.describe()["abortable"] is True


def test_an_abort_mid_flight_raises_describe_aborted_and_not_a_socket_error():
    """`shutdown(SHUT_RDWR)` and not `close()`, from a different thread than
    the one inside `getresponse()`; the token is what makes the raise
    attributable."""
    engine = _Engine(hold_s=5.0)
    try:
        client = TierAClient(url=engine.url, model="test")
        hit: list[bool] = []

        def abort_when_sent() -> None:
            threading.Thread(
                target=lambda: (engine.received.wait(SETTLE_S),
                                hit.append(client.abort())),
                daemon=True).start()

        with pytest.raises(DescribeAborted):
            client.complete([{"role": "user", "content": "hello"}],
                            on_sent=abort_when_sent)
        wait_until(lambda: bool(hit), what="the abort thread")
        assert hit == [True], "the abort found no socket to shut down"
        assert client.aborts == 1 and client.aborts_missed == 0
        assert client._conn is None, "the seam must be cleared in the finally"
    finally:
        engine.close()


def test_an_abort_with_nothing_in_flight_is_counted_and_not_a_crash(engine):
    """The watcher can lose the race with a call that has already returned.
    That is a number (`aborts_missed`), never an exception and never a
    shutdown landing on the next describe's socket."""
    client = TierAClient(url=engine.url, model="test")
    assert client.abort() is False
    assert client.aborts_missed == 1 and client.aborts == 0

    client.complete([{"role": "user", "content": "hello"}])
    assert client.abort() is False, "a finished call publishes no socket"
    assert client.aborts_missed == 2

    text, _usage, _finish = client.complete([{"role": "user", "content": "again"}])
    assert "stands up" in text, "a late abort was charged to the next describe"


def test_an_abort_before_the_body_is_out_never_fires_on_sent():
    """REGIME 1, which the stage's own harness cannot reach with a real clip.

    Results 54 A.4: an abort before the upload finishes costs NOTHING -- the
    request never becomes a model request at all. `_aborted` calls that
    `pre_send` exactly when `on_sent` never fired, so the reachability of
    that state is what this asserts. The server accepts the connection and
    then refuses to read, the body is larger than the socket buffers, and the
    client is still inside `conn.request()` when the socket goes down.

    (The other half -- that a missing `sent_at` produces the `pre_send` LABEL
    -- is seen red as mutant M13, which drops `on_sent` and turns both regime
    arms into `pre_send`.)
    """
    engine = _Engine(stall_before_read_s=3.0)
    try:
        client = TierAClient(url=engine.url, model="test", timeout_s=20.0)
        sent: list[float] = []
        big = [{"role": "user", "content": "x" * (8 * 1024 * 1024)}]

        def abort_soon() -> None:
            engine.headers_seen.wait(SETTLE_S)
            time.sleep(0.2)
            client.abort()

        thread = threading.Thread(target=abort_soon, daemon=True)
        thread.start()
        with pytest.raises(DescribeAborted):
            client.complete(big, on_sent=lambda: sent.append(time.perf_counter()))
        thread.join(timeout=SETTLE_S)
        assert sent == [], (
            "the body finished going out: this arm did not reach regime 1")
        assert client.aborts == 1
    finally:
        engine.close()


def test_a_socket_error_with_no_abort_is_not_a_describe_aborted():
    """THE ATTRIBUTION, from the other side. The engine dies mid-reply with
    nobody aborting anything; the raise must reach the caller as itself."""
    engine = _Engine(hold_s=0.0)
    client = TierAClient(url=engine.url, model="test")
    engine.close()
    with pytest.raises(Exception) as caught:      # noqa: PT011 -- any but ours
        client.complete([{"role": "user", "content": "hello"}])
    assert not isinstance(caught.value, DescribeAborted)
    assert isinstance(caught.value, OSError)
    assert client.aborts == 0


# =====================================================================
# section 4: SEQUENCE 5 -- the state clears and the next clip IS sent
# =====================================================================


@needs_cv2
def test_a_clip_after_the_state_clears_is_sent(tmp_path, state_path, writer,
                                               engine):
    """SEQUENCE 5's second half, and it is the one that says the feature is a
    gate rather than an off switch.

    Held, then the run's terminal clears the state, then the SAME kind of
    clip goes out and produces an event row. A held clip is never re-sent:
    event loss is acceptable and a scene described a minute late is a worse
    row than no row.
    """
    from brain.turn.states import RunState

    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    stage = onset_stage(tmp_path, state_path, client=client, store=store,
                        start=False)
    writer.start()
    an_onset(writer)

    stage._do(a_job(fire_at=1.0))
    assert stage.counters.held_send == 1
    assert engine.received.is_set() is False

    writer.note_run_state(run_id="r1", session_id="reachy", trigger="voice",
                          state=RunState.PENDING)
    assert stage._onset_read().busy is True, "PENDING binds, it does not clear"
    writer.note_run_state(run_id="r1", session_id="reachy", trigger="voice",
                          state=RunState.FINAL)
    assert stage._onset_read().busy is False

    stage._do(a_job(fire_at=2.0))
    stage._drain_rows()

    assert engine.received.is_set(), "the clip after the clear was not sent"
    assert stage.counters.described == 1
    assert len(store.rows(SEV_HELD)) == 1, "the held clip must not be re-sent"
    assert len(store.rows(SEV_EVENT)) == 1
    assert store.rows(SEV_EVENT)[0]["text"] == "stands up"


# =====================================================================
# section 5: SEQUENCE 7 -- the switch off restores today's behaviour
# =====================================================================


def test_the_switch_off_builds_no_watcher_and_reads_nothing(tmp_path,
                                                            state_path, writer):
    """SEQUENCE 7, the parts a reader can see without a clip.

    A BUSY state is on disk throughout: the switch is what makes it
    invisible, not the absence of a writer.
    """
    writer.start()
    an_onset(writer)
    assert OnsetReader(state_path).read().busy is True, "the premise"

    # THE READER IS POINTED AT THE TEST'S OWN BUSY FILE and only `enabled` is
    # off. `SevStage(onset_enabled=False)` builds `OnsetReader(enabled=False)`
    # with NO PATH, so its reader resolves the DEFAULT path -- which under
    # `tests/conftest.py` is the run's tmp redirect and not this file. That
    # stage would read not-busy whether the switch were on or off, so a
    # behavioural assertion against it is a check that cannot fail. (Found by
    # mutant M11, which forces the reader enabled: the version of this test
    # that used `onset_enabled=False` stayed green under it.) The constructor
    # path is asserted separately, below, where "a disabled reader is built"
    # is the whole claim.
    stage = SevStage(_Faces(), client=None, store=_Store(), pose=None,
                     keyframe_dir=str(tmp_path / "kf"), yield_to_speech=False,
                     onset=OnsetReader(state_path, enabled=False), start=True)
    try:
        assert stage.onset.path == state_path, "the switch, not the path"
        assert stage._watcher is None, "the watcher thread is still running"
        state = stage._onset_read()
        assert state.busy is False and state.reason == NOT_BUSY_OFF
        assert stage.onset.enabled is False
        assert stage.describe()["onset"]["enabled"] is False
        assert stage.describe()["onset"]["watcher"] is False
    finally:
        stage.close()

    by_env = SevStage(_Faces(), client=None, store=_Store(), pose=None,
                      keyframe_dir=str(tmp_path / "kf"), yield_to_speech=False,
                      onset_enabled=False, start=True)
    try:
        assert by_env.onset.enabled is False, (
            "`onset_enabled=False` must build a disabled reader")
        assert by_env._watcher is None
    finally:
        by_env.close()

    on = onset_stage(tmp_path, state_path, start=True)
    try:
        assert on._watcher is not None, "the control: the watcher runs when on"
        assert on._onset_read().busy is True
    finally:
        on.close()


def test_the_switch_off_leaves_the_old_speech_probe_gate_in_place(
        tmp_path, state_path, writer):
    """THE HALF THAT MATTERS, and the half a test could skip.

    Today's behaviour is not "no gate". It is `gist.SpeechProbe`'s gate at
    clip assembly -- the one results 52 Part D stage 1 measured 2,638 ms p50
    behind the first voiced frame and 10.2 percent of clips. With the switch
    off it must still be asked, and it must still hold a clip.
    """
    writer.start()
    an_onset(writer)

    probe = _Probe(busy=False)
    store = _Store()
    stage = SevStage(_Faces(), client=None, store=store, pose=None,
                     keyframe_dir=str(tmp_path / "kf"), speech=probe,
                     onset=OnsetReader(state_path, enabled=False), start=False)
    stage._armed = (1.0, "motion", MotionScore(motion=0.9))
    stage._assemble(now=1.5)
    stage._drain_rows()

    assert probe.calls == 1, "the old gate was not consulted"
    assert stage._pending is not None, (
        "the onset held a clip with the switch off")
    assert stage.counters.held_assemble == 0
    assert store.rows(SEV_HELD) == []

    # And the old gate still HOLDS when it says busy: the switch removed the
    # new rule, not the old one.
    probe.busy_value = True
    stage._pending = None
    stage._armed = (2.0, "motion", MotionScore(motion=0.9))
    stage._assemble(now=2.5)
    assert probe.calls == 2
    assert stage._pending is None, "the old gate no longer holds anything"
    assert stage.counters.skipped_speech == 1


@needs_cv2
def test_the_switch_off_sends_the_clip_a_busy_state_would_have_held(
        tmp_path, state_path, writer, engine):
    """The whole of sequence 7 in one line: with the state BUSY on disk and
    the switch off, the describe goes out exactly as it does today."""
    store = _Store()
    client = TierAClient(url=engine.url, model="test")
    writer.start()
    an_onset(writer)

    stage = SevStage(_Faces(), client=client, store=store, pose=None,
                     keyframe_dir=str(tmp_path / "kf"), yield_to_speech=False,
                     onset=OnsetReader(state_path, enabled=False), start=False)
    assert stage.onset.path == state_path, (
        "the reader must be on the file this test made busy, or the send "
        "below proves nothing about the switch")
    stage._do(a_job())
    stage._drain_rows()

    assert engine.received.is_set(), "the switch off did not restore the send"
    assert stage.counters.described == 1
    assert stage.counters.held_send == 0 and stage.counters.aborted == 0
    assert store.rows(SEV_HELD) == [] and store.rows(SEV_ABORTED) == []
    assert len(store.rows(SEV_EVENT)) == 1


def test_the_watch_period_is_the_aborts_latency_and_cannot_be_zero(tmp_path,
                                                                   state_path):
    """B.6's knob, and its floor. A zero would be a spin loop on a thread
    that runs while the engine is busy."""
    stage = onset_stage(tmp_path, state_path, start=False, onset_watch_s=0.0)
    assert stage.onset_watch_s == 0.005
    assert ONSET_WATCH_S == 0.05
    assert stage.describe()["onset"]["watch_s"] == 0.005


def test_an_onset_state_off_carries_a_reason_a_row_can_print():
    """Every verdict is a non-empty string, so a row never has to tell "" from
    absent."""
    state = OnsetState(False, NOT_BUSY_OFF)
    row = state.as_row()
    assert row[ONSET_REASON] == NOT_BUSY_OFF
    assert row[ONSET_BUSY] is False
    assert set(row) >= {ONSET_BUSY, ONSET_REASON, ONSET_SEQ, ONSET_PID,
                        "onset_to_read_ms", "read_us"}


def test_nothing_here_ever_published_the_runtime_directory_state_file():
    """THE GUARD, as a test rather than as a step in a report.

    `tests/conftest.py:32-48` points `BRAIN_SPEECH_ONSET_PATH` and
    `PERCEPTION_SEV_ONSET_PATH` at this run's own temp root, and every path in
    this file comes from `tmp_path`. If either stopped being true the suite
    would publish `$XDG_RUNTIME_DIR/hexapod/speech-onset.json` and hold or
    abort the robot's real describes, so the guard is asserted where a reader
    of the file will see it.

    WHY THIS IS NOT "THAT FILE DOES NOT EXIST". The live robot writes that
    file at its own boot. Mere absence therefore cannot tell the suite's
    publish from the robot's, and is red on precisely the box the guard is
    for -- one with the brain up. So the file is checked by AUTHORSHIP
    instead: production's own document carries the writing process's `pid`
    (`OnsetWriter._object_locked`), production's own reader hands it back, and
    what this run must never be is that author.

    NOR IS IT "the redirect target is empty". The redirect exists so that the
    suite CAN publish -- `tests/rules/test_playback_gates.py` drives the real
    `speech_onset` writer singleton and does publish, seven times, to the temp
    root. Asserting the absence of that file would be asserting against the
    design. What must hold of it is where it is, which is the second block.

    The three ways this fails, and all three are the fault it is here for:

      * either end is unset -- the writer singleton would be built from the
        environment and publish the runtime directory's file;
      * either end points into `$XDG_RUNTIME_DIR` -- same publish, by a
        redirect that redirects nowhere;
      * the runtime directory's file exists and THIS process wrote it -- the
        publish already happened.

    Its limit, stated rather than hidden: authorship is a pid, so a publish by
    a subprocess of this run would read as another process's. Every writer the
    suite builds is in-process, which is what the first two blocks are for.
    """
    live = brain_default_state_path()
    assert live == perception_default_state_path(), (
        "the two packages disagree about where the live state file is, so "
        "neither end of the redirect can be checked against it")

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    for name in (BRAIN_ONSET_PATH_ENV, SEV_ONSET_PATH_ENV):
        value = os.environ.get(name)
        assert value, (
            f"{name} is unset: this run's writer would be built from the "
            f"environment and publish {live}")
        assert value != live, f"{name} points at the live state file {live}"
        if runtime:
            assert not os.path.abspath(value).startswith(
                os.path.join(os.path.abspath(runtime), "")), (
                f"{name} is {value}, inside the runtime directory {runtime}: "
                f"a redirect that redirects nowhere")

    if not os.path.exists(live):
        return          # nothing published it; there is nothing to attribute

    state = OnsetReader(live).read()
    assert state.pid, (
        f"a speech-onset state exists at {live} that production's own reader "
        f"cannot attribute (reason {state.reason!r}): it cannot be shown to "
        f"be the robot's rather than this run's")
    assert state.pid != os.getpid(), (
        f"THIS pytest process (pid {os.getpid()}) published the live "
        f"speech-onset state at {live} -- busy={state.busy}, "
        f"reason={state.reason!r}, seq={state.seq!r}. A suite run beside the "
        f"robot would hold or abort Ryan's real describes")
    assert socket.gethostname(), "a host with a runtime dir is the box we mean"
