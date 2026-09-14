"""The Coral Edge-TPU face tracker, behind a flag, OFF by default.

WHAT "OFF" MEANS HERE, AND THE SMALLER CLAIM IT IS

  `HEAD_TRACKER_TYPE`'s CODE default in the app this was lifted from is
  `"mediapipe"` (`config.py:128`); the branch that builds the Coral tracker
  is `ttype == "coral"` (`vision_subprocess.py:522`). The deployed robot's
  `.env` overrides the key, which is why results 37 C.1 found the sidecar
  running as a second process. So this module does NOT "turn the sidecar
  off": it returns the code to its own default and declines to arm the
  selector. That is the smaller and truer claim, and it is the one the
  tests make.

  The claim is worth making because of what the sidecar costs. Results 37
  C.1, by `/proc/<pid>/stat` deltas over a real 20 s interval: **45.45 % of
  one core and 58,056 kB RSS**, in its own virtualenv, out of the old app's
  84.65 % and 220.9 MB total. The sidecar is the DEARER HALF of the old
  app. "Off" therefore has to mean the process does not exist, not that it
  runs and is ignored -- which is why the load-bearing test in
  `tests/body/motion/test_coral_tracker.py` reads the kernel's own list of
  this process's children rather than asserting that a flag is false.

THE PREFIX, AND WHY THE ROBOT'S `.env` CANNOT ARM THIS BY ACCIDENT

  Every key here is `BODY_MOTION_CORAL_*`, read through the shell's `pick`
  (process environment, then the robot's `.env` file), never `os.environ` at
  import -- `motion/config.py` records why at length. The consequence worth
  stating for THIS module: the robot's live `.env` sets the old app's
  unprefixed `HEAD_TRACKER_TYPE=coral`, and that key is not read by anything
  in this package. Arming the shell's Coral path takes a second, differently
  spelled key that nobody has set. The default is not defended by a comment;
  it is defended by the name.

  The socket path default is deliberately NOT the old app's
  `/tmp/rrrobot_coral.sock` (`config.py:138`) for the same reason: a shell
  that defaulted to that path would, the first time both are installed,
  speak to a sidecar it does not own and did not start. Carry the reading
  method, not the values.

THE RATE IS NOT CARRIED

  "~18 FPS, TPU-bound" is a comment at `vision/coral_tracker.py:12` (and
  again at `config.py:134`) with **no measurement on this box or any
  other**. It is not in any docstring here as a fact, it is not a timeout,
  and it is not a default. Nothing in this module is derived from it. The
  one timeout present -- `connect_timeout_s`, 5.0 s -- is carried verbatim
  from the old client's constructor default (`coral_tracker.py:69`) and has
  no relation to the frame rate. If Part E's flag decision needs a rate, it
  has to be measured: a Coral device, the sidecar running against it, and a
  count of completed request/response round trips over a wall-clock
  interval, on the robot. Nothing on gx10-1 can produce that number.

UNTESTED UNTIL A ROBOT WITH A CORAL

  There is **no Coral device and no sidecar process on gx10-1**, and this
  package does not ship the sidecar (it lives in the old app's tree and runs
  in its own numpy<2 virtualenv -- that separation is the whole design,
  `docs/rules/body-motion.md` section 13). Everything below has therefore
  been exercised only against a wire double: a test-local AF_UNIX server
  thread that speaks the protocol of `docs/rules/body-motion.md` 19.5 and
  nothing else. Specifically UNTESTED:

    * that the byte stream this builds is what `coral/sidecar.py` decodes,
      end to end, against a real Edge TPU;
    * every server-side item of 19.5 (`os._exit` over `sys.exit`, the
      unlink-before-bind, the chmod between bind and listen, the watchdog
      thread started before the model opens, the BGR->RGB flip being the
      server's job) -- none of that is this file's code, and none of it is
      carried here;
    * the respawn path against a real Edge-TPU USB re-enumeration
      (google-coral/edgetpu#536), which is what the respawn exists for;
    * any latency, rate or cost figure of the armed path on this hardware.

  What HAS been exercised is the framing, the read-until-n loop against a
  server that dribbles bytes, the record arithmetic, the fail-soft return,
  the three retry cadences, and -- the one that matters most -- that the
  unarmed path creates no process.

THE TRAPS, MADE IMPOSSIBLE RATHER THAN NAMED (`docs/rules/body-motion.md` 19.5)

  D.1's pattern, now the project's rule for this lift. Six of 19.5's eleven
  items are client-side and each one's "obvious form" is written out of
  reach rather than warned about:

  1. SHORT READS (19.5 item 1). `_recvall` is a read-until-n loop over a
     `memoryview`, raising `ConnectionError` on a zero-length read. A bare
     `recv(n)` "works in a unit test with a 64x64 frame and fails on
     hardware", desynchronising the stream permanently. The obvious form is
     written out as a subclass in the tests, run against a server that
     dribbles, and fails there.

  2. THE FRAME'S dtype (19.5 item 2). The old client's load-bearing half is
     `np.ascontiguousarray(img, dtype=np.uint8)`: hand it a float32 frame
     and `tobytes()` emits four times the declared length, the server reads
     a quarter of it, and every later request is misaligned for ever, with
     no exception and no log on either side. There is no coercion here to
     forget, because there is no array: `BgrFrame` takes bytes and CHECKS
     `len(data) == height * width * 3` before anything is sent, and rejects
     a buffer whose itemsize is not 1. A float32 frame is a `TypeError` at
     construction; a wrong-sized one is a `ValueError`. Neither reaches the
     socket, so the client can never be the cause of a desync.

  3. BYTE ORDER (19.5 item 3). The wire is BGR and the flip is the SERVER's
     job; a client that flips "because the tracker reads RGB" degrades
     detection rather than breaking it, and reads as a bad model. This
     module never touches the pixels -- the camera's bytes go out
     untouched -- and the type that carries them is named `BgrFrame` so the
     order is in the call site rather than in a docstring on another host.

  4. THE RECORD LAYOUT (19.5 item 4). The model emits `(kx, ky, kconf)`;
     the wire carries `(kx, ky)`. A reader that assumes the wire matches the
     model runs off the end of the first record and every face after the
     first is garbage while the first stays plausible. Two defences: the
     arithmetic is one function, `wire_record_floats`, used by the size and
     the unpack both; and the whole response body is read in ONE `_recvall`
     of `n * record_size` bytes, so a reader with the wrong stride asks the
     socket for bytes the server never sends and gets a timeout -- loud --
     instead of a plausible first face.

  5. ONE REQUEST IN FLIGHT (19.5 item 5). `listen(1)`, no request id: two
     concurrent requests do not error, they interleave, and each reads the
     other's response. A non-blocking lock here turns the second concurrent
     call into `ConcurrentRequestError` instead. That exception is raised
     OUTSIDE the fail-soft envelope on purpose (see item 6): it is a
     programming error, not a device failure.

  6. FAIL-SOFT PER CALL, FAIL-VISIBLY PER POLICY (19.5 item 11, section 13).
     `get_all_faces` returns `[]` -- never `None`, never raising -- when the
     sidecar is down, and the three rate limits are one frozen object,
     `RETRY_CADENCE`, so "copy all three or none" is not a warning but the
     only shape available. The policy half: arming Coral with no sidecar or
     no model raises `CoralNotConfigured` at selection. There is no silent
     fall back to a lesser tracker, because a silent fallback is how you
     ship a robot that is quietly worse.

  7. THE SPAWN ENVIRONMENT (19.5 item 9). Production passes `env=None`, i.e.
     inherit. There is no `spawn_env` parameter on this class at all, so the
     hygienic-looking curated env cannot be passed.

  8. `--parent-pid` (19.5 item 10). The watchdog watches whoever spawned it;
     wiring the app's pid instead leaves an orphan holding the TPU. So the
     pid is not a parameter: `sidecar_command()` takes `os.getpid()` itself,
     because the only correct value is the pid of the process that spawns
     the sidecar, and that is by construction the process calling this
     function.

  Item 6 (unlink/chmod/listen), item 7 (`os._exit`) and item 8 (the watchdog
  before the model open) are server-side and do not apply: this package does
  not implement the sidecar and must not. Item 3's server half likewise.
"""

