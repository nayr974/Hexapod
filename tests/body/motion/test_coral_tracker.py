"""Task 38 D.5: the flag arms the selector, and OFF means no process exists.

THE TEST THIS FILE IS FOR

  Results 37 C.1 measured the Coral sidecar at 45.45 % of one core and
  58,056 kB RSS in its own virtualenv -- the dearer half of the old app's
  84.65 % and 220.9 MB. So "the Coral tracker is off" is only worth anything
  if it means the process does not exist. A test that asserts a boolean is
  false would pass just as happily over a body that starts the sidecar and
  ignores its answers, which is the expensive failure.

  `test_off_means_the_sidecar_process_does_not_exist` therefore does not ask
  the module anything. It asks the KERNEL for this process's children, over
  `/proc/self/task/*/children` and again by scanning every `/proc/<pid>`'s
  parent pid, and requires both to agree. The same reading, taken with the
  flag ON, finds exactly one new child and shows the OFF assertion failing
  against it -- that is this file's seen-to-fail for the assertion that
  matters most.

NOTHING HERE STARTS A SIDECAR

  There is no Coral device, no sidecar and no coral-venv on gx10-1, and this
  package does not ship the sidecar. Where a process has to exist for an
  absence test to mean anything, the ARMED case points the config at a
  stand-in written by the test itself -- `sys.executable` and a file that
  sleeps and ignores its arguments. It is a process, and it is not a
  sidecar: it opens no socket, loads no model, and is killed in a `finally`.
  Every test that would otherwise need a device is marked untested in the
  module docstring of `body/motion/coral.py` rather than faked here.
"""

from __future__ import annotations

import array
import ast
import os
import pathlib
import socket
import struct
import subprocess
import sys
import threading
import time

import pytest
from body.motion.config import PREFIX
from body.motion.coral import (
    CORAL_KEYS,
    DEFAULT_TRACKER_TYPE,
    MODEL_FLOATS_PER_KEYPOINT,
    RECORD_HEAD_FLOATS,
    RETRY_CADENCE,
    TRACKER_TYPE_KEY,
    WIRE_FLOATS_PER_KEYPOINT,
    BgrFrame,
    ConcurrentRequestError,
    CoralConfig,
    CoralFaceTracker,
    CoralNotConfigured,
    RetryCadence,
    record_struct,
    select_tracker,
    wire_record_floats,
)

# --------------------------------------------------------------------------
# Reading the kernel's own answer to "does that process exist"
# --------------------------------------------------------------------------


def _children_via_procfs_children() -> set[int]:
    """Every child of THIS process, from `/proc/self/task/<tid>/children`.

    Per-thread, so every thread's file is read: a `Popen` from a worker
    thread is recorded under that thread, not the main one.
    """
    out: set[int] = set()
    for task in pathlib.Path("/proc/self/task").iterdir():
        try:
            text = (task / "children").read_text()
        except OSError:  # the thread ended between listing and reading
            continue
        out.update(int(p) for p in text.split())
    return out


def _children_via_ppid_scan() -> set[int]:
    """The same set, derived the other way: scan every `/proc/<pid>/stat`.

    Two independent readings because one reading is a claim and two that
    agree are a measurement. Field 4 of `stat` is the parent pid; the comm
    field can contain spaces and parentheses, so the split is taken after
    the LAST `)`.
    """
    me = os.getpid()
    out: set[int] = set()
    for entry in pathlib.Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
        except OSError:
            continue
        tail = stat[stat.rfind(")") + 1 :].split()
        if len(tail) >= 2 and int(tail[1]) == me:
            out.add(int(entry.name))
    return out


def _child_pids() -> set[int]:
    by_children = _children_via_procfs_children()
    by_ppid = _children_via_ppid_scan()
    assert by_children == by_ppid, (
        "the two readings of this process's children disagree: "
        f"{sorted(by_children)} via /proc/self/task/*/children, "
        f"{sorted(by_ppid)} via a ppid scan"
    )
    return by_children


def _cmdline(pid: int) -> list[str]:
    try:
        raw = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return []
    return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]


