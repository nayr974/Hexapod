"""The shell's configuration, and where it is allowed to come from.

THE ENV FILE IS NAMED, NEVER DERIVED

  results 37 B.1.3 found that the live `.env` at
  `/venvs/apps_venv/lib/python3.12/.env` is at that path by ACCIDENT: the
  deployed app does `Path(__file__).parent.parent.parent` (`config.py:15-16`)
  and that happens to land two directories above `site-packages`. The read's
  own warning is "any package installed into the same venv that copies this
  idiom loads the same file" -- which is true of this package, installed into
  exactly that venv, and it would be true of the NEXT one at a different
  depth for a different file.

  So the path is a literal here (`DEFAULT_ENV_FILE`), overridable by
  `BODY_ENV_FILE`, and the shell logs which file it read and how many keys it
  took. It never walks up from `__file__`.

PROCESS ENVIRONMENT WINS

  Same precedence `python-dotenv`'s `load_dotenv` gives the deployed app: a
  value already in the environment is not overwritten by the file. That is
  what lets the orchestrator run the shell with one value changed, from one
  command line, without editing the robot's `.env` -- and editing the
  robot's `.env` is a change to the robot with a way back to write first.

NO SECRET IS EVER LOGGED OR RETURNED IN A STATUS

  `token` is carried in the config object and masked by `masked_summary()`,
  which is the only thing that goes to the journal or the local surface.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

#: results 37 B.1.3, verified on the Pi 2026-09-14: the live file, 12,934
#: bytes, sha256 63cd6722...  Named, not derived (see the module docstring).
DEFAULT_ENV_FILE = "/venvs/apps_venv/lib/python3.12/.env"

#: results 37 B.1.5: free the moment the old app stops, and taking it means
#: perception's `DEFAULT_CAMERA_URL` (`perception/ingest_head.py:105`,
#: `http://192.168.88.2:8765/camera/latest.jpg`) needs no change.
DEFAULT_HTTP_PORT = 8765

#: results 37 B.1.1: the daemon's own API, unauthenticated, one app at a time.
DEFAULT_DAEMON_BASE = "http://127.0.0.1:8000"

#: The app the way-back route restarts (results 37 B.1.7).
DEFAULT_PREVIOUS_APP = "rrrobot"

#: Keys read from the robot's `.env` as the deployed app spells them
#: (results 37 B.1, `15-env.txt`: REACHYD_URL and REACHYD_TOKEN are keys 1
#: and 2 of the 40 active ones).
ENV_BRAIN_URL = "REACHYD_URL"
ENV_BRAIN_TOKEN = "REACHYD_TOKEN"

#: New in this slice. Contract 2.0: "the body checks ... `brain_id` against
#: the one value its env file names". Unset means the value is logged and
#: reported but not enforced -- see `Config.brain_id`.
ENV_BRAIN_ID = "REACHYD_BRAIN_ID"

#: The OLD app's four camera keys, spelled once each, read only so the shell
#: can SAY what the robot is set to. `docs/rules/body-camera.md` section 11
#: read them from `body/env/robot.env` (results 37 B.1.8, pulled from the Pi
#: 2026-09-14T03:02:50Z, 12,934 bytes, sha256
#: 63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31) and the
#: useful result was which are ABSENT: `RRROBOT_OWN_CAMERA=1` is set,
#: `REACHY_CAMERA_MODE` is commented out on the line above it (so the old app
#: discovers the mode from the daemon's `/api/camera/specs`), and
#: `RRROBOT_LORES_FPS` / `RRROBOT_JPEG_FPS` are not in the file at all, so the
#: robot runs the code defaults 15 and 8.
#:
#: NONE of them is the shell's switch. Section 11's port note: "carry the
#: reading method, not the values ... the one that must not be inherited by
#: accident is `RRROBOT_OWN_CAMERA` -- a shell that owns the camera while the
#: daemon still does is the two-sided switch half-reverted", which section 1
#: names as "a camera nobody owns". The shell's own switch is `BODY_CAMERA`
#: and its own rates are `BODY_CAMERA_LORES_FPS` / `BODY_CAMERA_JPEG_FPS`,
#: whose DEFAULTS are the numbers above -- carried as a starting point with
#: their provenance written down, not read out of the robot at runtime.
ENV_OWN_CAMERA = "RRROBOT_OWN_CAMERA"
ENV_CAMERA_MODE = "REACHY_CAMERA_MODE"
ENV_LORES_FPS = "RRROBOT_LORES_FPS"
ENV_JPEG_FPS = "RRROBOT_JPEG_FPS"
OLD_APP_CAMERA_KEYS: tuple[str, ...] = (
    ENV_OWN_CAMERA,
    ENV_CAMERA_MODE,
    ENV_LORES_FPS,
    ENV_JPEG_FPS,
)


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _as_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def parse_env_file(path: str | Path) -> dict[str, str]:
    """`KEY=value` lines, `#` comments, optional `export `, quotes stripped.

    Twenty lines instead of `python-dotenv` (which IS in apps_venv, as a
    declared dependency of the deployed rrrobot wheel) because this package
    imports the standard library only and the format is this small. Anything
    it cannot parse is skipped rather than raised on: a malformed line in the
    robot's `.env` must not be the reason the robot has no app.
    """
    out: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if not key or not (key[0].isalpha() or key[0] == "_"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        out[key] = value
    return out


@dataclass
class Config:
    """Everything the shell reads, with the default it uses when nothing says."""

    # --- the brain link ----------------------------------------------------
    brain_url: str = ""
    token: str = ""
    #: Contract 2.0. None means "no value is named, so nothing is enforced":
    #: the identity offered is logged and put on the local surface, and the
    #: connection is kept. Enforcing an unset value would mean a body that
    #: cannot connect until someone edits the robot's `.env`, which is a
    #: change to the robot inside a measurement window that exists to change
    #: nothing. With a value set, a mismatch closes the socket and sends no
    #: frame, which is what the contract asks for and what the tests exercise.
    brain_id: str | None = None
    #: Contract 2.0 says `hello` is first on every connection. The DEPLOYED
    #: brain does not send it: v2 is not wired into `brain/body/server.py`
    #: yet (results 37 A.6, "v2 becomes live when the v2 server path is wired
    #: and the brain is restarted"). A body that BLOCKED on `hello` would
    #: therefore never talk to today's brain, so the wait is bounded and its
    #: lapse is a logged fact, not a failure.
    hello_timeout_s: float = 5.0

    # --- the local surface -------------------------------------------------
    http_host: str = "0.0.0.0"
    http_port: int = DEFAULT_HTTP_PORT
    #: The deployed debug server is `BaseHTTPRequestHandler` at its default
    #: HTTP/1.0, so perception's `HeadFetcher` probes it and settles on
    #: per-frame connections (`perception/ingest_head.py` `_note_connection`).
    #: Defaulting to the same shape keeps Part C.2's link measurement
    #: comparable with results 31 C.5.2 instead of measuring a new connection
    #: mode and a new timestamp at once. Set to 1 to measure keep-alive.
    http_keepalive: bool = False

    # --- the frame source --------------------------------------------------
    #: `none`, `dir:<path>` or `file:<path>`. See `framesource.py`; `none` is
    #: the default and it is the honest one on this robot today (the daemon
    #: runs `--no-media` and owns no camera tee).
    frame_source: str = "none"
    #: A frame older than this makes `status.camera` a fault rather than ok.
    camera_stale_s: float = 3.0

    # --- the camera (brief C.1) --------------------------------------------
    #: `BODY_CAMERA`. OFF by default, and that is a decision, not caution:
    #: gx10-1 has no camera and no `gi`, every test in this repo runs there,
    #: and the shell owning the camera is a step on Ryan's robot that gets
    #: announced with a way back. Window 1 turns it on.
    camera_enabled: bool = False
    #: The shell's own rates. Defaults from `docs/rules/body-camera.md`
    #: section 11 -- see `OLD_APP_CAMERA_KEYS` for the provenance and the
    #: digest. The RULE is "each branch >= its consumer, with margin"; these
    #: are what that rule produced on the old app.
    camera_lores_fps: float = 15.0
    camera_jpeg_fps: float = 8.0
    camera_jpeg_quality: int = 65
    #: A branch silent for this long is a fault. See `camera.STALL_S`.
    camera_stall_s: float = 3.0
    #: How long after start a branch may deliver nothing before that is a
    #: fault. The device reopen takes ~29 s after a switch (results 37 C.9).
    camera_first_frame_grace_s: float = 45.0
    #: What the OLD app's `.env` says, read for the log line only. A shell
    #: that owns the camera while `RRROBOT_OWN_CAMERA` is also on is only
    #: safe because the daemon runs one app at a time; saying so out loud is
    #: cheaper than the day it stops being true.
    old_app_camera: dict[str, str] = field(default_factory=dict)

    # --- the neck (brief D) ------------------------------------------------
    #: `BODY_MOTION`. OFF by default, for the camera's reasons and one more:
    #: with it on this app COMMANDS THE SERVOS. gx10-1 has no robot, every
    #: test in this repo runs there, and turning it on is a step on Ryan's
    #: robot inside an announced window with a way back. Window 3 turns it on.
    #: Read through `pick`, so it can be set in the robot's `.env` -- the
    #: mistake window 1 lost an hour to (results 38 C.3).
    motion_enabled: bool = False
    #: The `pose` frame's rate. Contract 3.5: 10 Hz AND every completion; the
    #: completion is not a rate and is not configurable.
    pose_period_s: float = 0.1

    # --- the eyes (task 38 window 5) ---------------------------------------
    #: `BODY_EYES`. ON by default, and that is a decision against the camera's
    #: and the neck's. Those two are off by default because they take
    #: exclusive hardware and change what the robot DOES: the camera owns
    #: v4l2, the neck commands the servos. The eyes take neither. They open a
    #: CDC-ACM port nothing else on the robot uses, drive two LEDs, and on a
    #: box with no board (gx10-1, every developer machine) the controller
    #: disables itself and the shell is bit-identical to one built without it.
    #:
    #: The cost of the other default is the one window 1 already paid: a key
    #: that had to be set correctly, in the right file, for the window to
    #: measure anything (results 38 C.3). Window 5 asks Ryan to judge how
    #: natural the head looks, and black eyes are the confound this exists to
    #: remove -- so the eyes must not depend on a key being remembered.
    #: `BODY_EYES=0` is the body-side kill switch, which
    #: `docs/rules/body-motion.md` section 16 asks for on every brain-driven
    #: behaviour. Read through `pick` for `BODY_CAMERA`'s reason.
    eyes_enabled: bool = True
    #: `auto` resolves the board by USB VID/PID, which survives `ttyACM*`
    #: renumbering; an explicit `/dev/ttyACMx` overrides. The old app's
    #: default and its recorded reason (`RRRobot config.py:173-176`).
    eyes_port: str = "auto"
    #: The resting glow, and the emotion envelope. The old app's numbers
    #: (`RRRobot config.py:177-180`), carried unchanged so window 5 judges the
    #: eyes Ryan already knows rather than a new tuning.
    eyes_idle_rgb: str = "0,65,170"
    eyes_fade_in_s: float = 0.5
    eyes_hold_s: float = 3.0
    eyes_decay_s: float = 5.0

    # --- the ears and the voice (task 39 Part D) ---------------------------
    #: `BODY_AUDIO`. OFF by default, with the camera's and the neck's reason
    #: and one that is stronger than either: with it on this app OPENS THE
    #: MICROPHONE AND STREAMS THE ROOM to the gateway. gx10-1 has no sound
    #: card and no `sounddevice`, every test in this repo runs there, and
    #: turning it on is a step on Ryan's robot inside an announced window.
    #: Read through `pick` for `BODY_CAMERA`'s reason -- the daemon starts the
    #: app with its own environment, so a key readable only from `os.environ`
    #: could not be set on the robot at all (results 38 C.3).
    audio_enabled: bool = False
    #: Where the gateway's duplex realtime socket is. The deployed app spells
    #: these two keys exactly this way (`RRRobot config.py:28-29`), so a robot
    #: whose `.env` already has them needs no edit.
    voice_url: str = ""
    voice_token: str = ""
    #: The ALSA aliases, NAMED and not hard-coded. `.asoundrc` is written by
    #: the SDK (`reachy_mini.media.audio_utils.write_asoundrc_to_home`) and
    #: patched out of band by `robot/tools/patch_asoundrc.py`; if a hardware
    #: revision renames them, this is the edit, not a code change
    #: (`docs/rules/body-audio.md` section 2, and `io.py:42-44`'s own note).
    mic_device: str = "reachymini_audio_src"
    speaker_device: str = "reachymini_audio_sink"
    #: 16 kHz both ways: the gateway's VAD and STT engine are hard-wired to it
    #: (voice protocol v1 2.1) and the robot's sink runs at it. The gateway
    #: SYNTHESISES at 24 kHz and says so on `audio.start`, which is read off
    #: the frame, never from here.
    mic_rate: int = 16000
    speaker_rate: int = 16000
    #: 512 samples = 32 ms = one Silero window (`io.py:48-51`).
    audio_blocksize: int = 512
    #: Whether to look for the microphone array's bearing at all. On, because
    #: "recorded as absent if not" (Part D.7) needs the look to happen.
    doa_enabled: bool = True

    # --- cadence -----------------------------------------------------------
    status_period_s: float = 5.0
    #: How long the link loop sleeps between polls of its inbound queue.
    tick_s: float = 0.1

    # --- the way back ------------------------------------------------------
    daemon_base: str = DEFAULT_DAEMON_BASE
    previous_app: str = DEFAULT_PREVIOUS_APP

    # --- logging -----------------------------------------------------------
    syslog_identifier: str = "hexapod-body"
    journal_socket: str = "/run/systemd/journal/socket"
    log_level: str = "INFO"

    # --- provenance --------------------------------------------------------
    env_file: str | None = None
    env_keys_read: int = 0
    #: Keys this config actually took from the file, names only.
    env_keys_used: tuple[str, ...] = field(default_factory=tuple)

    def masked_summary(self) -> dict[str, object]:
        """What may be logged. The token is a length, never a value."""
        return {
            "brain_url": self.brain_url or None,
            "token_len": len(self.token),
            "brain_id_expected": self.brain_id,
            "http": f"{self.http_host}:{self.http_port}",
            "http_keepalive": self.http_keepalive,
            "frame_source": self.frame_source,
            "camera_enabled": self.camera_enabled,
            "motion_enabled": self.motion_enabled,
            "eyes_enabled": self.eyes_enabled,
            "audio_enabled": self.audio_enabled,
            # The URL, never the token. `voice_token_len` is the same masking
            # the brain token gets: enough to tell "unset" from "set to
            # something" without putting a secret in the journal.
            "voice_url": self.voice_url or None,
            "voice_token_len": len(self.voice_token),
            "mic_device": self.mic_device,
            "speaker_device": self.speaker_device,
            "eyes_port": self.eyes_port,
            "camera_lores_fps": self.camera_lores_fps,
            "camera_jpeg_fps": self.camera_jpeg_fps,
            "old_app_camera": dict(self.old_app_camera),
            "status_period_s": self.status_period_s,
            "daemon_base": self.daemon_base,
            "previous_app": self.previous_app,
            "syslog_identifier": self.syslog_identifier,
            "env_file": self.env_file,
            "env_keys_read": self.env_keys_read,
            "env_keys_used": list(self.env_keys_used),
        }


def load(environ: dict[str, str] | None = None, *, env_file: str | None = None) -> Config:
    """Build a `Config` from the process environment plus the robot's `.env`.

    `environ` and `env_file` are injectable so every branch of this is
    testable off-robot with no file on this box named like the Pi's.
    """
    environ = dict(os.environ if environ is None else environ)
    path = env_file or environ.get("BODY_ENV_FILE") or DEFAULT_ENV_FILE
    file_values = parse_env_file(path)

    used: list[str] = []

    def pick(key: str) -> str | None:
        """Process environment first, then the file -- `load_dotenv`'s order."""
        if environ.get(key):
            return environ[key]
        if file_values.get(key):
            used.append(key)
            return file_values[key]
        return None

    cfg = Config()
    cfg.env_file = path if file_values else None
    cfg.env_keys_read = len(file_values)

    cfg.brain_url = pick(ENV_BRAIN_URL) or (pick("BODY_BRAIN_URL") or "")
    cfg.token = pick(ENV_BRAIN_TOKEN) or (pick("BODY_BRAIN_TOKEN") or "")
    cfg.brain_id = pick(ENV_BRAIN_ID) or pick("BODY_BRAIN_ID") or None

    cfg.hello_timeout_s = _as_float(pick("BODY_HELLO_TIMEOUT_S"), cfg.hello_timeout_s)
    cfg.http_host = pick("BODY_HTTP_HOST") or cfg.http_host
    cfg.http_port = _as_int(pick("BODY_HTTP_PORT"), cfg.http_port)
    cfg.http_keepalive = _as_bool(pick("BODY_HTTP_KEEPALIVE"), cfg.http_keepalive)
    cfg.frame_source = pick("BODY_FRAME_SOURCE") or cfg.frame_source
    cfg.camera_stale_s = _as_float(pick("BODY_CAMERA_STALE_S"), cfg.camera_stale_s)
    # THROUGH `pick`, NOT `environ.get`: the daemon starts the app with its OWN
    # environment, so a BODY_* key read only from the process environment cannot
    # be set on the robot at all -- the robot's config travels in the `.env` file
    # (that is how REACHYD_URL and REACHYD_TOKEN arrive). Found on 2026-09-14
    # while preparing window 1: the camera could not have been switched on.
    # Process environment still wins, so a hand-run shell overrides the file.
    cfg.camera_enabled = _as_bool(pick("BODY_CAMERA"), cfg.camera_enabled)
    cfg.camera_lores_fps = _as_float(
        pick("BODY_CAMERA_LORES_FPS"), cfg.camera_lores_fps
    )
    cfg.camera_jpeg_fps = _as_float(
        pick("BODY_CAMERA_JPEG_FPS"), cfg.camera_jpeg_fps
    )
    cfg.camera_jpeg_quality = _as_int(
        pick("BODY_CAMERA_JPEG_QUALITY"), cfg.camera_jpeg_quality
    )
    cfg.camera_stall_s = _as_float(pick("BODY_CAMERA_STALL_S"), cfg.camera_stall_s)
    cfg.camera_first_frame_grace_s = _as_float(
        pick("BODY_CAMERA_FIRST_FRAME_GRACE_S"), cfg.camera_first_frame_grace_s
    )
    # Read, never obeyed: the four keys are the OLD app's, and the shell's
    # switch is `BODY_CAMERA`. A key absent from the file is absent here too,
    # so "the robot does not set it" and "the robot sets it to empty" do not
    # collapse into the same thing.
    cfg.old_app_camera = {
        key: file_values[key] for key in OLD_APP_CAMERA_KEYS if key in file_values
    }
    # `pick`, for `BODY_CAMERA`'s reason: the daemon does not pass the
    # process environment, so a motion switch readable only from `os.environ`
    # could not be set on the robot at all.
    cfg.motion_enabled = _as_bool(pick("BODY_MOTION"), cfg.motion_enabled)
    cfg.pose_period_s = _as_float(
        pick("BODY_POSE_PERIOD_S"), cfg.pose_period_s
    )
    # `pick` again, and for the same reason: the daemon starts the app with
    # its OWN environment, so a BODY_* key read only from `os.environ` cannot
    # be set on the robot at all. This one defaults ON, so the key that must
    # work is the OFF switch -- which is the direction that matters.
    cfg.eyes_enabled = _as_bool(pick("BODY_EYES"), cfg.eyes_enabled)
    cfg.eyes_port = pick("BODY_EYES_PORT") or cfg.eyes_port
    cfg.eyes_idle_rgb = pick("BODY_EYES_IDLE_RGB") or cfg.eyes_idle_rgb
    cfg.eyes_fade_in_s = _as_float(pick("BODY_EYES_FADE_IN_S"), cfg.eyes_fade_in_s)
    cfg.eyes_hold_s = _as_float(pick("BODY_EYES_HOLD_S"), cfg.eyes_hold_s)
    cfg.eyes_decay_s = _as_float(pick("BODY_EYES_DECAY_S"), cfg.eyes_decay_s)
    # `pick` for `BODY_CAMERA`'s reason, and the direction that matters here
    # is ON: the shell ships with audio off, so the key that must work on the
    # robot is the one that turns it on.
    cfg.audio_enabled = _as_bool(pick("BODY_AUDIO"), cfg.audio_enabled)
    # The deployed app's own spellings first, then a BODY_-prefixed override,
    # exactly as `REACHYD_URL` / `BODY_BRAIN_URL` pair above -- so a robot
    # whose `.env` already points at the gateway needs no edit, and a window
    # can still point one run somewhere else from a command line.
    cfg.voice_url = pick("CORTEX_WS_URL") or pick("BODY_VOICE_URL") or ""
    cfg.voice_token = pick("CORTEX_AUTH_TOKEN") or pick("BODY_VOICE_TOKEN") or ""
    cfg.mic_device = pick("BODY_MIC_DEVICE") or cfg.mic_device
    cfg.speaker_device = pick("BODY_SPEAKER_DEVICE") or cfg.speaker_device
    cfg.mic_rate = _as_int(pick("BODY_MIC_RATE"), cfg.mic_rate)
    cfg.speaker_rate = _as_int(pick("BODY_SPEAKER_RATE"), cfg.speaker_rate)
    cfg.audio_blocksize = _as_int(pick("BODY_AUDIO_BLOCKSIZE"), cfg.audio_blocksize)
    cfg.doa_enabled = _as_bool(pick("BODY_DOA"), cfg.doa_enabled)
    cfg.status_period_s = _as_float(pick("BODY_STATUS_PERIOD_S"), cfg.status_period_s)
    cfg.tick_s = _as_float(pick("BODY_TICK_S"), cfg.tick_s)
    cfg.daemon_base = pick("BODY_DAEMON_BASE") or cfg.daemon_base
    cfg.previous_app = pick("BODY_PREVIOUS_APP") or cfg.previous_app
    cfg.syslog_identifier = pick("BODY_SYSLOG_IDENTIFIER") or cfg.syslog_identifier
    cfg.journal_socket = pick("BODY_JOURNAL_SOCKET") or cfg.journal_socket
    cfg.log_level = (pick("BODY_LOG_LEVEL") or cfg.log_level).upper()
    cfg.env_keys_used = tuple(used)
    return cfg