from __future__ import annotations

import logging
import math
import os
import socket
import struct
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .config import PREFIX

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# The wire, as `docs/rules/body-motion.md` 19.5 records it
# --------------------------------------------------------------------------

#: `coral_tracker.py:41`, `sidecar.py:56`. Request header `(h, w)`; response
#: header `(n, nk)`. Little-endian, and the same struct for both by design.
HDR = struct.Struct("<II")

#: `sidecar.py:24`. Bytes per pixel on the wire. BGR, uint8, no padding.
BYTES_PER_PIXEL = 3

#: `sidecar.py:25-28`. Every response record starts with these five floats:
#: score, x1, y1, x2, y2 -- bbox xyxy normalised to [0,1] of the FULL frame.
RECORD_HEAD_FLOATS = 5

#: `sidecar.py:363-368`. The wire carries (kx, ky) per keypoint.
WIRE_FLOATS_PER_KEYPOINT = 2

#: `sidecar.py:19-21`. The MODEL's own layout is C = 4 + 1 + K*3: the server
#: drops the per-keypoint confidence before packing. Spelled here only so
#: that the difference between this and the constant above is a fact in the
#: file rather than a surprise in a stack trace. NOTHING reads it.
MODEL_FLOATS_PER_KEYPOINT = 3


def wire_record_floats(nk: int) -> int:
    """Floats in one response record for a model with `nk` keypoints.

    `5 + 2*nk`. The arithmetic "appears independently in both files and must
    stay in step" (19.5 item 4) -- `sidecar.py:368` and
    `coral_tracker.py:190`. Here it appears once and both the record size
    and the unpack take it from this function, so they cannot drift.

    `nk` is the KEYPOINT COUNT, not the float count. That is the whole trap:
    a reader that treats the header's `nk` as floats, or that uses the
    model's 3-per-keypoint layout, consumes too much of the first record and
    every face after it is garbage while the first stays plausible.
    """
    if nk < 0:
        raise ValueError(f"keypoint count cannot be negative: {nk}")
    return RECORD_HEAD_FLOATS + WIRE_FLOATS_PER_KEYPOINT * nk