def test_the_child_reading_is_seen_to_work_before_it_is_trusted() -> None:
    """The instrument first: an absence test over a blind instrument passes.

    A stand-in process is started, seen by both readings, and seen to go.
    Without this, `test_off_means_the_sidecar_process_does_not_exist` would
    also pass on a box where `/proc/self/task/*/children` is always empty.
    """
    before = _child_pids()
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        deadline = time.monotonic() + 2.0
        while proc.pid not in _child_pids() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert proc.pid in _child_pids(), "procfs did not report a live child"
        assert _child_pids() - before == {proc.pid}
    finally:
        proc.terminate()
        proc.wait(timeout=5)
    assert proc.pid not in _child_pids()


# --------------------------------------------------------------------------
# A stand-in for the sidecar: a process, and deliberately not a sidecar
# --------------------------------------------------------------------------


@pytest.fixture
def stand_in(tmp_path: pathlib.Path) -> pathlib.Path:
    """A file that sleeps and ignores argv. Not a sidecar in any sense."""
    path = tmp_path / "stand_in_sleeper.py"
    path.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    return path


def _armed(stand_in: pathlib.Path, **over: object) -> CoralConfig:
    values = {
        "tracker_type": "coral",
        "venv_python": sys.executable,
        "sidecar_path": str(stand_in),
        "model_path": str(stand_in.parent / "not-a-real-model.tflite"),
    }
    values.update(over)
    return CoralConfig(**values)  # type: ignore[arg-type]


# --------------------------------------------------------------------------
# 1. The flag, the default, and the selector
# --------------------------------------------------------------------------


def test_the_code_default_is_mediapipe_and_does_not_arm_the_selector() -> None:
    """Task D.5 item 3: off is the code returning to its OWN default.

    `HEAD_TRACKER_TYPE`'s code default is `"mediapipe"` (`config.py:128`);
    the deployed `.env` is what overrides it to coral, which is why results
    37 C.1 found the sidecar live. The claim this asserts is the small one.
    """
    cfg = CoralConfig()
    assert cfg.tracker_type == DEFAULT_TRACKER_TYPE == "mediapipe"
    assert cfg.arms_the_sidecar is False
    assert select_tracker(cfg) is None


def test_the_flag_arms_the_selector(stand_in: pathlib.Path) -> None:
    """`ttype == "coral"` and nothing else (`vision_subprocess.py:522`)."""
    tracker = select_tracker(_armed(stand_in))
    try:
        assert isinstance(tracker, CoralFaceTracker)
        assert tracker.full_frame_only is True
        assert tracker.sidecar_pid() is not None
    finally:
        if tracker is not None:
            tracker.close()


@pytest.mark.parametrize(
    ("value", "armed"),
    [
        ("coral", True),
        ("CORAL", True),
        ("  coral\n", True),
        ("mediapipe", False),
        ("yunet", False),
        ("yolo", False),
        ("", False),
        ("coral-ish", False),
    ],
)
def test_only_the_exact_word_arms_it(value: str, armed: bool) -> None:
    """Case-folded and stripped as the old app reads it; not a prefix match."""
    assert CoralConfig(tracker_type=value).arms_the_sidecar is armed


def test_the_robots_unprefixed_key_cannot_arm_this_package() -> None:
    """The `.env` the shell shares with the old app sets `HEAD_TRACKER_TYPE=coral`.

    That is exactly the accident `BODY_MOTION_` exists to prevent, and it is
    prevented by the name rather than by a comment. The seen-to-fail is the
    same `pick` with the prefixed key present.
    """
    robot_env = {
        "HEAD_TRACKER_TYPE": "coral",  # the old app's live key
        "CORAL_SOCKET": "/tmp/rrrobot_coral.sock",
        "CORAL_VENV_PYTHON": "/home/pollen/coral-venv/bin/python",
    }
    cfg = CoralConfig.from_pick(robot_env.get)
    assert cfg.tracker_type == "mediapipe"
    assert cfg.arms_the_sidecar is False
    assert cfg.socket_path != "/tmp/rrrobot_coral.sock"

    # seen to fail: the prefixed key, which nobody has set on the robot
    armed = CoralConfig.from_pick({**robot_env, PREFIX + TRACKER_TYPE_KEY: "coral"}.get)
    assert armed.arms_the_sidecar is True


def test_every_key_this_module_reads_carries_the_prefix() -> None:
    """Spelled once in `CORAL_KEYS`; `from_pick` cannot read an unprefixed one."""
    seen: list[str] = []
    CoralConfig.from_pick(lambda key: seen.append(key) or None)  # type: ignore[func-returns-value]
    assert sorted(seen) == sorted(PREFIX + k for k in CORAL_KEYS)
    assert all(k.startswith("CORAL") for k in CORAL_KEYS)
    # seen to fail: the same reader over the unprefixed spellings
    assert PREFIX + "CORAL_SOCKET" in seen and "CORAL_SOCKET" not in seen