def record_struct(nk: int) -> struct.Struct:
    """`struct.Struct("<%df" % (5 + 2*nk))` -- `coral_tracker.py:190`."""
    # The percent form is carried verbatim from BOTH ends of the wire
    # (`sidecar.py:368`, `coral_tracker.py:190`), because 19.5 item 4 turns
    # on this arithmetic "appearing independently in both files" and staying
    # in step. Keeping the spelling identical is what makes a diff between
    # the two readable at all.
    return struct.Struct("<%df" % wire_record_floats(nk))  # noqa: UP031


@dataclass(frozen=True)
class BgrFrame:
    """A full frame as the wire wants it: BGR, uint8, exactly h*w*3 bytes.

    The name carries the byte order because the byte order is part of the
    wire format and, in the source this came from, lives only in a module
    docstring on the other side of a socket (`sidecar.py:23-28`). The flip to
    RGB is the SERVER's job (`sidecar.py:300`). Nothing here touches pixels.

    The length check is not a nicety. It is the replacement for the old
    client's `dtype=np.uint8` coercion, which is the one thing standing
    between a normalised float32 frame and a permanently desynchronised
    stream (19.5 item 2). A frame that does not describe itself truthfully
    never reaches `sendall`.

    UNTESTED: that this is the layout the camera's lores branch actually
    hands over. The shell's camera does not deliver raw BGR to anything yet,
    and no frame from a real device has ever been put in one of these.
    """

    height: int
    width: int
    data: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.height, int) or not isinstance(self.width, int):
            raise TypeError(
                f"height and width are pixel counts, not "
                f"{type(self.height).__name__}/{type(self.width).__name__}"
            )
        if self.height <= 0 or self.width <= 0:
            raise ValueError(f"frame must have area: {self.width}x{self.height}")
        view = memoryview(self.data)
        if view.itemsize != 1:
            raise TypeError(
                f"the wire is uint8 BGR; this buffer has itemsize "
                f"{view.itemsize} (format {view.format!r}). A float frame "
                "would send four times the declared length and desynchronise "
                "the stream for ever -- rules 19.5 item 2."
            )
        expected = self.height * self.width * BYTES_PER_PIXEL
        if view.nbytes != expected:
            raise ValueError(
                f"frame declares {self.width}x{self.height} = {expected} bytes "
                f"but carries {view.nbytes}. The header is what the server "
                "reads; a mismatch misaligns every later request."
            )

    def request_bytes(self) -> bytes:
        """Header plus payload, as ONE buffer for ONE `sendall`.

        `coral_tracker.py:188` sends `_HDR.pack(h, w) + frame.tobytes()` in a
        single call. Two sends would be correct on a stream socket and are
        still not what the far side was written against; one is what is
        carried.
        """
        return HDR.pack(self.height, self.width) + bytes(self.data)