def test_arming_coral_with_nothing_to_run_refuses_loudly(
    tmp_path: pathlib.Path,
) -> None:
    """Fail-visibly per policy: never a silent fallback to a lesser tracker.

    Section 13: "Policy is stay-on-coral / fail-visibly -- there is no CPU
    fallback." Returning `None` here would read to the caller exactly like
    the flag being off, which is the silent degradation the policy forbids.
    """
    cfg = CoralConfig(tracker_type="coral")
    assert cfg.missing() == (PREFIX + "CORAL_SIDECAR", PREFIX + "CORAL_MODEL")
    with pytest.raises(CoralNotConfigured) as excinfo:
        select_tracker(cfg)
    assert PREFIX + "CORAL_SIDECAR" in str(excinfo.value)
    assert PREFIX + "CORAL_MODEL" in str(excinfo.value)

    half = CoralConfig(tracker_type="coral", sidecar_path=str(tmp_path / "s.py"))
    assert half.missing() == (PREFIX + "CORAL_MODEL",)


# --------------------------------------------------------------------------
# 2. The load-bearing test: OFF means the process does not exist
# --------------------------------------------------------------------------


def test_off_means_the_sidecar_process_does_not_exist(
    stand_in: pathlib.Path,
) -> None:
    """Absence read from the kernel, not from the flag. D.5's second half.

    Three readings, in this order:

      a. with the code default, `select_tracker` returns None AND this
         process gained no child at all -- the sidecar is not running and
         ignored, it was never started;
      b. the same assertion is run against the ARMED case, where it must
         fail: that is the seen-to-fail for (a), and it also proves the
         reading is capable of noticing the very process (a) says is absent;
      c. the armed child's argv is the sidecar launch shape of
         `vision_subprocess.py:539-547`, with `--parent-pid` equal to the pid
         of the process that spawned it (19.5 item 10).
    """
    off = CoralConfig()
    assert off.arms_the_sidecar is False

    before = _child_pids()
    assert select_tracker(off) is None
    time.sleep(0.05)  # a Popen that had happened would be visible by now
    after_off = _child_pids()
    new_when_off = after_off - before
    assert new_when_off == set(), [
        (pid, _cmdline(pid)) for pid in sorted(new_when_off)
    ]
    # ... and nothing anywhere in this process's children names the sidecar
    assert not [
        pid
        for pid in after_off
        if any(str(stand_in) in arg for arg in _cmdline(pid))
    ]

    # (b) the same reading, armed -- the assertion above must fail here
    tracker = select_tracker(_armed(stand_in))
    assert tracker is not None
    try:
        deadline = time.monotonic() + 2.0
        while not (_child_pids() - before) and time.monotonic() < deadline:
            time.sleep(0.01)
        new_when_on = _child_pids() - before
        assert len(new_when_on) == 1, sorted(new_when_on)
        with pytest.raises(AssertionError):
            assert new_when_on == set()  # the OFF assertion, seen to fail

        # (c) the argv, and the pid the watchdog will watch
        (pid,) = new_when_on
        assert pid == tracker.sidecar_pid()
        argv = _cmdline(pid)
        assert argv[0] == sys.executable
        assert argv[1] == str(stand_in)
        assert argv[argv.index("--parent-pid") + 1] == str(os.getpid())
        assert "--socket" in argv and "--model" in argv
    finally:
        tracker.close()
    assert tracker.sidecar_pid() is None
    assert _child_pids() - before == set()