@dataclass(frozen=True)
class CoralFace:
    """One detection, in the normalised coordinates the wire uses.

    `bbox_norm` is `(x, y, w, h)` and `landmarks_norm` is the five ArcFace
    points `(left_eye, right_eye, nose, left_mouth, right_mouth)` ordered by
    image-x, or `None` for a bbox-only model -- both in [0,1] of the full
    frame. `eye_center_norm` is in [-1,1] with top-left `(-1,-1)`, which is
    the head-tracking convention of the tracker surface this replaces.

    THE AIM POINT IS THE EYES, NOT THE BBOX CENTRE, and that is a fix rather
    than a preference (`coral_tracker.py:197-204`): "The bbox centre sits at
    mid-face (~nose); for a turned / three-quarter face it rides the
    cheek-ear midline, horizontally offset from the eyes by up to ~10deg ...
    the 'robot holds a ~10deg offset when I'm turned toward my monitor, but
    is accurate when I face it' bug." The bbox centre is used only when a
    detection has no landmarks at all.
    """

    bbox_norm: tuple[float, float, float, float]
    landmarks_norm: tuple[tuple[float, float], ...] | None
    eye_center_norm: tuple[float, float]
    roll: float
    confidence: float


def arcface_landmarks(
    kps: Sequence[tuple[float, float]],
) -> tuple[tuple[tuple[float, float], ...] | None, float]:
    """Order 5 keypoints into ArcFace order by image-x, and take the roll.

    `coral_tracker.py:164-176` verbatim in behaviour: robust to a mirrored
    face, and `(None, 0.0)` for anything that is not a 5-point model.
    """
    if len(kps) != 5:
        return None, 0.0
    e0, e1, nose, m0, m1 = kps
    eye_l, eye_r = (e0, e1) if e0[0] <= e1[0] else (e1, e0)
    mouth_l, mouth_r = (m0, m1) if m0[0] <= m1[0] else (m1, m0)
    roll = float(math.atan2(eye_r[1] - eye_l[1], eye_r[0] - eye_l[0]))
    return (eye_l, eye_r, nose, mouth_l, mouth_r), roll


# --------------------------------------------------------------------------
# Configuration: eight keys, all `BODY_MOTION_CORAL_*`
# --------------------------------------------------------------------------

#: The prefixed spelling of the old app's `HEAD_TRACKER_TYPE` (`config.py:128`).
#: It lives under the CORAL prefix because the sidecar is the only tracker
#: this package can arm: every other value of it means "not the sidecar".
TRACKER_TYPE_KEY = "CORAL_TRACKER_TYPE"

#: `config.py:128`. The CODE default, which is not what the deployed robot
#: runs -- see the module docstring.
DEFAULT_TRACKER_TYPE = "mediapipe"

#: The value of `TRACKER_TYPE_KEY` that arms the sidecar
#: (`vision_subprocess.py:522`).
CORAL = "coral"

#: Deliberately not the old app's `/tmp/rrrobot_coral.sock` (`config.py:138`).
DEFAULT_SOCKET = "/tmp/body_coral.sock"

#: `config.py:137`, expanded the way the old app expands it.
DEFAULT_VENV_PYTHON = "~/coral-venv/bin/python"

#: `coral_tracker.py:69`. Not derived from any frame rate.
DEFAULT_CONNECT_TIMEOUT_S = 5.0

CORAL_KEYS: tuple[str, ...] = (
    TRACKER_TYPE_KEY,
    "CORAL_SOCKET",
    "CORAL_VENV_PYTHON",
    "CORAL_SIDECAR",
    "CORAL_MODEL",
    "CORAL_SCORE",
    "CORAL_IOU",
    "CORAL_CONNECT_TIMEOUT_S",
)


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


class CoralNotConfigured(ValueError):
    """Coral was armed without the two paths it cannot be run without.

    Raised at selection, not at the first frame. The alternative -- return
    `None` and let a lesser tracker take over -- is the silent degradation
    section 13 calls out: "Policy is stay-on-coral / fail-visibly -- there is
    no CPU fallback." Fail-soft is per CALL; the policy is not soft.
    """


@dataclass(frozen=True)
class RetryCadence:
    """The three rate limits, as one object because they are one decision.

    `coral_tracker.py:42-44`. "The three intervals are not tuning -- they are
    what stops a hard-wedged device from turning a 25 Hz tick into 25
    `connect()` calls and 25 `Popen`s per second. **Copy all three or none**"
    (19.5 item 11). Copying all three is the only thing this shape allows.
    """

    reconnect_min_interval_s: float = 1.0
    respawn_min_interval_s: float = 2.0
    down_warn_interval_s: float = 30.0


RETRY_CADENCE = RetryCadence()


@dataclass(frozen=True)
class CoralConfig:
    """The eight `BODY_MOTION_CORAL_*` values. Frozen; read from any thread."""

    tracker_type: str = DEFAULT_TRACKER_TYPE
    socket_path: str = DEFAULT_SOCKET
    venv_python: str = field(
        default_factory=lambda: os.path.expanduser(DEFAULT_VENV_PYTHON)
    )
    #: Absent by default: this package does NOT ship the sidecar. The old
    #: app's copy is `rrrobot/coral/sidecar.py` in its own tree, run by its
    #: own numpy<2 interpreter.
    sidecar_path: str = ""
    #: Absent by default for the same reason: the `.tflite` ships with the
    #: old app (`rrrobot/coral/models/`), not with this wheel. The old app's
    #: `""` -> bundled-model fallback (`vision_subprocess.py:538`) is
    #: therefore NOT carried; there is nothing here to fall back to, and a
    #: path that silently resolves to a file this wheel does not contain is
    #: worse than a refusal.
    model_path: str = ""
    score: float = 0.4
    iou: float = 0.5
    connect_timeout_s: float = DEFAULT_CONNECT_TIMEOUT_S

    @property
    def arms_the_sidecar(self) -> bool:
        """Is the flag on? `ttype == "coral"`, `vision_subprocess.py:522`.

        Case-folded because the old app lower-cases the value as it reads it
        (`config.py:128`, `.lower()`), and stripped because a value out of a
        `.env` file carries whatever whitespace the line had.
        """
        return self.tracker_type.strip().lower() == CORAL

    def missing(self) -> tuple[str, ...]:
        """Which required keys are unset. Empty when the sidecar can be run."""
        out = []
        if not self.sidecar_path:
            out.append(PREFIX + "CORAL_SIDECAR")
        if not self.model_path:
            out.append(PREFIX + "CORAL_MODEL")
        return tuple(out)

    @classmethod
    def from_pick(cls, pick: Callable[[str], str | None]) -> CoralConfig:
        """Build from the shell's `pick`: process environment, then `.env`.

        Same shape and same reasons as `MotionConfig.from_pick`. `pick` is
        passed in rather than reached for, and nothing here reads
        `os.environ` at import.
        """

        def get(key: str) -> str | None:
            return pick(PREFIX + key)

        return cls(
            tracker_type=get(TRACKER_TYPE_KEY) or cls.tracker_type,
            socket_path=get("CORAL_SOCKET") or cls.socket_path,
            venv_python=get("CORAL_VENV_PYTHON")
            or os.path.expanduser(DEFAULT_VENV_PYTHON),
            sidecar_path=get("CORAL_SIDECAR") or cls.sidecar_path,
            model_path=get("CORAL_MODEL") or cls.model_path,
            score=_as_float(get("CORAL_SCORE"), cls.score),
            iou=_as_float(get("CORAL_IOU"), cls.iou),
            connect_timeout_s=_as_float(
                get("CORAL_CONNECT_TIMEOUT_S"), cls.connect_timeout_s
            ),
        )

    def sidecar_command(self) -> list[str]:
        """The launch argv, `vision_subprocess.py:539-547`.

        `--parent-pid` IS NOT A PARAMETER. The watchdog watches whoever
        spawned it (`sidecar.py:372-379`); the only correct value is the pid
        of the process that spawns the sidecar, and that is by construction
        the process calling this method. Passing it in is how 19.5 item 10
        happens -- the app's pid wired instead of the spawner's, a vision
        subprocess that dies leaving an orphan holding the TPU, and the next
        respawn spawning a second one against a device already open.
        """
        missing = self.missing()
        if missing:
            raise CoralNotConfigured(
                "coral is armed but unrunnable: set " + ", ".join(missing)
            )
        return [
            self.venv_python,
            self.sidecar_path,
            "--socket",
            self.socket_path,
            "--model",
            self.model_path,
            "--score",
            str(self.score),
            "--iou",
            str(self.iou),
            "--parent-pid",
            str(os.getpid()),
        ]