def test_the_selector_builds_no_command_and_opens_no_socket_when_off(
    stand_in: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other half of absence: no Popen is even reached.

    The children reading proves no process SURVIVED; this proves none was
    attempted, so a sidecar that crashed instantly could not be mistaken for
    one that was never launched.
    """
    calls: list[object] = []

    def refuse(*a: object, **k: object) -> None:
        calls.append(a)
        raise OSError("nothing is allowed to be started here")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(socket, "socket", refuse)

    assert select_tracker(CoralConfig()) is None
    assert calls == []

    # Seen to fail: armed, the same two patches are reached at once. The
    # launch exception itself is SWALLOWED and logged -- `coral_tracker.py:
    # 121-124`, carried -- so what is asserted is the attempt, which is the
    # thing the OFF case must not make.
    armed = select_tracker(_armed(stand_in))
    assert armed is not None
    assert len(calls) == 1, calls
    assert calls[0][0][1] == str(stand_in)
    assert armed.sidecar_pid() is None  # the refusal left no process


def test_no_spawn_env_parameter_exists_to_get_wrong() -> None:
    """19.5 item 9: production passes `env=None`, i.e. inherit.

    The curated-env mistake is prevented by there being nothing to pass.
    """
    import inspect

    params = inspect.signature(CoralFaceTracker.__init__).parameters
    assert "spawn_env" not in params and "env" not in params
    source = inspect.getsource(CoralFaceTracker._ensure_sidecar)
    assert "env=" not in source


# --------------------------------------------------------------------------
# 3. The frame: 19.5 item 2, made impossible rather than coerced
# --------------------------------------------------------------------------


def test_a_frame_must_describe_its_own_length_truthfully() -> None:
    good = BgrFrame(2, 3, bytes(2 * 3 * 3))
    assert good.request_bytes()[:8] == struct.pack("<II", 2, 3)
    assert len(good.request_bytes()) == 8 + 18

    with pytest.raises(ValueError, match="carries"):
        BgrFrame(2, 3, bytes(17))
    with pytest.raises(ValueError, match="carries"):
        BgrFrame(2, 3, bytes(19))
    with pytest.raises(ValueError, match="area"):
        BgrFrame(0, 3, b"")


def test_a_float_frame_cannot_reach_the_socket() -> None:
    """The trap the old client's `dtype=np.uint8` coercion exists to stop.

    A normalisation step upstream produces float32; `tobytes()` then emits
    FOUR TIMES the declared length, the server reads a quarter of it, and
    every later request is misaligned for ever with no error on either side
    (19.5 item 2). Both shapes of that mistake are refused here.
    """
    floats = array.array("f", [0.5] * (2 * 3 * 3))
    assert len(floats.tobytes()) == 4 * (2 * 3 * 3)  # the four-times, demonstrated

    with pytest.raises(TypeError, match="itemsize"):
        BgrFrame(2, 3, memoryview(floats))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="carries"):
        BgrFrame(2, 3, floats.tobytes())  # already flattened to bytes

    # the negative control: the same pixel count as uint8 is accepted
    assert BgrFrame(2, 3, bytes(18)).request_bytes()[8:] == bytes(18)


def test_the_pixels_are_never_touched_so_the_wire_stays_bgr() -> None:
    """19.5 item 3: the flip to RGB is the SERVER's job (`sidecar.py:300`).

    A client-side flip degrades detection instead of breaking it, and reads
    as a bad model rather than a bad byte order.
    """
    pixels = bytes([1, 2, 3, 4, 5, 6])  # two BGR pixels
    assert BgrFrame(1, 2, pixels).request_bytes()[8:] == pixels


# --------------------------------------------------------------------------
# 4. The wire double: a server thread that speaks 19.5 and nothing else
# --------------------------------------------------------------------------


def _response(faces: list[tuple[float, ...]], nk: int) -> bytes:
    out = bytearray(struct.pack("<II", len(faces), nk))
    # noqa UP031 here and below: the wire's own spelling, `sidecar.py:368`.
    rec = struct.Struct("<%df" % (RECORD_HEAD_FLOATS + WIRE_FLOATS_PER_KEYPOINT * nk))  # noqa: UP031
    for values in faces:
        out += rec.pack(*values)
    return bytes(out)


class _WireDouble:
    """An AF_UNIX server thread implementing the request/response of 19.5.

    It is not a sidecar: no model, no device, no pycoral, no venv. It exists
    to make the FRAMING testable, and it can be told to dribble its bytes so
    the read-until-n loop is exercised against short reads -- the failure
    that "works in a unit test with a 64x64 frame and fails on hardware".
    """

    def __init__(
        self,
        path: pathlib.Path,
        response: bytes,
        *,
        dribble: bool = False,
        hold: threading.Event | None = None,
    ) -> None:
        self.path = str(path)
        self.response = response
        self.dribble = dribble
        self.hold = hold
        self.requests: list[tuple[int, int, int]] = []
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(self.path)
        self._srv.listen(1)
        self._srv.settimeout(5.0)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    @staticmethod
    def _recvall(conn: socket.socket, n: int) -> bytes | None:
        buf = bytearray(n)
        view = memoryview(buf)
        got = 0
        while got < n:
            r = conn.recv_into(view[got:], n - got)
            if r == 0:
                return None
            got += r
        return bytes(buf)

    def _serve(self) -> None:
        try:
            conn, _ = self._srv.accept()
        except OSError:
            return
        with conn:
            conn.settimeout(5.0)
            while True:
                try:
                    hdr = self._recvall(conn, 8)
                    if hdr is None:
                        return
                    h, w = struct.unpack("<II", hdr)
                    payload = self._recvall(conn, h * w * 3)
                    if payload is None:
                        return
                    self.requests.append((h, w, len(payload)))
                    if self.hold is not None:
                        self.hold.wait(timeout=5.0)
                    if self.dribble:
                        for i in range(len(self.response)):
                            conn.sendall(self.response[i : i + 1])
                            time.sleep(0.001)
                    else:
                        conn.sendall(self.response)
                except OSError:
                    return

    def close(self) -> None:
        try:
            self._srv.close()
        except OSError:
            pass
        self._thread.join(timeout=5.0)


def _client(path: pathlib.Path, *, timeout: float = 5.0, cls=CoralFaceTracker):
    """A tracker in the externally-managed mode: it starts nothing."""
    return cls(
        CoralConfig(socket_path=str(path), connect_timeout_s=timeout), spawn=False
    )


#: One 5-keypoint face, eyes at x=0.4 and 0.6, y=0.5 -> eye midpoint (0.5, 0.5)
#: -> (0.0, 0.0) in the [-1,1] head-tracking frame.
FACE_A = (0.9, 0.4, 0.4, 0.6, 0.7, 0.4, 0.5, 0.6, 0.5, 0.5, 0.55, 0.45, 0.62, 0.55, 0.62)
FACE_B = (0.5, 0.1, 0.1, 0.2, 0.2, 0.12, 0.14, 0.18, 0.14, 0.15, 0.16, 0.13, 0.18, 0.17, 0.18)


def test_the_round_trip_parses_two_faces_and_aims_at_the_eyes(
    tmp_path: pathlib.Path,
) -> None:
    server = _WireDouble(tmp_path / "c.sock", _response([FACE_A, FACE_B], 5))
    tracker = _client(tmp_path / "c.sock")
    try:
        faces = tracker.get_all_faces(BgrFrame(4, 4, bytes(48)))
        assert len(faces) == 2
        assert server.requests == [(4, 4, 48)]
        first = faces[0]
        assert first.confidence == pytest.approx(0.9)
        assert first.bbox_norm == pytest.approx((0.4, 0.4, 0.2, 0.3))
        assert first.landmarks_norm is not None
        # the aim point is the EYE MIDPOINT, not the bbox centre: the bbox
        # centre here is (0.5, 0.55) -> (0.0, 0.1), which is NOT what is used
        # abs= because the wire is float32: 0.4 and 0.6 do not round-trip
        assert first.eye_center_norm == pytest.approx((0.0, 0.0), abs=1e-6)
        assert first.eye_center_norm != pytest.approx((0.0, 0.1), abs=1e-6)
    finally:
        tracker.close()
        server.close()


class _BareRecvTracker(CoralFaceTracker):
    """19.5 item 1's obvious form, written out so it can be seen to fail.

    `conn.recv(n)` "returns whatever is in the buffer -- for a small test
    frame, usually everything; for a real one, a fraction", and the unread
    remainder is then read as the next message's header. This subclass exists
    only to demonstrate that, the way D.1 wrote out the hoisted quiet-tick
    check as a subclass.
    """

    def _recvall(self, n: int) -> bytes:
        assert self._sock is not None
        return self._sock.recv(n)


def test_the_read_loop_survives_short_reads_and_the_bare_recv_does_not(
    tmp_path: pathlib.Path,
) -> None:
    """The real loop against a dribbling server, then the obvious form."""
    payload = _response([FACE_A, FACE_B], 5)

    server = _WireDouble(tmp_path / "a.sock", payload, dribble=True)
    tracker = _client(tmp_path / "a.sock")
    try:
        faces = tracker.get_all_faces(BgrFrame(4, 4, bytes(48)))
        assert len(faces) == 2  # read-until-n, byte by byte
    finally:
        tracker.close()
        server.close()

    server = _WireDouble(tmp_path / "b.sock", payload, dribble=True)
    bare = _client(tmp_path / "b.sock", cls=_BareRecvTracker)
    try:
        # `_round_trip` is called directly: `get_all_faces` is fail-soft and
        # would report this as an empty frame, which is precisely how the
        # bug hides. Raw, it is a short header.
        assert bare._connect()
        with pytest.raises(struct.error):
            bare._round_trip(BgrFrame(4, 4, bytes(48)))
        # and through the public surface it is silent: [] and a warning
        assert bare.get_all_faces(BgrFrame(4, 4, bytes(48))) == []
    finally:
        bare.close()
        server.close()


# --------------------------------------------------------------------------
# 5. The record layout: 19.5 item 4
# --------------------------------------------------------------------------


def test_the_wire_carries_two_floats_per_keypoint_and_the_model_three() -> None:
    assert WIRE_FLOATS_PER_KEYPOINT == 2
    assert MODEL_FLOATS_PER_KEYPOINT == 3
    assert wire_record_floats(5) == 15
    assert wire_record_floats(0) == 5
    assert record_struct(5).size == 60
    # the model's stride is a different number, and that IS the trap
    assert RECORD_HEAD_FLOATS + MODEL_FLOATS_PER_KEYPOINT * 5 == 20 != 15
    with pytest.raises(ValueError):
        wire_record_floats(-1)


def test_the_model_stride_read_by_hand_is_plausible_then_garbage() -> None:
    """Why this matters: the first face survives the mistake and the rest do not.

    Done by hand over a known response so the failure mode is on the record,
    not merely asserted: a reader using 3 floats per keypoint gets a first
    face whose score and bbox look right and a second face made of the first
    one's tail.
    """
    body = _response([FACE_A, FACE_B], 5)[8:]
    wrong = struct.Struct("<%df" % (RECORD_HEAD_FLOATS + 3 * 5))  # noqa: UP031
    first = wrong.unpack_from(body, 0)
    assert first[:5] == pytest.approx(FACE_A[:5])  # plausible
    # the second record starts 20 floats in, five floats past where it is
    assert len(body) < 2 * wrong.size  # there is not even enough data for two
    right = record_struct(5)
    assert right.unpack_from(body, right.size)[:5] == pytest.approx(FACE_B[:5])


class _ModelStrideTracker(CoralFaceTracker):
    """The same mistake inside the client, so the consequence is shown."""

    def _record_struct(self, nk: int) -> struct.Struct:
        return struct.Struct("<%df" % (RECORD_HEAD_FLOATS + 3 * nk))  # noqa: UP031


def test_a_wrong_stride_times_out_loudly_instead_of_returning_garbage(
    tmp_path: pathlib.Path,
) -> None:
    """The whole body is read in ONE `_recvall`, so a wrong stride starves.

    The old client read one record at a time, so the wrong stride produced a
    plausible first face and garbage after it. Here it asks the socket for
    bytes the server never sends, the read times out, and the fail-soft
    handler reports nothing at all -- a visible absence instead of an
    invisible corruption.
    """
    payload = _response([FACE_A, FACE_B], 5)

    server = _WireDouble(tmp_path / "ok.sock", payload)
    good = _client(tmp_path / "ok.sock", timeout=0.5)
    try:
        assert len(good.get_all_faces(BgrFrame(4, 4, bytes(48)))) == 2
    finally:
        good.close()
        server.close()

    server = _WireDouble(tmp_path / "bad.sock", payload)
    bad = _client(tmp_path / "bad.sock", timeout=0.5, cls=_ModelStrideTracker)
    try:
        assert bad._connect()
        with pytest.raises(OSError):  # socket.timeout is an OSError
            bad._round_trip(BgrFrame(4, 4, bytes(48)))
    finally:
        bad.close()
        server.close()


# --------------------------------------------------------------------------
# 6. One request in flight, and fail-soft
# --------------------------------------------------------------------------


def test_a_second_concurrent_request_raises_instead_of_interleaving(
    tmp_path: pathlib.Path,
) -> None:
    """19.5 item 5: no request id, `listen(1)`, one request per response.

    Two in-flight requests do not error on the wire -- they interleave and
    each reads the other's response. This makes the second one an exception,
    and the exception is NOT the fail-soft `[]`: it is a bug in the caller,
    not a device that is down.
    """
    hold = threading.Event()
    server = _WireDouble(tmp_path / "c.sock", _response([FACE_A], 5), hold=hold)
    tracker = _client(tmp_path / "c.sock")
    result: list[object] = []

    def first() -> None:
        result.append(tracker.get_all_faces(BgrFrame(4, 4, bytes(48))))

    worker = threading.Thread(target=first)
    try:
        worker.start()
        deadline = time.monotonic() + 3.0
        while not server.requests and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.requests, "the first request never reached the server"
        with pytest.raises(ConcurrentRequestError):
            tracker.get_all_faces(BgrFrame(4, 4, bytes(48)))
    finally:
        hold.set()
        worker.join(timeout=5.0)
        tracker.close()
        server.close()
    assert len(result) == 1 and len(result[0]) == 1  # type: ignore[arg-type]

    # seen to fail: once the first call has finished, the same call succeeds,
    # so the exception is about concurrency and not about the call itself
    assert not tracker._in_flight.locked()


def test_a_missing_sidecar_returns_an_empty_list_and_never_none(
    tmp_path: pathlib.Path,
) -> None:
    """19.5 item 11: "return `None` instead of `[]` and every caller's
    `for f in faces` becomes a `TypeError`"."""
    tracker = _client(tmp_path / "nothing-is-listening.sock", timeout=0.2)
    try:
        out = tracker.get_all_faces(BgrFrame(2, 2, bytes(12)))
        assert out == []
        assert out is not None and isinstance(out, list)
        for _ in out:  # the loop the `None` version breaks
            pass
    finally:
        tracker.close()


# --------------------------------------------------------------------------
# 7. The three rate limits are one decision
# --------------------------------------------------------------------------


def test_the_three_intervals_are_carried_together(stand_in: pathlib.Path) -> None:
    """"Copy all three or none" (19.5 item 11), made the only option.

    The behavioural half: a sidecar that dies at once does not become one
    `Popen` per tick. The seen-to-fail is the same loop with the interval
    set to zero, which spawns one process per attempt.
    """
    assert RETRY_CADENCE == RetryCadence(1.0, 2.0, 30.0)

    dies = stand_in.parent / "stand_in_exits.py"
    dies.write_text("raise SystemExit(0)\n", encoding="utf-8")
    cfg = _armed(stand_in, sidecar_path=str(dies))

    tracker = CoralFaceTracker(cfg)
    try:
        deadline = time.monotonic() + 3.0
        while tracker.sidecar_pid() is not None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert tracker.sidecar_pid() is None, "the stand-in was supposed to exit"
        for _ in range(3):
            tracker._ensure_sidecar()
        assert tracker.spawn_count == 1  # rate-limited, not once per attempt
    finally:
        tracker.close()

    unlimited = CoralFaceTracker(cfg, cadence=RetryCadence(0.0, 0.0, 0.0))
    try:
        for _ in range(3):
            deadline = time.monotonic() + 3.0
            while unlimited.sidecar_pid() is not None and time.monotonic() < deadline:
                time.sleep(0.01)
            unlimited._ensure_sidecar()
        assert unlimited.spawn_count == 4  # seen to fail: one per attempt
    finally:
        unlimited.close()


# --------------------------------------------------------------------------
# 8. The rate that is not carried
# --------------------------------------------------------------------------


def test_the_18_fps_comment_is_nowhere_in_the_code(  # noqa: N802
) -> None:
    """Task D.5 item 4: "about 18 FPS" is a comment with no measurement.

    A grep-as-test in D.1's shape: the number may appear in the explanation
    of why it is not carried, and nowhere else. `18` must not be a literal
    anywhere in the module, so it cannot be a timeout, a default or a rate.
    """
    path = pathlib.Path(__file__).resolve().parents[3] / "body/src/body/motion/coral.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    numbers = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
    ]
    assert 18 not in numbers and 18.0 not in numbers, numbers

    docstring = ast.get_docstring(tree) or ""
    assert source.count("18 FPS") == 1
    assert "18 FPS" in docstring
    assert "not carried" in docstring.lower()

    # seen to fail: the same check over a module that DID carry the number
    fake = ast.parse('"""d."""\nFPS = 18\nTIMEOUT_S = 1.0 / 18\n')
    fake_numbers = [
        node.value
        for node in ast.walk(fake)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
    ]
    assert 18 in fake_numbers