class ConcurrentRequestError(RuntimeError):
    """A second request while one was in flight.

    The protocol has no request id and the server is `listen(1)` with one
    request per response (`sidecar.py:428`, `341-369`). Two in-flight
    requests do not error on the wire -- they interleave, and each reads the
    other's response (19.5 item 5). This turns that into an exception, and it
    is deliberately NOT caught by the fail-soft handler: a device that is
    down is an operating condition, and two threads sharing one socket is a
    bug in the caller.
    """


class CoralFaceTracker:
    """Socket client to the Coral sidecar that also OWNS its lifecycle.

    `full_frame_only` is carried (`coral_tracker.py:61`) and is part of the
    seam: it tells a consumer not to do ROI cropping, because "the sidecar
    runs the face model on the WHOLE frame on the Edge TPU, so there is no
    crop to fall out of" (`sidecar.py:9-13`). A crop is cheap until the
    target leaves it.

    Constructing one SPAWNS the sidecar, up front, so the Edge TPU warms
    while the rest of the body starts (`coral_tracker.py:82-84`). That is
    also why the selector below does not construct one unless the flag is
    on: constructing is starting a 45.45 %-of-a-core process.

    UNTESTED UNTIL A ROBOT WITH A CORAL: everything downstream of a real
    `--model` load. No Edge TPU has ever answered one of these requests.
    """

    full_frame_only = True

    def __init__(
        self,
        config: CoralConfig,
        *,
        cadence: RetryCadence = RETRY_CADENCE,
        spawn: bool = True,
    ) -> None:
        """`spawn=False` is the old client's externally-managed mode.

        `coral_tracker.py:95-96`: with no `spawn_cmd` the client owns no
        process and only connects to whatever is already listening. It is
        carried because it is the only way to exercise the wire without
        starting anything, and it is never what the selector builds.
        """
        self._config = config
        self._cadence = cadence
        self._cmd: list[str] | None = config.sidecar_command() if spawn else None
        self._proc: subprocess.Popen[bytes] | None = None
        self._sock: socket.socket | None = None
        self._last_connect_attempt = 0.0
        self._last_spawn = 0.0
        self._last_down_warn = 0.0
        self._spawn_count = 0
        self._warned = False
        #: Non-blocking: see `ConcurrentRequestError`.
        self._in_flight = threading.Lock()
        if spawn:
            self._ensure_sidecar()

    # -- lifecycle ---------------------------------------------------------

    @property
    def spawn_count(self) -> int:
        return self._spawn_count

    def sidecar_pid(self) -> int | None:
        """The live sidecar's pid, or None. For a status surface and tests."""
        if self._proc is not None and self._proc.poll() is None:
            return self._proc.pid
        return None

    def _sidecar_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _ensure_sidecar(self) -> bool:
        """Guarantee a live sidecar, respawning a dead one, rate-limited.

        `coral_tracker.py:90-125`. The respawn is the recovery story for the
        Edge-TPU USB re-enumeration (google-coral/edgetpu#536): the sidecar
        exits rather than retrying for ever, and this puts a fresh one
        against the re-enumerated device.

        NOTE `env` is never passed to `Popen` -- see the module docstring,
        trap 7. The interpreter is an absolute path; nothing else in the
        child's environment is pinned by the command line.
        """
        if self._cmd is None:
            return False
        if self._sidecar_alive():
            return True
        now = time.monotonic()
        since_spawn = now - self._last_spawn
        if self._spawn_count and since_spawn < self._cadence.respawn_min_interval_s:
            return False
        since_warn = now - self._last_down_warn
        if self._proc is not None and since_warn >= self._cadence.down_warn_interval_s:
            log.warning(
                "coral sidecar down (rc=%s, respawn #%d) -- the Edge-TPU likely "
                "re-enumerated or wedged. Relaunching; face tracking is paused "
                "until it recovers. If this persists, physically replug the Coral.",
                self._proc.poll(),
                self._spawn_count + 1,
            )
            self._last_down_warn = now
        self._drop_socket()
        self._last_spawn = now
        self._spawn_count += 1
        try:
            self._proc = subprocess.Popen(self._cmd)
        except Exception as e:  # noqa: BLE001
            log.error("coral sidecar launch failed: %s", e)
            self._proc = None
            return False
        log.info("coral sidecar launched (pid=%s, #%d)", self._proc.pid, self._spawn_count)
        return True

    def _drop_socket(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _connect(self) -> bool:
        now = time.monotonic()
        if self._last_connect_attempt and (
            now - self._last_connect_attempt < self._cadence.reconnect_min_interval_s
        ):
            return False
        self._last_connect_attempt = now
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(self._config.connect_timeout_s)
            s.connect(self._config.socket_path)
        except OSError as e:
            if not self._warned:
                log.warning(
                    "coral sidecar not reachable at %s (%s) -- no faces until it is up",
                    self._config.socket_path,
                    e,
                )
                self._warned = True
            self._sock = None
            return False
        self._sock = s
        self._warned = False
        log.info("coral tracker connected to sidecar at %s", self._config.socket_path)
        return True

    # -- the wire ----------------------------------------------------------

    def _recvall(self, n: int) -> bytes:
        """Read exactly `n` bytes or raise. 19.5 item 1, and never a bare recv.

        `SOCK_STREAM` gives short reads. `recv(n)` returns whatever is in the
        buffer -- for a 64x64 test frame usually everything, for a real frame
        a fraction -- and the unread remainder is then read as the next
        message's header, desynchronising the stream permanently with no
        error anywhere. The obvious form is written out as a subclass in the
        tests and fails there against a server that dribbles.
        """
        if n == 0:
            return b""
        sock = self._sock
        if sock is None:
            raise ConnectionError("no connection to the coral sidecar")
        buf = bytearray(n)
        view = memoryview(buf)
        got = 0
        while got < n:
            r = sock.recv_into(view[got:], n - got)
            if r == 0:
                raise ConnectionError("sidecar closed the connection")
            got += r
        return bytes(buf)

    def _record_struct(self, nk: int) -> struct.Struct:
        """The response record's layout, as one overridable seam.

        A method rather than a direct call so that the obvious-but-wrong
        stride -- the model's three floats per keypoint -- can be written out
        as a subclass in the tests and SHOWN to fail, the way D.1 wrote out
        the hoisted quiet-tick check. It is never overridden in this package.
        """
        return record_struct(nk)

    def get_all_faces(self, frame: BgrFrame) -> list[CoralFace]:
        """One request, one response. `[]` on any device or socket failure.

        Fail-soft per call (19.5 item 11): "if the sidecar isn't up or a
        request fails, `get_all_faces` returns `[]` and reconnects on a later
        tick". `[]` and not `None`, because "every caller's `for f in faces`
        becomes a `TypeError`" otherwise.

        The two exceptions that DO escape are the caller's own errors, not
        the device's: `ConcurrentRequestError`, and whatever `BgrFrame`
        raised before the caller ever got here.
        """
        if not self._in_flight.acquire(blocking=False):
            raise ConcurrentRequestError(
                "a coral request is already in flight; the protocol has no "
                "request id, so a second one would interleave (rules 19.5 "
                "item 5), not fail"
            )
        try:
            self._ensure_sidecar()
            if self._sock is None and not self._connect():
                return []
            try:
                return self._round_trip(frame)
            except Exception as e:  # noqa: BLE001
                log.warning(
                    "coral sidecar request failed (%s) -- will reconnect/respawn", e
                )
                self._drop_socket()
                return []
        finally:
            self._in_flight.release()

    def _round_trip(self, frame: BgrFrame) -> list[CoralFace]:
        sock = self._sock
        if sock is None:
            raise ConnectionError("no connection to the coral sidecar")
        sock.sendall(frame.request_bytes())
        n, nk = HDR.unpack(self._recvall(HDR.size))
        rec = self._record_struct(nk)
        # ONE read of the whole body, not one per record: a reader with the
        # wrong stride then asks for bytes the server never sends and times
        # out, instead of parsing a plausible first face and garbage after
        # it (19.5 item 4).
        body = self._recvall(n * rec.size)
        faces: list[CoralFace] = []
        for i in range(n):
            vals = rec.unpack_from(body, i * rec.size)
            score, x1, y1, x2, y2 = vals[:5]
            kps = [
                (vals[RECORD_HEAD_FLOATS + 2 * k], vals[RECORD_HEAD_FLOATS + 1 + 2 * k])
                for k in range(nk)
            ]
            landmarks_norm, roll = arcface_landmarks(kps)
            if landmarks_norm is not None:
                (elx, ely), (erx, ery) = landmarks_norm[0], landmarks_norm[1]
                ex, ey = (elx + erx) * 0.5, (ely + ery) * 0.5
            else:
                ex, ey = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            faces.append(
                CoralFace(
                    bbox_norm=(x1, y1, x2 - x1, y2 - y1),
                    landmarks_norm=landmarks_norm,
                    eye_center_norm=(ex * 2.0 - 1.0, ey * 2.0 - 1.0),
                    roll=roll,
                    confidence=score,
                )
            )
        return faces

    # -- teardown ----------------------------------------------------------

    def close(self) -> None:
        """Deliberate teardown: stop respawning, drop the socket, end the child.

        `coral_tracker.py:238-255`. Clearing the command first is what makes
        this a teardown rather than a respawn -- `_ensure_sidecar` returns
        False for ever after.
        """
        self._cmd = None
        self._drop_socket()
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2.0)
            except Exception:  # noqa: BLE001
                try:
                    self._proc.kill()
                    self._proc.wait(timeout=2.0)
                except Exception:  # noqa: BLE001
                    pass
            self._proc = None


def select_tracker(config: CoralConfig) -> CoralFaceTracker | None:
    """The selector. `None` unless the flag is on -- and nothing else happens.

    When the flag is off this builds no command, opens no socket, and starts
    no process: it returns before `CoralFaceTracker` is named. That is the
    whole of "off means the sidecar process does not exist", and
    `test_off_means_the_sidecar_process_does_not_exist` proves it from the
    kernel's list of this process's children rather than from this flag.

    When the flag is on and the sidecar or model path is unset, this raises
    `CoralNotConfigured` rather than returning `None`: there is no silent
    fallback to a lesser tracker (section 13, stay-on-coral / fail-visibly).
    """
    if not config.arms_the_sidecar:
        log.info(
            "head tracker is %r: the coral sidecar is not armed and no sidecar "
            "process is started",
            config.tracker_type,
        )
        return None
    return CoralFaceTracker(config)


__all__ = [
    "BYTES_PER_PIXEL",
    "CORAL",
    "CORAL_KEYS",
    "DEFAULT_CONNECT_TIMEOUT_S",
    "DEFAULT_SOCKET",
    "DEFAULT_TRACKER_TYPE",
    "DEFAULT_VENV_PYTHON",
    "HDR",
    "MODEL_FLOATS_PER_KEYPOINT",
    "RECORD_HEAD_FLOATS",
    "RETRY_CADENCE",
    "TRACKER_TYPE_KEY",
    "WIRE_FLOATS_PER_KEYPOINT",
    "BgrFrame",
    "ConcurrentRequestError",
    "CoralConfig",
    "CoralFace",
    "CoralFaceTracker",
    "CoralNotConfigured",
    "RetryCadence",
    "arcface_landmarks",
    "record_struct",
    "select_tracker",
    "wire_record_floats",
]
